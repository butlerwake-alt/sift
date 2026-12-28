"""SIFT Bear Lab v1. Daily paper proxies only. Run from repo root after UTC midnight."""
import json
import math
from copy import deepcopy
import sys
from datetime import datetime, timezone, timedelta
from urllib.request import Request, urlopen
import pandas as pd
from common import CAPITAL, ROOT, HERE, max_drawdown, write_json

OUT = ROOT / "bear-lab.json"
START = "2026-12-14"
SPY = "https://query2.finance.yahoo.com/v8/finance/chart/SPY?period1=1104537600&period2={}&interval=1d"
BTC = "https://api.exchange.coinbase.com/products/BTC-USD/candles?granularity=86400"


def get(url):
    with urlopen(Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=35) as response:
        return json.load(response)


def validate_closes(series, asset, today):
    series = series[series.index < pd.Timestamp(today.date())]
    if (series.empty or not series.index.is_monotonic_increasing
            or not series.index.is_unique or not series.map(math.isfinite).all()
            or not (series > 0).all()):
        raise ValueError(f"{asset} has invalid daily closes")
    gap = 1 if asset == "BTC" else 5
    if (series.index.to_series().diff().max().days > gap
            or (today.date() - series.index[-1].date()).days > gap):
        raise ValueError(f"{asset} has missing or stale daily closes")
    return series


def load_spy(today):
    try:
        import exchange_calendars as xc
    except ImportError as exc:
        raise ValueError("Install exchange-calendars to check SPY sessions") from exc
    cal = xc.get_calendar("XNYS", start=START, end=today.date()+timedelta(days=14))
    sessions = cal.sessions_in_range(START, today.date()-timedelta(days=1)).tz_localize(None)
    expected = sessions[-1].date()
    url = SPY.format(int(today.timestamp()))
    errors = []
    for endpoint in (url, url.replace("query2", "query1")):
        try:
            result = get(endpoint)["chart"]["result"][0]
            if result["meta"]["symbol"] != "SPY" or result["meta"]["dataGranularity"] != "1d":
                raise ValueError("Unexpected instrument or interval")
            series = pd.Series(result["indicators"]["adjclose"][0]["adjclose"],
                               index=pd.to_datetime(result["timestamp"], unit="s").normalize())
            series = validate_closes(series, "SPY", today)
            if series.index[-1].date() < expected:
                raise ValueError(f"Awaiting adjusted close for {expected}")
            if not series.loc[START:].index.equals(sessions):
                raise ValueError("SPY forward dates differ from NYSE sessions")
            return series
        except (OSError, ValueError, TypeError, KeyError, IndexError) as exc:
            errors.append(str(exc))
    raise ValueError("Yahoo SPY unavailable: " + "; ".join(errors))


def load(*, allow_missing_spy=False):
    today = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    btc = pd.read_csv(HERE / "FED-PREREG/btc_usd_daily_coinbase.csv",
                      index_col=0, parse_dates=True)["close"]
    fresh = pd.Series({pd.Timestamp(t, unit="s"): c for t, _, _, _, c, _ in get(BTC)})
    btc = pd.concat([btc, fresh[fresh.index > btc.index[-1]].sort_index()])
    yield "BTC", validate_closes(btc, "BTC", today)
    try:
        spy = load_spy(today)
    except ValueError as exc:
        if not allow_missing_spy:
            raise
        print(f"{exc}. Keeping the last verified SPY results.", file=sys.stderr)
    else:
        yield "SPY", spy


def signals(s):
    fast, slow = s.rolling(20).mean(), s.rolling(200).mean()
    bull = (s > slow) & (slow > slow.shift(20)) & (s > fast)
    bear = (s < slow) & (slow < slow.shift(20))
    trend = bull.astype(int) - (bear & (s < fast)).astype(int)
    trap = pd.Series(0, index=s.index)
    remaining = 0
    for i, (down, below, crossed) in enumerate(zip(bear, s < fast, s.shift() >= fast.shift())):
        if not down or not below:
            remaining = 0
        elif crossed:
            remaining = 5
        if remaining:
            trap.iloc[i] = -1
            remaining -= 1
    return {"Chameleon": trend, "Bull Trap": trap}


