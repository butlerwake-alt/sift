"""Shared data-handling helper for the box paper engines (regime_paper, social_paper nasdaq_top5). PAPER ONLY.

Data note (Nov 30, 2026): Yahoo's daily download sometimes publishes a session row with the close
NaN for some tickers while volume and intraday bars exist (Nov 30, 2026: META, ABBV, PLTR, ... at 8:45 PM ET).
- fill_today(df): only for a trailing row dated today (ET) and only after 4:30 PM ET, fill those NaN closes
  with Yahoo's post-close last price (fast_info.last_price = the official close; SPY matched to the cent).
  Every fill is appended to fills.jsonl with source and time.
- apply_recorded(df): re-apply recorded fills to cells that are still NaN on later runs, so a filled
  session never turns into a mid-series hole. Yahoo's own value wins once it appears.
No rule changes; closes only (no highs/lows)."""
import datetime as dt, json, os
from zoneinfo import ZoneInfo
import pandas as pd
P = "/workspace/paper_data/stock_close_fills.jsonl"
NY = ZoneInfo("America/New_York")

def _load():
    if not os.path.exists(P): return []
    return [json.loads(l) for l in open(P) if l.strip()]

def apply_recorded(df):
    for r in _load():
        d = pd.Timestamp(r["date"])
        for idx in df.index:
            if pd.Timestamp(idx).date() == d.date() and r["ticker"] in df.columns and pd.isna(df.at[idx, r["ticker"]]):
                df.at[idx, r["ticker"]] = r["close"]
    return df

def fill_today(df, log=print):
    if len(df) < 2: return df
    now = dt.datetime.now(NY); last = pd.Timestamp(df.index[-1])
    if last.date() != now.date() or (now.hour, now.minute) < (16, 30): return df
    miss = [c for c in df.columns if pd.isna(df.iloc[-1][c]) and pd.notna(df.iloc[-2][c])]
    if not miss: return df
    import yfinance as yf
    seen = {(r["date"], r["ticker"]) for r in _load()}; got = []
    for t in miss:
        try:
            v = float(yf.Ticker(t).fast_info.last_price)
            if v > 0:
                df.at[df.index[-1], t] = v; got.append(t)
                if (str(last.date()), t) not in seen:
                    with open(P, "a") as f:
                        f.write(json.dumps(dict(date=str(last.date()), ticker=t, close=v, source="yahoo fast_info.last_price after close",
                                                filled_et=now.isoformat(timespec="seconds"))) + "\n")
        except Exception as e:
            log(f"close fill {t}: {e}")
    if got: log(f"filled {len(got)} missing {last.date()} closes from Yahoo's post-close price (see {P})")
    return df
