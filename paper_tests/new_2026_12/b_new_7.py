"""B-NEW-7 Bounce Trap (experiment) - BTC-PERP short-only range-bounce paper strategy.

PAPER ONLY. No keys, no orders, no money movement. Reads Hyperliquid's public info API
(candleSnapshot 1h BTC + fundingHistory) and simulates a $10,000 book.

Rules (frozen, no tuning):
  b = (P - L24) / (H24 - L24)   over the last 24 completed hourly bars (including the latest)
  b > 0.8  -> add a short slice  q = q0 * (1 + 5*max(0, b-0.8)),  q0 = 0.5% of equity (notional)
  b < 0.2  -> cover a slice (only while the position is in profit)  q = q0 * (1 + 5*max(0, 0.2-b))
  kill switch: if P > 1.02 * (prior-24h high) stop adding until b < 0.8
  hard cap: short notional <= 1.0x equity (forced flatten if it ever exceeds 2.0x)
  20% drawdown (from peak since start / last cooldown) -> flatten, 7-day cooldown
  costs: 4.5 bp taker fee + 2 bp slippage per side, plus hourly funding from fundingHistory
  fills at the completed hourly bar's close (+/- slippage)
Benchmark: 1x short-and-hold opened at the start bar (same fee/slippage/funding), no rebalancing.

The forward book is idempotent: state.json holds last_bar_t; each run only processes hourly bars
that completed after it. The backtest panel is written once (frozen) from the bars before the start.
"""
from __future__ import annotations

import csv
import json
import math
import sys
import time
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from common import CAPITAL, StrategyMeta, write_csv, write_json

HERE = Path(__file__).resolve().parent
FOLDER = HERE / "B-NEW-7"
NY = ZoneInfo("America/New_York")
API = "https://api.hyperliquid.xyz/info"
COIN = "BTC"
HOUR = 3_600_000

FORWARD_START = "2026-12-02"
EXPERIMENT_LABEL = "New experiment, started December 2, 2026"
NOTE = (
    "Paper trading, not financial advice. Experimental rule set: backtests show large drawdown risk "
    "(-23% even with the 20% stop; -36% to -93% without it) and earlier higher-cap versions were liquidated "
    "in ordinary BTC rallies. Short-only, so it mostly follows the market's direction."
)

P = dict(
    q0_frac=0.005, hi=0.8, lo=0.2, size_mult=5.0, kill=1.02, cap=1.0, hard_cap=2.0,
    dd_stop=0.20, cooldown_days=7, taker=0.00045, slip=0.0002, maint=0.0125, win=24,
)

RULES = [
    "Hyperliquid BTC-PERP public hourly candles. b = (P - L24) / (H24 - L24) over the last 24 completed hourly bars. Short-only; paper only (no keys, no orders).",
    "Add a short slice when b > 0.8: size = 0.5% of equity x (1 + 5 x max(0, b - 0.8)). Cover a slice when b < 0.2 and the position is in profit (same size formula, mirrored).",
    "Kill switch: if price > 1.02 x the prior 24-hour high, stop adding until b < 0.8. Hard cap 1x equity notional (forced flatten if it ever exceeds 2x).",
    "20% drawdown from the equity peak flattens the position and starts a 7-day cooldown.",
    "Costs: 4.5 bp fee + 2 bp slippage per side, plus hourly funding from Hyperliquid fundingHistory. Fills at the hourly close.",
    "Benchmark: 1x short-and-hold BTC from the start bar (same costs and funding).",
]


# ----------------------------------------------------------------------------- data
def _post(payload: dict, tries: int = 4):
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(API, data=json.dumps(payload).encode(),
                                         headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=45) as r:
                return json.loads(r.read())
        except Exception as err:  # noqa: BLE001
            last = err
            time.sleep(2 * (i + 1))
    raise RuntimeError(f"Hyperliquid info API failed: {last}")