def replay(s, signal, start, end, asset):
    # Signal on t-1, rebalance at t close, first return t to t+1.
    frame = pd.DataFrame({"price": s, "side": signal.shift(1)}).loc[start:end]
    if frame.empty:
        return None
    fee, carry = (0.00375, .08/365) if asset == "BTC" else (.0005, .01/252)
    equity = peak = CAPITAL
    path = [equity]
    halted = False
    position = entries = 0
    previous = frame.price.iloc[0]
    for price, side in frame.itertuples(index=False, name=None):
        change = price / previous - 1
        # Fully funded daily inverse proxy. Loss bounded by the sleeve.
        sleeve = max(0, abs(position) + position * change - max(0, -position)*carry)
        equity += sleeve - abs(position)
        peak = max(peak, equity)
        breach = equity <= .9 * peak
        target = 0 if halted else side * equity * .10
        turnover = abs(target - (sleeve if position > 0 else -sleeve))
        equity -= turnover * fee
        halted |= breach or equity <= .9 * peak
        entries += int(target != 0 and target * position <= 0)
        position, previous = target, price
        path.append(equity)
    return dict(start=str(frame.index[0].date()), end=str(frame.index[-1].date()),
                net=round(100*(equity/CAPITAL-1), 3),
                hold=round(10*(price/frame.price.iloc[0]/(1+fee)-1), 3),
                dd=round(100*max_drawdown(pd.Series(path)), 3),
                entries=entries, halted=bool(halted),
                exposure="Long" if position > 0 else "Inverse" if position < 0 else "Cash")


def route(s, models, item, first, asset):
    # Freeze decisions using only through-2023 data. Test each market state in isolation.
    trend = models["Chameleon"]
    state = pd.Series("Mixed", index=s.index)
    state[trend == 1] = "Uptrend"
    state[trend == -1] = "Downtrend"
    state[models["Bull Trap"] == -1] = "Failed rally"
    if "selection" not in item:
        item["selection"] = {}
        for regime in ["Uptrend", "Downtrend", "Failed rally", "Mixed"]:
            tests = {n: replay(s, sig.where(state == regime, 0), first, "2023", asset)
                     for n, sig in models.items()}
            valid = [n for n, m in tests.items() if m["entries"] >= 10 and m["net"] > 0
                     and not m["halted"] and not item[n]["Early"]["halted"]]
            winner = max(valid, key=lambda n: tests[n]["net"], default="Cash")
            item["selection"][regime] = {"winner": winner, "tests": tests}
    routed = pd.Series(0, index=s.index)
    for regime, rule in item["selection"].items():
        if rule["winner"] != "Cash":
            mask = state == regime
            routed[mask] = models[rule["winner"]][mask]
    item["condition"] = state.iloc[-1]
    item["sma20"] = round(s.tail(20).mean(), 2)
    item["sma200"] = round(s.tail(200).mean(), 2)
    item["close"] = round(s.iloc[-1], 2)
    return routed


def build():
    report = json.loads(OUT.read_text()) if OUT.exists() else {}
    for asset, s in load(allow_missing_spy=True):
        first = "2017" if asset == "BTC" else "2006"
        windows = {"Full": (first, "2026-12-11"), "Early": (first, "2023"),
                   "Holdout": ("2024", "2026-12-11"),
                   "Crash": ("2020-02-19", "2020-03-23"),
                   "Rebound": ("2020-03-23", "2020-12-31")}
        for year in (["2018", "2022", "2023"] if asset == "BTC" else ["2008", "2022", "2023"]):
            windows[year] = (year, year)
        # Validate a private copy so a revised provider history cannot partially
        # update one market or block verified marks in the other market.
        item = deepcopy(report.get(asset, {}))
        models = signals(s)
        for name, signal in models.items():
            if name not in item:
                item[name] = {k: replay(s, signal, a, b, asset) for k, (a,b) in windows.items()}
            prior = item[name].get("Forward")
            if prior and replay(s, signal, START, prior["end"], asset) != prior:
                print(f"{asset} {name} history changed. Retaining prior marks.", file=sys.stderr)
                break
            item[name]["Forward"] = replay(s, signal, START, None, asset)
        else:
            routed = route(s, models, item, first, asset)
            selector = item.setdefault("Selector", {})
            if "Holdout" not in selector:
                selector["Holdout"] = replay(s, routed, "2024", "2026-12-11", asset)
            prior = selector.get("Forward")
            if prior and replay(s, routed, START, prior["end"], asset) != prior:
                print(f"{asset} selector history changed. Retaining prior marks.", file=sys.stderr)
                continue
            selector["Forward"] = replay(s, routed, START, None, asset)
            chosen = item["selection"][item["condition"]]["winner"]
            if any(m and m["halted"] for m in selector.values()):
                chosen = "Cash"
            item["next"] = chosen
            item["asof"] = str(s.index[-1].date())
            report[asset] = item
    write_json(OUT, report)


if __name__ == "__main__":
    build()
