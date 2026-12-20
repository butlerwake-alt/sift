"""One sizing change to the stock rotation. Same Yahoo JSON CLI inputs."""
import json
import sys

import numpy as np

from stock_momentum_rotation import END, read_prices, replay, signals


def volatility_weights(panel, choice):
    # Shift one session to match the month-end signal and next-close fill.
    vol = panel[["SPY", "QQQ"]].pct_change().rolling(20).std() * np.sqrt(252)
    risk = vol.shift(1)
    weights = (.06 / risk).clip(upper=.50)
    return weights.SPY.where(choice == "SPY", weights.QQQ.where(choice == "QQQ", 0))


if __name__ == "__main__":
    prices = read_prices(sys.argv[1:])
    choice = signals(prices)
    weights = volatility_weights(prices, choice)
    windows = {"early": ("2009", "2019"), "holdout": ("2020", END),
               "continuous": ("2009", END), "2022": ("2022", "2022")}
    results = {}
    for name, (start, end) in windows.items():
        variant = replay(prices, start, end, "rotation", choice, weights)
        variant["baseline"] = replay(prices, start, end, "rotation", choice)
        variant["fixed_mix"] = replay(prices, start, end, "fixed", choice)
        results[name] = variant
    print(json.dumps(results, indent=2, allow_nan=False))
