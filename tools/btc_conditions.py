#!/usr/bin/env python3
"""Bitcoin conditions board: compute the 0-100 composite and write data/btc_conditions.json.

Educational context only: a thermometer, not a forecast, not a trading signal. Free public data, no keys.
Never fails a publish by itself: any feed that errors is served from a small cache and marked stale (or n/a),
and if the whole run fails the previous data/btc_conditions.json is kept untouched (exit code 1).

Inputs (percentile-ranked against Bitcoin's own history, expanding window, higher = more stress):
  price/technicals (9) from CoinMetrics PriceUSD (Yahoo / Coinbase fill the latest day), sentiment/liquidity/macro (3):
  Fear & Greed (alternative.me), USD stablecoin supply (DefiLlama), VIX (Yahoo), plus an optional analyst stress read
  (public market commentary) read from an internal file kept OUTSIDE this public repo.
Derivatives (funding, basis, Coinbase premium) have no free long history yet and are shown as n/a.

The internal analyst file is read from $SIFT_ANALYST_FILE (default below). Only `stress_score`, `stress_post_date`,
`lean`, `lean_date` (and as_of as a date fallback) are used; nothing else from it is ever written to the public JSON.
"""
from __future__ import annotations

import json
import math
import os
import sys
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DEST = ROOT / "data" / "btc_conditions.json"
LIVE = Path(os.environ.get("SIFT_LIVE_DIR", "/workspace/btc_stress_research/live"))
ANALYST_FILE = Path(os.environ.get("SIFT_ANALYST_FILE", LIVE / "analyst_read.json"))
CACHE = LIVE / "cache"
ET = ZoneInfo("America/New_York")
STALE_DAYS = 14          # analyst read older than this is left out
MIN_HIST = 365           # days of an input before it enters the average
CHART_DAYS = 365
UA = {"User-Agent": "Mozilla/5.0 SIFT-conditions/1.0 (educational)", "Accept": "application/json"}

# feed -> max age (days) of the latest observation before it counts as stale
MAX_AGE = {"price": 3, "fng": 3, "stables": 4, "vix": 6}


def log(msg: str) -> None:
    print(f"btc_conditions: {msg}", file=sys.stderr)


def fetch_json(url: str, timeout: int = 40, tries: int = 3):
    last = None
    for i in range(tries):
        try:
            with urlopen(Request(url, headers=UA), timeout=timeout) as r:
                return json.loads(r.read())
        except Exception as e:  # noqa: BLE001 - any feed error is handled by the caller
            last = e
            time.sleep(1.0 * (i + 1))
    raise last


def cached(name: str, loader):
    """Run loader(); on success refresh the cache, on failure return the cached copy (marked stale)."""
    CACHE.mkdir(parents=True, exist_ok=True)
    path = CACHE / f"{name}.json"
    try:
        data = loader()
        path.write_text(json.dumps(data))
        return data, False
    except Exception as e:  # noqa: BLE001
        log(f"{name}: fetch failed ({type(e).__name__}: {e}); trying cache")
        if path.exists():
            return json.loads(path.read_text()), True
        return None, True


# ---------- feeds ----------
def load_coinmetrics():
    rows = []
    url = ("https://community-api.coinmetrics.io/v4/timeseries/asset-metrics?assets=btc&metrics=PriceUSD"
           "&frequency=1d&page_size=10000&pretty=false")
    while url:
        j = fetch_json(url)
        for d in j.get("data", []):
            if d.get("PriceUSD"):
                rows.append([d["time"][:10], float(d["PriceUSD"])])
        url = j.get("next_page_url")
    if len(rows) < 3000:
        raise ValueError("CoinMetrics history too short")
    return rows


def load_yahoo(symbol: str, start: int, key: str = "close"):
    end = int(time.time()) + 86400
    url = (f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}?period1={start}&period2={end}&interval=1d")
    res = fetch_json(url)["chart"]["result"][0]
    ts, q = res["timestamp"], res["indicators"]["quote"][0][key]
    rows = [[datetime.fromtimestamp(t, timezone.utc).date().isoformat(), float(c)] for t, c in zip(ts, q) if c is not None]
    if not rows:
        raise ValueError(f"no rows for {symbol}")
    return rows


def load_coinbase_recent():
    rows = fetch_json("https://api.exchange.coinbase.com/products/BTC-USD/candles?granularity=86400")
    out = [[datetime.fromtimestamp(r[0], timezone.utc).date().isoformat(), float(r[4])] for r in rows]
    return sorted(out)


