"""Daily market readings only. No ledger reads, fills or writes. Requires exchange-calendars."""
from datetime import datetime, timezone, timedelta
from pathlib import Path
import json
import math
import sys
from urllib.request import Request, urlopen

import exchange_calendars as xc
import pandas as pd
from bear_lab import signals, BTC

OUT = Path(__file__).resolve().parents[2] / "data/market-match.json"
YAHOO = "https://query1.finance.yahoo.com/v8/finance/chart/SPY?range=2y&interval=1d"
BACKUP = "https://api.stockanalysis.com/api/symbol/e/SPY/history?range=2Y"


def fetch(url):
    with urlopen(Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=20) as response:
        return json.load(response)


def calendar(now):
    cal = xc.get_calendar("XNYS", start=now.date()-timedelta(days=500),
                          end=now.date()+timedelta(days=20))
    ready = cal.schedule["close"] + pd.Timedelta(minutes=30)
    usable = ready[ready <= now]
    return usable.index[-225:].tz_localize(None), ready.iloc[len(usable)]


def points(source, payload):
    if source == "Yahoo Finance":
        row = payload["chart"]["result"][0]
        if row["meta"]["symbol"] != "SPY" or row["meta"]["dataGranularity"] != "1d":
            raise ValueError("Wrong symbol or interval")
        return zip(pd.to_datetime(row["timestamp"], unit="s", utc=True).tz_convert(
            "America/New_York").tz_localize(None).normalize(),
            row["indicators"]["adjclose"][0]["adjclose"], strict=True)
    if source == "Stock Analysis":
        return ((pd.Timestamp(r["t"]), r["a"]) for r in payload["data"])
    return ((pd.Timestamp(row[0], unit="s"), row[4]) for row in payload)


def reading(asset, now, get=fetch):
    if asset == "SPY":
        dates, due = calendar(now)
        feeds = [("Yahoo Finance", YAHOO), ("Stock Analysis", BACKUP)]
    else:
        midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
        dates = pd.date_range(midnight.date()-timedelta(days=1), periods=225, freq="-1D")[::-1]
        due = midnight + timedelta(days=1, minutes=30)
        feeds = [("Coinbase", BTC)]
    for source, url in feeds:
        try:
            pairs = list(points(source, get(url)))
            s = pd.Series([v for _, v in pairs], index=[d for d, _ in pairs], dtype=float).reindex(dates)
            if len(s) != 225 or not all(math.isfinite(v) and v > 0 for v in s):
                raise ValueError("Missing or invalid completed close")
            model = signals(s)
            state = {1:"Uptrend", 0:"Mixed", -1:"Downtrend"}[model["Chameleon"].iloc[-1]]
            if model["Bull Trap"].iloc[-1] == -1:
                state = "Failed rally"
            return dict(asof=str(dates[-1].date()), source=source, condition=state,
                        close=round(float(s.iloc[-1]), 2), sma20=round(float(s.tail(20).mean()), 2),
                        sma200=round(float(s.tail(200).mean()), 2), next_due=due.isoformat(),
                        updated=datetime.now(timezone.utc).isoformat(timespec="seconds"))
        except Exception as exc:
            print(f"{asset} {source}: {exc}", file=sys.stderr)
    return None


def main():
    now = datetime.now(timezone.utc)
    data = json.loads(OUT.read_text()) if OUT.exists() else {}
    count = 0
    for asset in ("SPY", "BTC"):
        try:
            row = reading(asset, now)
            if row and row["asof"] >= data.get(asset, {}).get("asof", ""):
                data[asset] = row
                count += 1
        except Exception as exc:
            print(f"{asset} unchanged: {exc}", file=sys.stderr)
    if not count:
        raise SystemExit("No new verified readings")
    tmp = OUT.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2, allow_nan=False)+"\n")
    tmp.replace(OUT)


if __name__ == "__main__":
    main()