def fetch_bars(start_ms: int, end_ms: int) -> list[dict]:
    raw = _post({"type": "candleSnapshot", "req": {"coin": COIN, "interval": "1h",
                                                  "startTime": int(start_ms), "endTime": int(end_ms)}})
    out = {}
    for c in raw:
        out[int(c["t"])] = {"t": int(c["t"]), "o": float(c["o"]), "h": float(c["h"]),
                            "l": float(c["l"]), "c": float(c["c"])}
    return [out[k] for k in sorted(out)]


def fetch_funding(start_ms: int) -> dict[int, float]:
    out: dict[int, float] = {}
    s = int(start_ms)
    while True:
        raw = _post({"type": "fundingHistory", "coin": COIN, "startTime": s})
        if not raw:
            break
        for x in raw:
            out[int(x["time"]) // HOUR * HOUR] = float(x["fundingRate"])
        if len(raw) < 500:
            break
        s = int(raw[-1]["time"]) + 1
    return out


def complete_only(bars: list[dict], now_ms: int) -> list[dict]:
    return [b for b in bars if b["t"] + HOUR <= now_ms]


# ----------------------------------------------------------------------------- engine
def new_state(start_t: int) -> dict:
    return {
        "id": "B-NEW-7", "cash": CAPITAL, "q": 0.0, "pbar": 0.0, "peak": CAPITAL,
        "cooldown_until": 0, "kill": False, "dead": False, "last_bar_t": start_t, "start_bar_t": start_t,
        "adds": 0, "covers": 0, "stops": 0, "fees_paid": 0.0, "funding_pnl": 0.0, "realized": 0.0,
        "bench_q": 0.0, "bench_p0": 0.0, "bench_cash": CAPITAL,
    }


def equity_of(S: dict, px: float) -> float:
    return S["cash"] + (S["q"] * (S["pbar"] - px) if S["q"] > 0 else 0.0)


def bench_equity(S: dict, px: float) -> float:
    return S["bench_cash"] + (S["bench_q"] * (S["bench_p0"] - px) if S["bench_q"] > 0 else 0.0)


def open_benchmark(S: dict, px: float) -> None:
    fill = px * (1 - P["slip"])
    qty = CAPITAL / fill
    S["bench_q"], S["bench_p0"] = qty, fill
    S["bench_cash"] = CAPITAL - P["taker"] * qty * fill


def process_bar(S: dict, hist: list[dict], bar: dict, rate: float) -> tuple[list[dict], dict]:
    """hist = the 24 completed bars immediately before `bar`. Returns (trade rows, hourly row)."""
    trades: list[dict] = []
    c, h = bar["c"], bar["h"]
    win = hist[-(P["win"] - 1):] + [bar]
    H, L = max(x["h"] for x in win), min(x["l"] for x in win)
    Hprev = max(x["h"] for x in hist[-P["win"]:])
    ts = datetime.fromtimestamp((bar["t"] + HOUR) / 1000, timezone.utc).isoformat(timespec="minutes")
    close_ms = bar["t"] + HOUR

    # hourly funding on open short(s): positive rate => shorts receive
    if S["q"] > 0:
        f = S["q"] * c * rate
        S["cash"] += f
        S["funding_pnl"] += f
    if S["bench_q"] > 0:
        S["bench_cash"] += S["bench_q"] * c * rate

    b = (c - L) / (H - L) if H > L else 0.5
    event = ""
    if not S["dead"]:
        # liquidation check at the bar's worst price
        if S["q"] > 0:
            eq_hi = S["cash"] + S["q"] * (S["pbar"] - h)
            if eq_hi <= P["maint"] * S["q"] * h:
                S["cash"] = max(eq_hi, 0.0)
                trades.append(_trade(ts, "BUY", h, S["q"], 0.0, eq_hi - 0.0, "LIQUIDATED (paper)"))
                S["q"], S["pbar"], S["dead"] = 0.0, 0.0, True
                event = "liquidated"
    eq = equity_of(S, c)
    if not S["dead"]:
        if S["cooldown_until"] and close_ms >= S["cooldown_until"]:
            S["cooldown_until"] = 0
            S["peak"] = eq
        in_cd = bool(S["cooldown_until"])
        if not in_cd:
            S["peak"] = max(S["peak"], eq)
            flat_reason = None
            if S["q"] > 0 and eq < S["peak"] * (1 - P["dd_stop"]):
                flat_reason = "20% drawdown flatten; 7-day cooldown"
                S["stops"] += 1
            elif S["q"] > 0 and S["q"] * c > P["hard_cap"] * max(eq, 1e-9):
                flat_reason = "2x notional ceiling flatten; 7-day cooldown"
            if flat_reason:
                px = c * (1 + P["slip"])
                fee = P["taker"] * S["q"] * px
                pnl = (S["pbar"] - px) * S["q"] - fee
                S["cash"] += pnl
                S["realized"] += pnl
                S["fees_paid"] += fee
                trades.append(_trade(ts, "BUY", px, S["q"], fee, pnl, flat_reason))
                S["q"], S["pbar"] = 0.0, 0.0
                S["cooldown_until"] = close_ms + P["cooldown_days"] * 24 * HOUR
                event = "stop"
            else:
                # kill switch
                if c > P["kill"] * Hprev:
                    S["kill"] = True
                elif b < P["hi"]:
                    S["kill"] = False
                q0n = P["q0_frac"] * max(eq, 0.0)  # notional
                if b > P["hi"] and not S["kill"]:
                    notional = q0n * (1 + P["size_mult"] * max(0.0, b - P["hi"]))
                    room = max(0.0, P["cap"] * eq - S["q"] * c)
                    notional = min(notional, room)
                    if notional >= 1.0:
                        px = c * (1 - P["slip"])
                        qty = notional / c  # notional measured at the mark; slippage affects the fill price
                        fee = P["taker"] * qty * px
                        S["cash"] -= fee
                        S["fees_paid"] += fee
                        S["pbar"] = (S["pbar"] * S["q"] + px * qty) / (S["q"] + qty)
                        S["q"] += qty
                        S["adds"] += 1
                        trades.append(_trade(ts, "SELL", px, qty, fee, None, f"short slice b={b:.2f}"))
                        event = "add"
                elif b < P["lo"] and S["q"] > 0 and c * (1 + P["slip"]) < S["pbar"]:
                    notional = q0n * (1 + P["size_mult"] * max(0.0, P["lo"] - b))
                    px = c * (1 + P["slip"])
                    qty = min(S["q"], notional / c)
                    if qty * px >= 1.0:
                        fee = P["taker"] * qty * px
                        pnl = (S["pbar"] - px) * qty - fee
                        S["cash"] += pnl
                        S["realized"] += pnl
                        S["fees_paid"] += fee
                        S["q"] -= qty
                        if S["q"] < 1e-12:
                            S["q"], S["pbar"] = 0.0, 0.0
                        S["covers"] += 1
                        trades.append(_trade(ts, "BUY", px, qty, fee, pnl, f"cover slice b={b:.2f}"))
                        event = "cover"
    eq2 = equity_of(S, c)
    S["last_bar_t"] = bar["t"]
    row = {
        "bar_close_utc": ts, "close": round(c, 2), "b": round(b, 4), "kill": int(S["kill"]),
        "short_btc": round(S["q"], 6), "avg_entry": round(S["pbar"], 2), "equity": round(eq2, 2),
        "benchmark_short_hold": round(bench_equity(S, c), 2), "event": event,
        "cooldown": int(bool(S["cooldown_until"])),
    }
    return trades, row


def _trade(ts, side, px, qty, fee, pnl, reason) -> dict:
    return {"timestamp": ts, "side": side, "symbol": "BTC-PERP", "price": round(px, 2), "qty": round(qty, 6),
            "fees": round(fee, 4), "pnl": "" if pnl is None else round(pnl, 4), "reason": reason}


# ----------------------------------------------------------------------------- backtest (frozen)
def run_backtest(bars: list[dict], fund: dict[int, float]) -> tuple[list[dict], list[dict], dict]:
    S = new_state(bars[P["win"]]["t"] - HOUR)
    first = bars[P["win"]]
    open_benchmark(S, first["o"])
    hourly, trades = [], []
    for i in range(P["win"], len(bars)):
        t, row = process_bar(S, bars[i - P["win"]:i], bars[i], fund.get(bars[i]["t"], 0.0))
        trades += t
        hourly.append(row)
    return hourly, trades, S


def _daily(hourly: list[dict]) -> list[dict]:
    d: dict[str, dict] = {}
    for r in hourly:
        k = datetime.fromisoformat(r["bar_close_utc"]).astimezone(NY).date().isoformat()
        d[k] = {"date": k, "equity": r["equity"], "benchmark_short_hold": r["benchmark_short_hold"]}
    return list(d.values())


def _maxdd(vals: list[float]) -> float:
    peak, dd = -1e18, 0.0
    for v in vals:
        peak = max(peak, v)
        dd = min(dd, v / peak - 1 if peak > 0 else 0)
    return dd


def backtest_stats(hourly, trades, S, daily) -> dict:
    eqs = [r["equity"] for r in hourly]
    bq = [r["benchmark_short_hold"] for r in hourly]
    days = max(1, len(hourly) / 24)
    tot = eqs[-1] / CAPITAL - 1
    dr = [daily[i]["equity"] / daily[i - 1]["equity"] - 1 for i in range(1, len(daily))]
    mean = sum(dr) / len(dr) if dr else 0.0
    sd = math.sqrt(sum((x - mean) ** 2 for x in dr) / max(1, len(dr) - 1)) if dr else 0.0
    closed = [t for t in trades if t["pnl"] != "" and t["side"] == "BUY"]
    wins = [t for t in closed if float(t["pnl"]) > 0]
    inmkt = sum(1 for r in hourly if r["short_btc"] > 0) / len(hourly)
    return {
        "label": "Historical backtest, not forward results",
        "start": daily[0]["date"], "end": daily[-1]["date"], "n_days": int(round(days)),
        "final_equity": round(eqs[-1], 2), "total_return": tot,
        "cagr": (1 + tot) ** (365 / days) - 1 if tot > -1 else -1.0,
        "sharpe": (mean / sd * math.sqrt(365)) if sd > 0 else None,
        "deflated_sharpe": None, "max_drawdown": _maxdd(eqs), "trades": len(closed),
        "win_rate": (len(wins) / len(closed)) if closed else None,
        "average_trade": (sum(float(t["pnl"]) for t in closed) / len(closed)) if closed else 0.0,
        "time_in_market": inmkt, "over_10pct_dd": _maxdd(eqs) < -0.10, "crash_periods": {},
        "data_source": "Hyperliquid public candleSnapshot (BTC 1h) + fundingHistory",
        "fill_count": len(trades), "benchmark_short_hold_total_return": bq[-1] / CAPITAL - 1,
        "benchmark_short_hold_max_drawdown": _maxdd(bq),
        "stops_triggered": S["stops"], "liquidated": bool(S["dead"]), "fees_paid": round(S["fees_paid"], 2),
        "window_note": ("Only the latest ~5,000 hourly bars are available from the public API (about 208 days), one "
                        "mostly falling-market window; not evidence of an edge. Without the 20% stop (same window): "
                        "cap 1x +14.5% / max DD -35.9%; cap 2x +21.1% / -49.5%. A 4-hour approximation of the same rules over "
                        "Aug 2024-Dec 2026 (BTC flat): cap 1x with stop +48% / -28.5%; cap 2x no stop +111% / -69%; ETH cap 1x with "
                        "stop -27%. Results swing widely with the window, so none of them is a forecast."),
        "frozen": True,
    }


# ----------------------------------------------------------------------------- forward
def _read_daily(path: Path) -> dict[str, dict]:
    if not path.exists():
        return {}
    with path.open(newline="") as f:
        return {r["date"]: r for r in csv.DictReader(f)}


DAILY_FIELDS = ["date", "equity", "benchmark_short_hold", "short_btc", "avg_entry", "holding"]


def run_b_new_7(now_ms: int | None = None) -> dict:
    now_ms = now_ms or int(time.time() * 1000)
    fwd = FOLDER / "forward"
    fwd.mkdir(parents=True, exist_ok=True)
    state_path = fwd / "state.json"
    meta = StrategyMeta(
        id="B-NEW-7", name="Bounce Trap (experiment)", display_name="Bounce Trap (experiment)",
        category="Bot Strategy", family="Bot Strategy",
        source="https://hyperliquid.gitbook.io/hyperliquid-docs/for-developers/api/info-endpoint",
        why=("A short-only BTC range-bounce rule set: sell small slices when price is near the top of its 24-hour range "
             "(b > 0.8), buy them back as it falls to the bottom of the range (b < 0.2) while in profit, "
             "with a kill switch above the range, a hard 1x cap and a 20% drawdown stop. A paper test of whether "
             "'sell the bounce, never chase' holds up with real hourly data, real funding and costs."),
        why_fail=("Short-only averaging into rallies is martingale-like. In the 207-day hourly backtest the final rules "
                  "returned +1.2% with a -22.8% maximum drawdown while a plain 1x short-and-hold returned about +29%; "
                  "without the 20% stop the drawdown was -36% (1x cap) to -50% (2x cap). Earlier prototypes with "
                  "bigger slices and 3-5x caps were liquidated in 10-25% BTC rallies. Not a candidate for real money."),
        rules=RULES, benchmarks=["1x short-and-hold BTC"], fee_per_side=P["taker"] + P["slip"],
    )
    pub = meta.to_public()
    pub.update({"experiment_label": EXPERIMENT_LABEL, "forward_start": FORWARD_START, "viral_prompt_check": False,
                "viral_claim_check": False, "badge": "Experiment", "note": NOTE,
                "claims_vs_reality": None})
    write_json(FOLDER / "META.json", pub)

    # ---- first run: fix the start bar (latest completed hourly bar) and freeze the backtest panel
    fresh = not state_path.exists()
    pad = (P["win"] + 6) * HOUR
    if fresh:
        recent = complete_only(fetch_bars(now_ms - 5000 * HOUR, now_ms), now_ms)
        start_bar = recent[-1]
        S = new_state(start_bar["t"])
        open_benchmark(S, start_bar["c"])
        S["start_equity_ts"] = datetime.fromtimestamp((start_bar["t"] + HOUR) / 1000, timezone.utc).isoformat(timespec="minutes")
        S["start_price"] = start_bar["c"]
        bt_bars = recent[:-1]
        if not (FOLDER / "backtest_stats.json").exists() and len(bt_bars) > 200:
            fund_bt = fetch_funding(bt_bars[0]["t"])
            hourly, trades, BS = run_backtest(bt_bars, fund_bt)
            daily = _daily(hourly)
            write_csv(FOLDER / "equity_backtest.csv", daily, fieldnames=["date", "equity", "benchmark_short_hold"])
            write_csv(FOLDER / "trades_backtest.csv", trades,
                      fieldnames=["timestamp", "side", "symbol", "price", "qty", "fees", "pnl", "reason"])
            write_json(FOLDER / "backtest_stats.json", backtest_stats(hourly, trades, BS, daily))
        # seed forward files: day-one row, empty trade ledger
        write_csv(fwd / "trades.csv", [], fieldnames=["timestamp", "side", "symbol", "price", "qty", "fees", "pnl", "reason"])
        d0 = datetime.fromtimestamp((start_bar["t"] + HOUR) / 1000, timezone.utc).astimezone(NY).date().isoformat()
        write_csv(fwd / "equity.csv", [{"date": d0, "equity": CAPITAL, "benchmark_short_hold": round(bench_equity(S, start_bar["c"]), 2),
                                        "short_btc": 0.0, "avg_entry": 0.0, "holding": "CASH"}],
                  fieldnames=DAILY_FIELDS)
        write_csv(fwd / "hourly.csv", [], fieldnames=["bar_close_utc", "close", "b", "kill", "short_btc", "avg_entry",
                                                      "equity", "benchmark_short_hold", "event", "cooldown"])
    else:
        S = json.loads(state_path.read_text())

    # ---- process every completed hourly bar after last_bar_t
    bars = complete_only(fetch_bars(S["last_bar_t"] - pad, now_ms), now_ms)
    funding = fetch_funding(S["last_bar_t"] - 2 * HOUR)
    new = [b for b in bars if b["t"] > S["last_bar_t"]]
    daily_rows = _read_daily(fwd / "equity.csv")
    new_trades, new_hourly = [], []
    for bar in new:
        # funding for this hour may publish a little late; wait for recent bars rather than assume zero
        if bar["t"] not in funding and now_ms - (bar["t"] + HOUR) < 3 * HOUR:
            break
        idx = next(i for i, b in enumerate(bars) if b["t"] == bar["t"])
        hist = bars[max(0, idx - P["win"]):idx]
        if len(hist) < P["win"]:
            raise RuntimeError("not enough warm-up bars from candleSnapshot")
        t, row = process_bar(S, hist, bar, funding.get(bar["t"], 0.0))
        new_trades += t
        new_hourly.append(row)
        d = datetime.fromtimestamp((bar["t"] + HOUR) / 1000, timezone.utc).astimezone(NY).date().isoformat()
        holding = "COOLDOWN" if S["cooldown_until"] else ("SHORT" if S["q"] > 0 else "CASH")
        daily_rows[d] = {"date": d, "equity": row["equity"], "benchmark_short_hold": row["benchmark_short_hold"],
                         "short_btc": row["short_btc"], "avg_entry": row["avg_entry"], "holding": holding}
    if new_trades:
        with (fwd / "trades.csv").open("a", newline="") as f:
            w = csv.DictWriter(f, fieldnames=["timestamp", "side", "symbol", "price", "qty", "fees", "pnl", "reason"])
            for t in new_trades:
                w.writerow(t)
    if new_hourly:
        with (fwd / "hourly.csv").open("a", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(new_hourly[0].keys()))
            for r in new_hourly:
                w.writerow(r)
    write_csv(fwd / "equity.csv", [daily_rows[k] for k in sorted(daily_rows)], fieldnames=DAILY_FIELDS)

    last_close = next((b for b in bars if b["t"] == S["last_bar_t"]), None)
    px = last_close["c"] if last_close else S.get("start_price", 0.0)
    eq = equity_of(S, px)
    last_date = sorted(daily_rows)[-1]
    expo = (S["q"] * px / eq) if eq > 0 else 0.0
    S.update({
        "as_of": last_date, "experiment_label": EXPERIMENT_LABEL, "exposure": round(expo, 4),
        "last_signal": "cooldown" if S["cooldown_until"] else ("short" if S["q"] > 0 else "cash"),
        "last_price": px, "short_btc": S["q"], "avg_entry": S["pbar"], "equity": round(eq, 2),
        "benchmark_equity": round(bench_equity(S, px), 2), "n_trades": len(_count_rows(fwd / "trades.csv")),
        "last_decision": {
            "holding": ["SHORT" if S["q"] > 0 else ("COOLDOWN" if S["cooldown_until"] else "CASH")],
            "short_btc": round(S["q"], 6), "avg_entry": round(S["pbar"], 2), "notional_x_equity": round(expo, 3),
            "kill_switch": bool(S["kill"]),
            "cooldown_until": (datetime.fromtimestamp(S["cooldown_until"] / 1000, timezone.utc).isoformat(timespec="minutes")
                               if S["cooldown_until"] else None),
            "note": "Short-only paper book; fills at hourly close; costs and funding modeled.",
        },
        "last_bar_close_utc": datetime.fromtimestamp((S["last_bar_t"] + HOUR) / 1000, timezone.utc).isoformat(timespec="minutes"),
    })
    write_json(state_path, S)
    stats = json.loads((FOLDER / "backtest_stats.json").read_text())
    return {"meta": pub, "stats": stats, "forward": {"equity": round(eq, 2), "date": last_date}, "state": S}


def _count_rows(path: Path) -> list:
    with path.open(newline="") as f:
        return list(csv.DictReader(f))


if __name__ == "__main__":
    out = run_b_new_7()
    print(json.dumps({"forward": out["forward"], "stats_return": out["stats"]["total_return"]}, indent=1))