def load_fng():
    j = fetch_json("https://api.alternative.me/fng/?limit=0&format=json")
    rows = [[datetime.fromtimestamp(int(d["timestamp"]), timezone.utc).date().isoformat(), float(d["value"])]
            for d in j["data"]]
    if len(rows) < 500:
        raise ValueError("Fear & Greed history too short")
    return sorted(rows)


def load_stables():
    j = fetch_json("https://stablecoins.llama.fi/stablecoincharts/all", timeout=90)
    rows = []
    for r in j:
        v = (r.get("totalCirculatingUSD") or {}).get("peggedUSD")
        if v:
            rows.append([datetime.fromtimestamp(int(r["date"]), timezone.utc).date().isoformat(), float(v)])
    if len(rows) < 500:
        raise ValueError("stablecoin history too short")
    return rows


def series(rows) -> pd.Series:
    s = pd.Series({pd.Timestamp(d): v for d, v in rows}).sort_index()
    return s[~s.index.duplicated(keep="last")]


# ---------- maths ----------
def wilder_rsi(close: pd.Series, n: int = 14) -> pd.Series:
    d = close.diff()
    ag = d.clip(lower=0).ewm(alpha=1 / n, min_periods=n, adjust=False).mean()
    al = (-d).clip(lower=0).ewm(alpha=1 / n, min_periods=n, adjust=False).mean()
    return 100 - 100 / (1 + ag / al.replace(0, np.nan))


def streak(flags) -> list[int]:
    out, s = [], 0
    for f in flags:
        s = s + 1 if f else 0
        out.append(s)
    return out


def pct_rank(vals: np.ndarray, i: int) -> float:
    """Percentile of vals[i] among finite vals[:i+1] (0-100); NaN if fewer than MIN_HIST observations."""
    if not np.isfinite(vals[i]):
        return float("nan")
    w = vals[: i + 1]
    w = w[np.isfinite(w)]
    if len(w) < MIN_HIST:
        return float("nan")
    return float(np.sum(w <= vals[i]) / len(w) * 100.0)


def band(score: float) -> str:
    return "Calm" if score < 40 else "Elevated" if score < 60 else "High" if score < 80 else "Extreme"


def money(x: float) -> str:
    return f"${x:,.0f}"


# ---------- analyst (internal file, outside the repo) ----------
def read_analyst(today: date) -> dict:
    out = {"score": None, "score_fresh": False, "score_date": None, "lean_vote": None, "lean_fresh": False,
           "lean_date": None, "lean": None}
    try:
        raw = json.loads(ANALYST_FILE.read_text())
    except Exception as e:  # noqa: BLE001
        log(f"analyst file unavailable ({type(e).__name__}); continuing without it")
        return out

    def when(*vals):
        for v in vals:
            if v:
                try:
                    return datetime.fromisoformat(str(v).replace("Z", "+00:00")).astimezone(ET).date()
                except Exception:  # noqa: BLE001
                    continue
        return None

    sd = when(raw.get("stress_post_date"), raw.get("as_of"))
    ld = when(raw.get("lean_date"), raw.get("as_of"), raw.get("stress_post_date"))
    sc = raw.get("stress_score")
    if isinstance(sc, (int, float)) and 0 <= sc <= 100:
        out["score"], out["score_date"] = float(sc), sd
        out["score_fresh"] = bool(sd and 0 <= (today - sd).days <= STALE_DAYS)
    lean = str(raw.get("lean") or "").strip().lower()
    vote = {"bullish": 1, "neutral": 0, "bearish": -1}.get(lean)
    if vote is not None:
        out["lean"], out["lean_vote"], out["lean_date"] = lean, vote, ld
        out["lean_fresh"] = bool(ld and 0 <= (today - ld).days <= STALE_DAYS)
    return out


