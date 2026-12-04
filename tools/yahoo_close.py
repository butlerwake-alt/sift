#!/usr/bin/env python3
"""Official session closes from Yahoo's public spark endpoint. Paper only; read-only HTTP.

Data note (Dec 3, 2026): after the close, Yahoo's daily chart / yfinance download often shows
today's row with the Open but a null Close (sometimes for hours). The spark endpoint's meta still
carries regularMarketPrice stamped at the session end (= the official close), plus the day's
high, low and volume. official_closes() returns those values ONLY when regularMarketTime is at or
after that session's regular-market end, so an intraday price can never be returned as a close.
"""
from __future__ import annotations

import datetime as dt
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from zoneinfo import ZoneInfo

NY = ZoneInfo("America/New_York")
UA = "Mozilla/5.0 (SIFT paper research; read-only)"
SPARK = "https://query1.finance.yahoo.com/v7/finance/spark"
BATCH = 20


def _get(url: str, tries: int = 4):
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            last = e
            if e.code in (400, 404):
                raise
        except Exception as e:  # noqa: BLE001
            last = e
        time.sleep(2 ** i)
    raise RuntimeError(f"spark failed: {last}")


def official_closes(symbols, day: dt.date | None = None, log=None) -> dict[str, dict]:
    """{symbol: {"close", "high", "low", "volume", "time"}} for symbols whose last regular session
    is `day` (ET) and has finished. Symbols that are unknown or still trading are left out."""
    day = day or dt.datetime.now(NY).date()
    syms = sorted({s for s in symbols if s})
    out: dict[str, dict] = {}
    for i in range(0, len(syms), BATCH):
        chunk = syms[i:i + BATCH]
        url = SPARK + "?" + urllib.parse.urlencode({"symbols": ",".join(chunk), "range": "1d", "interval": "1d"})
        try:
            js = _get(url)
        except Exception as e:  # noqa: BLE001
            if log:
                log(f"official close lookup failed for {len(chunk)} symbols: {e}")
            continue
        for res in (js.get("spark") or {}).get("result") or []:
            try:
                meta = res["response"][0]["meta"]
                t = int(meta["regularMarketTime"])
                end = int(((meta.get("currentTradingPeriod") or {}).get("regular") or {}).get("end") or 0)
                when = dt.datetime.fromtimestamp(t, NY)
                if when.date() != day or not end or t < end - 60:
                    continue
                px = float(meta["regularMarketPrice"])
                if px > 0:
                    out[res["symbol"]] = dict(close=px, high=meta.get("regularMarketDayHigh"),
                                              low=meta.get("regularMarketDayLow"),
                                              volume=meta.get("regularMarketVolume"), time=when.isoformat())
            except (KeyError, IndexError, TypeError, ValueError):
                continue
    return out


def session_over(now: dt.datetime | None = None) -> bool:
    now = now or dt.datetime.now(NY)
    return now.weekday() < 5 and (now.hour, now.minute) >= (16, 15)


if __name__ == "__main__":
    import sys
    print(json.dumps(official_closes(sys.argv[1:] or ["SPY"]), indent=1))
