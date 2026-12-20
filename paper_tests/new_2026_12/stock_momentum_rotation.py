"""Paper-only monthly SPY/QQQ rotation. Input: Yahoo chart JSON for SPY QQQ BIL."""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ASSETS = ("SPY", "QQQ", "BIL")
FEE = .0005
END = "2026-12-11"


def read_prices(paths):
    prices = {}
    for symbol, path in zip(ASSETS, paths, strict=True):
        chart = json.loads(Path(path).read_text())["chart"]["result"][0]
        if chart["meta"]["symbol"] != symbol or chart["meta"]["dataGranularity"] != "1d":
            raise ValueError(f"Unexpected data for {symbol}")
        dates = pd.to_datetime(chart["timestamp"], unit="s").normalize()
        closes = pd.Series(chart["indicators"]["adjclose"][0]["adjclose"], index=dates)
        prices[symbol] = closes.loc["2007-05-30":END]
    panel = pd.DataFrame(prices)
    if not panel.index.is_unique or not panel.index.is_monotonic_increasing or not (
        np.isfinite(panel).all().all() and (panel > 0).all().all()
    ):
        raise ValueError("Missing or invalid adjusted closes")
    return panel


def signals(panel):
    months = panel.index.to_period("M")
    month_end = panel[(months != months[-1]) & ~months.duplicated(keep="last")]
    returns = month_end.pct_change(12)
    stocks = returns[["SPY", "QQQ"]]
    leader = stocks.fillna(-np.inf).idxmax(axis=1)
    eligible = stocks.max(axis=1) > returns.BIL
    choice = leader.where(eligible, "BIL")
    return choice.reindex(panel.index).ffill().shift(1).fillna("BIL")


def replay(panel, start, end, strategy, choices, stock_weights=None):
    window = panel.loc[start:end]
    holdings = np.zeros(3)
    cash = peak = 10000.
    worst = 0.
    halted = False
    reallocations = 0
    months = panel.index.to_period("M")
    fill_days = set(panel.index[~months.duplicated(keep="first")])
    for i, (day, *prices) in enumerate(window.itertuples(name=None)):
        px = np.array(prices)
        value = holdings * px
        equity = cash + value.sum()
        choice = choices[day]
        if halted and holdings.any():
            cash = equity - FEE * value.sum()
            holdings[:] = 0.
        elif i == 0 or (strategy == "rotation" and day in fill_days and not halted):
            weights = np.zeros(3)
            if strategy == "rotation":
                stock_weight = .25 if stock_weights is None else stock_weights.at[day]
                weights[2] = 1 - stock_weight
                weights[ASSETS.index(choice)] += stock_weight
            else:
                weights = np.array({"SPY":[1,0,0],"BIL":[0,0,1],"fixed":[.25,0,.75]}[strategy])
            net = equity
            for _ in range(8):
                net = equity - FEE * abs(weights * net - value).sum()
            holdings = weights * net / px
            cash = 0.
            reallocations += 1
        equity = cash + (holdings * px).sum()
        peak = max(peak, equity)
        worst = min(worst, equity / peak - 1.)
        halted |= strategy == "rotation" and worst <= -.10
    years = (window.index[-1]-window.index[0]).days / 365.2425
    return dict(start=str(window.index[0].date()),end=str(window.index[-1].date()),ending=round(equity,2),
                totalReturn=equity/10000-1,cagr=(equity/10000)**(1/years)-1,drawdown=worst,
                halted=bool(halted),rebalances=reallocations)


if __name__ == "__main__":
    panel = read_prices(sys.argv[1:])
    choice = signals(panel)
    windows = {"early":("2009","2019"),"holdout":("2020",END),
               "continuous":("2009",END),"2022":("2022","2022")}
    print(json.dumps({k:{s:replay(panel,a,b,s,choice) for s in ("rotation","SPY","BIL","fixed")}
                      for k,(a,b) in windows.items()},indent=2,allow_nan=False))
