"""Bear Lab research feed. Independent of the v1 selector and site design."""
from datetime import datetime, timezone
import json
import pandas as pd
from bear_lab import ROOT, SPY, get, load, signals, replay, write_json

OUT = ROOT / "bear-cross.json"
END = "2026-12-11"


def cross(price):
    return -(price.rolling(50).mean() < price.rolling(200).mean()).astype(int)


def early_exit(price):
    # One attempt per bearish crossover. No re-entry until a new cross.
    active = False
    prior = 0
    out = []
    for side, above in zip(cross(price), price > price.rolling(20).mean()):
        if not side or above:
            active = False
        elif not prior:
            active = True
        out.append(-int(active))
        prior = side
    return pd.Series(out, index=price.index)


def fund_prices(symbol, sessions):
    end = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    url = SPY.replace("/SPY?", "/" + symbol + "?").format(int(end.timestamp()))
    r = get(url)["chart"]["result"][0]
    if r["meta"]["symbol"] != symbol or r["meta"]["dataGranularity"] != "1d":
        raise ValueError("Incorrect instrument or frequency")
    p = pd.Series(r["indicators"]["adjclose"][0]["adjclose"],
                  index=pd.to_datetime(r["timestamp"], unit="s").normalize())
    p = p.loc[:sessions[-1]]
    first = pd.Timestamp({"BITI":"2022-06-21", "SH":"2006-06-21"}[symbol])
    if not p.index.equals(sessions[sessions >= first]) or not p.between(0.001, 1e8).all():
        raise ValueError("Invalid or missing ETF closes")
    return p


def fund_run(p, sig, start, end):
    # Bear Lab lags one ETF session. BTC date D closes after the D US close.
    # Only use UTC candles completed before each US signal close.
    # No signal can fill on the fund inception close.
    start = max(pd.Timestamp(start), p.index[1])
    return replay(p, -sig, start, end, "SPY")


def account(name,net,dd,entries,halt):
    profit = round(net*100, 2)
    return dict(name=name, ending=round(10000+profit,2), profit=profit,
                return_pct=round(net,3), drawdown_pct=round(dd,3),
                entries=int(entries), halted=bool(halt))


def build():
    data = dict(load())

    report = {"name":"Bear Cross", "status":"Rejected • original hit both halts. Early Exit lost in both holdouts. No forward or selector allocation.",
              "variant":"Early Exit stands aside above the 20-session SMA and waits for a new bearish cross. Same costs and sizing. Exploratory after seeing original results.",
              "rules":"50-session SMA below 200: target 10% inverse. Otherwise cash. Rebalance next close. Halt at 10% closing drawdown, exit next close.",
              "units":"Percentage points on $10,000. Cash benchmark 0%. ETF hold = 10% buy and hold of inverse fund. Proxy hold = 10% buy and hold of underlying.",
              "source":"SIFT original test • Coinbase BTC-USD UTC and Yahoo Finance adjusted closes",
              "method":"Daily proxy costs 5 bp SPY or 37.5 bp BTC on turnover plus annual inverse carry 1% or 8%. ETF checks use adjusted fund prices with 5 bp turnover, no added carry. Prior UTC day for BTC at US signal close. One further ETF session to fill.",
              "forward_start":None}
    accounts = {"initial":10000, "type":"Historical simulations", "markets":{}}
    for asset, ticker in (("SPY","SH"), ("BTC","BITI")):
        s = data[asset].loc[:END]
        p = fund_prices(ticker, data["SPY"].index).loc[:END]
        sig = cross(s)
        variant = early_exit(s)
        etf_sig = (sig.shift(1) if asset=="BTC" else sig).reindex(p.index)
        etf_variant = (variant.shift(1) if asset=="BTC" else variant).reindex(p.index)
        if etf_sig.isna().any():
            raise ValueError("Missing signal")
        first = "2017" if asset=="BTC" else "2006"
        windows = {"Full":(first,END), "Early":(first,"2023"), "Holdout":("2024",END),
                   "2022":("2022","2022"), "2023":("2023","2023"),
                   "Crash":("2020-02-19","2020-03-23"), "Rebound":("2020-03-23","2020-12-31")}
        year = "2018" if asset=="BTC" else "2008"
        windows[year] = (year,year)
        row = report[asset] = {"fund":ticker,"asof":str(s.index[-1].date()),
                              "fund_asof":str(p.index[-1].date()),"signal":int(sig.iloc[-1])}
        models = dict(signals(s), **{"Bear Cross":sig, "Early Exit":variant})
        history = row["history"] = {}
        market = accounts["markets"][asset] = {}
        for label,(a,b) in windows.items():
            results = {k:replay(s,v,a,b,asset) for k,v in models.items()}
            fund = fund_run(p,etf_sig,a,b)
            if fund:
                results[ticker] = fund
                results[ticker+" Early Exit"] = fund_run(p,etf_variant,a,b)
                results["matched_proxy"] = replay(s,sig,fund["start"],fund["end"],asset)
            history[label] = results
            sample = s.loc[a:b]
            fee = .00375 if asset == "BTC" else .0005
            relative = sample / sample.iloc[0] / (1+fee)
            entries = []
            for name in models:
                m = results[name]
                entries.append(account(name,m["net"],m["dd"],m["entries"],m["halted"]))
            for weight in (.1, 1):
                path = 1 + weight*(relative-1)
                dd = (path/path.cummax().clip(lower=1)-1).min()
                entries.append(account(f"Buy and hold · {int(weight*100)}%",100*(path.iloc[-1]-1),100*dd,1,False))
            entries.append(account("Cash",0,0,0,False))
            market[label] = {"start":str(sample.index[0].date()),"end":str(sample.index[-1].date()),"accounts":entries}
    json.dumps(report, allow_nan=False)
    json.dumps(accounts, allow_nan=False)
    write_json(OUT,report)
    write_json(ROOT / "paper-10k.json",accounts)


if __name__ == "__main__":
    build()
