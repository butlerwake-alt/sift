"""Frozen Bear Lab defensive comparison through 2026-12-11. No execution."""
import json
import pandas as pd
from bear_lab import ROOT, CAPITAL, SPY, get, load, signals, max_drawdown, write_json
from bear_cross import account, END

OUT = ROOT / "reserve-10k.json"


def bills(spy):
    url = SPY.replace("/SPY?", "/BIL?").format(1797120000)
    r = get(url)["chart"]["result"][0]
    series = pd.Series(r["indicators"]["adjclose"][0]["adjclose"],
                       index=pd.to_datetime(r["timestamp"], unit="s").normalize())
    if (r["meta"]["symbol"] != "BIL" or r["meta"]["dataGranularity"] != "1d"
            or not series.index.equals(spy.loc["2007-05-30":END].index)
            or not series.between(0.01,1000).all()):
        raise ValueError("Incomplete BIL series")
    return series


def run(price, reserve, target, start, end, asset, mode):
    # Both sleeves funded simultaneously by date, never transfer between them.
    days = price.loc[start:end].index
    if days.empty or days[0] < reserve.index[0]:
        return None
    days = days[days >= reserve.index[reserve.index >= days[0]][0]]
    fee = .00375 if asset == "BTC" else .0005
    weight = 1 if mode == "Bills only" else .90
    units = CAPITAL*weight/(reserve.loc[days[0]]*1.0005)
    cash = CAPITAL*(1-weight)
    risk = 0
    peak = CAPITAL
    path = [peak]
    halted = False
    entries = 0
    lag = target.shift(1, fill_value=False)
    marks = reserve.reindex(days, method="ffill")
    for day in days:
        px, mark = price.loc[day], marks.loc[day]
        if halted and units and day in reserve.index:
            cash += units*mark*.9995
            units = 0
        active = not halted and (mode == "Fixed mix" or (mode == "Reserve Trend" and lag.loc[day]))
        if active and cash > 0 and not risk:
            risk, cash = cash/(px*(1+fee)), 0
            entries += 1
        elif not active and risk:
            cash += risk*px*(1-fee)
            risk = 0
        equity = cash + units*mark + risk*px
        path.append(equity)
        peak = max(peak,equity)
        if mode == "Reserve Trend" and equity <= .9*peak:
            halted = True
    return account(mode,100*(equity/CAPITAL-1),100*max_drawdown(pd.Series(path)),entries,halted)


def build():
    prices = dict(load())
    reserve = bills(prices["SPY"])
    report = {"source":SPY.replace("/SPY?", "/BIL?").format(1797120000),
              "status":"Historical only. No selector changes.", "markets":{}}
    for asset, windows in json.loads((ROOT/"paper-10k.json").read_text())["markets"].items():
        price = prices[asset].loc[:END]
        target = signals(price)["Chameleon"].eq(1)
        market = report["markets"][asset] = {}
        for key, w in windows.items():
            start,end = w["start"],w["end"]
            first = reserve.loc[start:end].index[0]
            rows = [run(price,reserve,target,first,end,asset,m)
                    for m in ("Reserve Trend","Fixed mix","Bills only")]
            market[key] = dict(start=str(first.date()),end=end,accounts=rows)
    json.dumps(report,allow_nan=False)
    write_json(OUT,report)


if __name__ == "__main__":
    build()
