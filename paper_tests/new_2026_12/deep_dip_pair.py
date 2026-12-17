"""Paired paper replay from a dated membership list and confirmed session bars.

Input JSON contains date, previous_session, members (Yahoo symbols), and bars:
symbol -> open, close, sma25; SPY also requires sma200. A separate dated
input is kept for every session. Replay accepts inputs in session order.
"""
import json
import math
import sys
from pathlib import Path

FEE = .0005
START = "2026-12-17"


def empty():
    return dict(cash=10000., peak=10000., positions={}, entries=[], exits=[],
                halted=False, equity=10000., max_drawdown=0., fills=[])


def number(value):
    if not isinstance(value, (float, int)) or not math.isfinite(value) or value <= 0:
        raise ValueError("Nonpositive or missing price/average")
    return value


def sell(book, ticker, price, date):
    pos = book["positions"].pop(ticker)
    book["cash"] += pos["units"] * price * (1-FEE)
    book["fills"].append([date, ticker, "exit", price])


def step(book, day, filtered):
    bars, date = day["bars"], day["date"]
    for ticker in book["exits"]:
        sell(book, ticker, bars[ticker]["open"], date)
    book["exits"] = []
    for ticker in book["entries"] if not book["halted"] else []:
        if book["cash"] < 1000*(1+FEE):
            break
        price = bars[ticker]["open"]
        book["positions"][ticker] = dict(units=1000/price, price=price, age=-1)
        book["cash"] -= 1000*(1+FEE)
        book["fills"].append([date, ticker, "entry", price])
    book["entries"] = []
    for ticker, pos in list(book["positions"].items()):
        price = bars[ticker]["close"]
        pos["age"] += 1
        if price/pos["price"]-1 <= -.15:
            sell(book, ticker, price, date)
        elif price >= bars[ticker]["sma25"] or pos["age"] >= 20:
            book["exits"].append(ticker)
    equity = book["cash"] + sum(pos["units"]*bars[t]["close"] for t,pos in book["positions"].items())
    book["peak"] = max(book["peak"], equity)
    book["max_drawdown"] = min(book["max_drawdown"], equity/book["peak"]-1)
    book["equity"] = equity
    if book["max_drawdown"] <= -.10:
        book["halted"] = True
        book["exits"] = sorted(book["positions"])
    spy = bars["SPY"]
    if not book["halted"] and (not filtered or spy["close"] > spy["sma200"]):
        dips = sorted(day["members"], key=lambda t: (bars[t]["close"]/bars[t]["sma25"], t))
        book["entries"] = [t for t in dips if t not in book["positions"]
                           and 1-bars[t]["close"]/bars[t]["sma25"] >= .20][:10-len(book["positions"])]


def main(inputs):
    state = dict(start=START, as_of=None, status="Awaiting first verified session",
                 baseline=empty(), filtered=empty(), spy_units=None, spy_equity=None)
    for path in inputs:
        day = json.loads(Path(path).read_text())
        date, members, bars = day["date"], day["members"], day["bars"]
        if date < START or (state["as_of"] and (date <= state["as_of"] or day["previous_session"] != state["as_of"])):
            raise ValueError("Out-of-order or missing session")
        if not 490 <= len(set(members)) == len(members) <= 510 or "SPY" in members:
            raise ValueError("Invalid membership snapshot")
        required = set(members) | {"SPY"}
        for arm in ("baseline","filtered"):
            required |= set(state[arm]["positions"]) | set(state[arm]["entries"])
        for ticker in required:
            for field in ("open","close","sma200" if ticker=="SPY" else "sma25"):
                number(bars[ticker][field])
        if state["spy_units"] is None:
            state["spy_units"] = 10000 / (bars["SPY"]["open"]*(1+FEE))
        state["spy_equity"] = state["spy_units"] * bars["SPY"]["close"]
        step(state["baseline"], day, False)
        step(state["filtered"], day, True)
        state.update(as_of=date, status="Paper testing")
    return state


if __name__ == "__main__":
    print(json.dumps(main(sys.argv[1:]), indent=2, allow_nan=False))
