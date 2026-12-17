"""Capture today's completed session only (pandas, lxml, yfinance, exchange-calendars)."""
import io
import json
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen

import exchange_calendars as xc
import pandas as pd
import yfinance as yf

from deep_dip_pair import START, main

ROOT = Path(__file__).resolve().parents[2] / "data/deep-dip-pair"
URL = "https://en.wikipedia.org/wiki/List_of_S%26P_500_companies"


def capture():
    now = pd.Timestamp(datetime.now(timezone.utc))
    calendar = xc.get_calendar("XNYS", end=now.date()+pd.Timedelta(days=10))
    date = str(now.tz_convert("America/New_York").date())
    if date < START or not calendar.is_session(date):
        return
    if now < calendar.session_close(date) + pd.Timedelta(minutes=30):
        raise ValueError("Session data is not ready")
    target = ROOT / f"session-{date}.json"
    prior = sorted(ROOT.glob("session-*.json"))
    if target.exists():
        return
    previous = str(calendar.previous_session(date).date())
    expected = START if not prior else str(calendar.next_session(json.loads(prior[-1].read_text())["date"]).date())
    if date != expected:
        raise ValueError(f"Missing membership snapshot for {expected}; do not skip a session")
    req = Request(URL, headers={"User-Agent":"SIFT Paper Research"})
    with urlopen(req,timeout=25) as response:
        table = pd.read_html(io.BytesIO(response.read()), attrs={"id":"constituents"})[0]
    members = sorted(table.Symbol.str.replace(".","-",regex=False).tolist())
    state = main(prior)
    required = set(members) | {"SPY"}
    for arm in ("baseline","filtered"):
        required |= set(state[arm]["positions"]) | set(state[arm]["entries"])
    bars = {}
    for block in [sorted(required)[i:i+40] for i in range(0,len(required),40)]:
        frame = yf.download(block,period="1y",auto_adjust=False,group_by="ticker",progress=False,threads=4)
        for t in block:
            data = frame[t].loc[:date]
            span = 200 if t=="SPY" else 25
            recent = data.reindex(calendar.sessions_in_range(data.index[0].date(),date).tz_localize(None)).tail(span)
            if len(recent)!=span or str(recent.index[-1].date())!=date:
                raise ValueError(f"Insufficient consecutive history for {t}")
            bars[t] = {"open":float(recent.Open.iloc[-1]),"close":float(recent.Close.iloc[-1]),
                       f"sma{span}":float(recent.Close.mean(skipna=False))}
    temp = target.with_suffix(".tmp")
    temp.write_text(json.dumps(dict(date=date,previous_session=previous,members=members,source=URL,bars=bars),
                               indent=2,allow_nan=False)+"\n")
    result = main([*prior,temp])
    temp.replace(target)
    (ROOT/"status.json").write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")


if __name__ == "__main__":
    capture()