# ---------- main computation ----------
def compute() -> dict:
    now_et = datetime.now(ET)
    stale_feeds, notes = [], []

    # price history: CoinMetrics primary, Yahoo fallback; latest days from Yahoo, then Coinbase
    cm, cm_stale = cached("coinmetrics", load_coinmetrics)
    yh, yh_stale = cached("yahoo_btc", lambda: load_yahoo("BTC-USD", 1410912000))
    cb, cb_stale = cached("coinbase_btc", load_coinbase_recent)
    base = series(cm) if cm else (series(yh) if yh else None)
    if base is None:
        raise RuntimeError("no BTC price history available")
    if cm is None:
        notes.append("CoinMetrics unavailable; Yahoo history used")
    close = base.copy()
    for extra, extra_stale in ((yh, yh_stale), (cb, cb_stale)):
        if extra:
            s = series(extra)
            newer = s[s.index > close.index.max()]
            if len(newer):
                close = pd.concat([close, newer])
    close = close.sort_index().astype(float)
    last = close.index.max()
    price_age = (now_et.date() - last.date()).days
    price_stale = price_age > MAX_AGE["price"]
    if price_stale:
        raise RuntimeError(f"latest BTC price is {price_age} days old")
    if cm_stale and yh_stale and cb_stale:
        stale_feeds.append("price")

    ath_s = close.cummax()
    peak_date = close[close == close.max()].index[-1]
    drawdown = close / ath_s - 1.0
    dsa = (last - peak_date).days
    weekly = close.resample("W-SUN").last()
    ma200d = close.rolling(200, min_periods=200).mean()
    ma200w = weekly.rolling(200, min_periods=200).mean().reindex(close.index, method="ffill")
    rsi = wilder_rsi(close)
    rsi_streak = pd.Series(streak((rsi < 30).fillna(False)), index=close.index)
    wk = weekly.pct_change()
    lw_w, s = [], 0
    for v in wk.values:
        if pd.isna(v):
            lw_w.append(s)
            continue
        s = s + 1 if v < 0 else 0
        lw_w.append(s)
    losing = pd.Series(lw_w, index=weekly.index).reindex(close.index, method="ffill")
    rvol = np.log(close / close.shift(1)).rolling(30, min_periods=30).std() * math.sqrt(365)

    # sentiment / liquidity / macro
    fng_rows, fng_stale = cached("fng", load_fng)
    stb_rows, stb_stale = cached("stables", load_stables)
    vix_rows, vix_stale = cached("vix", lambda: load_yahoo("%5EVIX", 946684800))

    def feed_state(name, rows, failed):
        if rows is None:
            return "n/a", None
        lastobs = pd.Timestamp(rows[-1][0])
        age = (now_et.date() - lastobs.date()).days
        return ("stale" if failed or age > MAX_AGE[name] else "ok"), lastobs

    fng_state, fng_last = feed_state("fng", fng_rows, fng_stale)
    stb_state, stb_last = feed_state("stables", stb_rows, stb_stale)
    vix_state, vix_last = feed_state("vix", vix_rows, vix_stale)

    idx = close.index
    fng = series(fng_rows).reindex(idx).ffill(limit=2) if fng_rows else pd.Series(np.nan, index=idx)
    stb30 = series(stb_rows).pct_change(30).reindex(idx, method="ffill") if stb_rows else pd.Series(np.nan, index=idx)
    vix = series(vix_rows).reindex(idx, method="ffill") if vix_rows else pd.Series(np.nan, index=idx)

    stress = pd.DataFrame({
        "ath_drawdown": -drawdown, "ret_7d": -close.pct_change(7), "ret_30d": -close.pct_change(30),
        "vs_200w": -(close / ma200w - 1.0), "vs_200d": -(close / ma200d - 1.0), "rsi14": -rsi,
        "rsi_streak": rsi_streak.astype(float), "losing_weeks": losing.astype(float), "rvol_30": rvol,
        "fear_greed_inv": 100 - fng, "stables_30d": -stb30, "vix": vix,
    }, index=idx)
    # an input that is stale or failed is left out of the average (value still shown)
    excluded = {k for k, st in (("fear_greed_inv", fng_state), ("stables_30d", stb_state), ("vix", vix_state))
                if st != "ok"}
    for k in excluded:
        stale_feeds.append(k)

    n = len(idx)
    chart_start = max(0, n - CHART_DAYS - 1)
    cols = list(stress.columns)
    vals = {c: stress[c].to_numpy(dtype=float) for c in cols}
    # percentiles for the chart window (SIFT-calculated inputs only, no analyst read: it has no history)
    chart_scores, chart_dates, chart_prices = [], [], []
    last_pct = {}
    for i in range(chart_start, n):
        ps = {c: pct_rank(vals[c], i) for c in cols if c not in excluded}
        ok = [v for v in ps.values() if math.isfinite(v)]
        if i == n - 1:
            last_pct = ps
        if len(ok) >= 7:
            chart_scores.append(round(sum(ok) / len(ok), 1))
            chart_dates.append(idx[i].date().isoformat())
            chart_prices.append(round(float(close.iloc[i]), 0))
    if len(chart_scores) < 200:
        raise RuntimeError("chart history too short; refusing to publish a partial board")

    price_keys = ["ath_drawdown", "ret_7d", "ret_30d", "vs_200w", "vs_200d", "rsi14", "rsi_streak", "losing_weeks", "rvol_30"]
    sift_pcts = {c: v for c, v in last_pct.items() if math.isfinite(v)}
    if sum(1 for k in price_keys if k in sift_pcts) < 7:
        raise RuntimeError("fewer than 7 price inputs available")
    price_score = float(np.mean([sift_pcts[k] for k in price_keys if k in sift_pcts]))
    sift_score = float(np.mean(list(sift_pcts.values())))

    analyst = read_analyst(now_et.date())
    parts = list(sift_pcts.values())
    if analyst["score"] is not None and analyst["score_fresh"]:
        parts.append(analyst["score"])
    composite = float(np.mean(parts))

    # raw values for display
    L = last
    v = {
        "price": float(close.loc[L]), "ath": float(close.max()), "dd": float(drawdown.loc[L] * 100),
        "r7": float(close.pct_change(7).loc[L] * 100), "r30": float(close.pct_change(30).loc[L] * 100),
        "ma200d": float(ma200d.loc[L]), "ma200w": float(ma200w.loc[L]),
        "vs200d": float((close / ma200d - 1).loc[L] * 100), "vs200w": float((close / ma200w - 1).loc[L] * 100),
        "rsi": float(rsi.loc[L]), "rsi_streak": int(rsi_streak.loc[L]), "losing": int(losing.loc[L]),
        "rvol": float(rvol.loc[L] * 100),
        "fng": float(fng.loc[L]) if np.isfinite(fng.loc[L]) else None,
        "stb": float(stb30.loc[L] * 100) if np.isfinite(stb30.loc[L]) else None,
        "vix": float(vix.loc[L]) if np.isfinite(vix.loc[L]) else None,
    }

    # ---- possible_direction_v1 ----
    votes = {}
    if analyst["lean_vote"] is not None and analyst["lean_fresh"]:
        votes["analyst_lean"] = analyst["lean_vote"]
    votes["price_vs_200_week_average"] = 1 if v["vs200w"] >= 0 else -1
    votes["price_vs_200_day_average"] = 1 if v["vs200d"] >= 0 else -1
    votes["thirty_day_return"] = 0 if v["r30"] == 0 else (1 if v["r30"] > 0 else -1)
    vsum = sum(votes.values())
    direction = "Bullish" if vsum >= 2 else "Bearish" if vsum <= -2 else "Neutral"

    def row(rid, label, value_text, pct, note=None, status="ok"):
        return {"id": rid, "label": label, "value": value_text,
                "percentile": None if pct is None or not math.isfinite(pct) else round(float(pct), 1),
                "note": note, "status": status}

    def st_row(rid, label, text, key, note, state):
        pct = last_pct.get(key) if state == "ok" else None
        if state == "ok" and (pct is None or not math.isfinite(pct)):
            state = "n/a"
        if state != "ok":
            note = (note + " " if note else "") + ("Latest feed is out of date, so it is left out of the average." if state == "stale"
                                                   else "No data available, so it is left out of the average.")
        return row(rid, label, text if text else "n/a", pct, note, state)

    P = last_pct
    price_rows = [
        row("ath_drawdown", "Drawdown from all-time high", f"{v['dd']:.1f}%", P["ath_drawdown"]),
        row("vs_200w", "Price vs 200-week average", f"{v['vs200w']:+.1f}%", P["vs_200w"], f"Average {money(v['ma200w'])}"),
        row("vs_200d", "Price vs 200-day average", f"{v['vs200d']:+.1f}%", P["vs_200d"], f"Average {money(v['ma200d'])}"),
        row("ret_30d", "30-day return", f"{v['r30']:+.1f}%", P["ret_30d"]),
        row("ret_7d", "7-day return", f"{v['r7']:+.1f}%", P["ret_7d"]),
        row("rsi14", "Daily RSI (14)", f"{v['rsi']:.1f}", P["rsi14"]),
        row("rsi_streak", "Days in a row with RSI below 30", f"{v['rsi_streak']} days", P["rsi_streak"]),
        row("losing_weeks", "Losing weeks in a row", f"{v['losing']} weeks", P["losing_weeks"]),
        row("rvol_30", "30-day realized volatility", f"{v['rvol']:.0f}% annualized", P["rvol_30"]),
    ]
    senti_rows = [
        st_row("fear_greed", "Fear & Greed Index", None if v["fng"] is None else f"{v['fng']:.0f}",
               "fear_greed_inv", "Crypto Fear & Greed from alternative.me; inverted so fear reads as stress.", fng_state),
        st_row("stablecoins", "Stablecoin supply, 30-day change", None if v["stb"] is None else f"{v['stb']:+.1f}%",
               "stables_30d", "USD-pegged stablecoin supply from DefiLlama; shrinking supply reads as stress.", stb_state),
        st_row("vix", "VIX", None if v["vix"] is None else f"{v['vix']:.1f}", "vix",
               f"Equity-market volatility, latest U.S. close {vix_last.strftime('%b %-d, %Y') if vix_last is not None else 'n/a'}.", vix_state),
    ]
    if analyst["score"] is None:
        a_row = row("analyst_read", "Analyst stress read", "n/a", None,
                    "Published stress reading from public market commentary. None on file.", "n/a")
    elif analyst["score_fresh"]:
        a_row = row("analyst_read", "Analyst stress read", f"{analyst['score']:.0f}", analyst["score"],
                    f"Published 0\u2013100 stress reading from public market commentary, dated "
                    f"{analyst['score_date'].strftime('%b %-d, %Y')}. Counts as one equal-weight input while it is "
                    f"no more than {STALE_DAYS} days old.", "ok")
    else:
        a_row = row("analyst_read", "Analyst stress read", f"{analyst['score']:.0f}", None,
                    f"Latest reading is dated {analyst['score_date'].strftime('%b %-d, %Y') if analyst['score_date'] else 'unknown'}, "
                    f"more than {STALE_DAYS} days old, so it is left out of the average.", "stale")
    deriv_note = "No reliable free feed with enough history yet, so it is left out of the average."
    deriv_rows = [row("funding", "Perp funding rate, 3-day average", "n/a", None, deriv_note, "n/a"),
                  row("basis", "Perp basis, annualized", "n/a", None, deriv_note, "n/a"),
                  row("cb_premium", "Coinbase premium", "n/a", None, deriv_note, "n/a")]

    n_sift = len(sift_pcts)
    n_ext = sum(1 for p in sift_pcts.values() if p >= 95)
    out = {
        "builtAt": now_et.isoformat(timespec="seconds"),
        "as_of_date": last.date().isoformat(),
        "as_of_label": now_et.strftime("%b %-d, %Y, %-I:%M %p ET"),
        "composite": round(composite, 1),
        "band": band(composite),
        "n_inputs": len(parts),
        "n_sift": n_sift,
        "n_extreme": n_ext,
        "price_components_score": round(price_score, 1),
        "sift_only_score": round(sift_score, 1),
        "analyst_included": bool(analyst["score"] is not None and analyst["score_fresh"]),
        "btc": {"price": round(v["price"], 0), "ath": round(v["ath"], 0), "ath_date": peak_date.date().isoformat(),
                "drawdown_pct": round(v["dd"], 1), "days_since_ath": dsa},
        "direction": {
            "rule": "possible_direction_v1", "label": direction, "vote_sum": vsum, "votes": votes,
            "caption": "A guide, not a forecast.",
            "description": ("Sum up to four votes of +1 or -1. Public analyst lean: +1 bullish, 0 neutral, -1 bearish "
                            f"(dropped if missing or older than {STALE_DAYS} days). SIFT votes: +1 if price is at or above "
                            "the 200-week average, else -1; +1 if at or above the 200-day average, else -1; +1 if the "
                            "30-day return is positive, 0 if exactly zero, else -1. Sum of +2 or more is Bullish, "
                            "-2 or less is Bearish, anything between is Neutral."),
        },
        "groups": [
            {"title": "Price and technicals", "rows": price_rows},
            {"title": "Sentiment, liquidity and macro", "rows": senti_rows},
            {"title": "Public commentary", "rows": [a_row]},
            {"title": "Derivatives (not in the average)", "rows": deriv_rows},
        ],
        "chart": {"dates": chart_dates, "score": chart_scores, "price": chart_prices,
                  "note": "Line shows the SIFT-calculated inputs only; the analyst read has no history."},
        "stale_feeds": sorted(set(stale_feeds)), "notes": notes,
    }
    return out


def main() -> int:
    try:
        out = compute()
    except Exception as e:  # noqa: BLE001
        log(f"FAILED, keeping previous {DEST.name}: {type(e).__name__}: {e}")
        return 1
    DEST.parent.mkdir(parents=True, exist_ok=True)
    tmp = DEST.with_suffix(".tmp")
    tmp.write_text(json.dumps(out, indent=1) + "\n")
    tmp.replace(DEST)
    log(f"ok composite={out['composite']} band={out['band']} direction={out['direction']['label']} "
        f"inputs={out['n_inputs']} stale={out['stale_feeds']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
