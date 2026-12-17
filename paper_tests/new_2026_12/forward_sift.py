"""Forward SIFT Strategy. Historical paper comparison through 2026-12-11."""
import json
import pandas as pd
from bear_lab import SPY, ROOT, get, signals
from reserve import bills, run
from bear_cross import END

WINDOWS = {"early": ("2008-01-01", "2019-12-31"),
           "holdout": ("2020-01-01", END),
           "continuous": ("2008-01-01", END),
           "2022": ("2022-01-01", "2022-12-31")}


def monthly_target(price):
    month = price.index.to_period("M")
    # The final month is incomplete at the frozen end date.
    month_ends = price[(~month.duplicated(keep="last")) & (month < month[-1])]
    rising = month_ends > month_ends.rolling(10).mean()
    return rising.reindex(price.index).ffill().eq(True)


def main():
    endpoint = SPY.format(1797120000)
    data = get(endpoint)["chart"]["result"][0]
    if data["meta"]["symbol"] != "SPY" or data["meta"]["dataGranularity"] != "1d":
        raise ValueError("Unexpected SPY data")
    price = pd.Series(data["indicators"]["adjclose"][0]["adjclose"],
                      index=pd.to_datetime(data["timestamp"],unit="s").normalize()).loc[:END]
    if not price.between(.001,1e6).all() or not price.index.is_monotonic_increasing or not price.index.is_unique:
        raise ValueError("Invalid SPY closes")
    reserve = bills(price)
    target = monthly_target(price)
    baseline = signals(price)["Chameleon"].eq(1)
    results = {}
    for name, (start,end) in WINDOWS.items():
        results[name] = {
            "variant": run(price,reserve,target,start,end,"SPY","Reserve Trend"),
            "baseline": run(price,reserve,baseline,start,end,"SPY","Reserve Trend"),
            "fixed_mix": run(price,reserve,target,start,end,"SPY","Fixed mix"),
            "bills": run(price,reserve,target,start,end,"SPY","Bills only"),
            "cash": {"ending":10000,"drawdown_pct":0},
        }
    print(json.dumps(results,indent=2,allow_nan=False))


if __name__ == "__main__":
    main()
