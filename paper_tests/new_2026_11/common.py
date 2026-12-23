#!/usr/bin/env python3
"""Shared helpers for the Nov 2026 new paper experiments. Paper only."""
from __future__ import annotations

import csv
import json
import math
import os
import time
from dataclasses import dataclass, asdict
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import requests
import yfinance as yf

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
NY = ZoneInfo("America/New_York")
TODAY = datetime.now(NY).date()
FORWARD_START = date(2026, 11, 27)
EXPERIMENT_LABEL = "New experiment, started November 27, 2026"
CAPITAL = 10_000.0

# Desk usual: stocks 0.05%/side, crypto 0.25%/side. New tests use 1.5x.
STOCK_FEE = 0.0005 * 1.5  # 0.075%
CRYPTO_FEE = 0.0025 * 1.5  # 0.375%
GRID_FEE = 0.001 * 1.5  # strategy states 0.1%; apply 1.5x → 0.15%

CACHE = HERE / "cache"
CACHE.mkdir(parents=True, exist_ok=True)


def money(v: float) -> str:
    return f"${v:,.2f}"


def pct(v: float) -> str:
    if abs(v) < 5e-5:
        return "0.00%"
    sign = "+" if v > 0 else "−"
    return f"{sign}{abs(v) * 100:.2f}%"


def ensure_dir(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    return path


def flatten_yf(df: pd.DataFrame) -> pd.DataFrame:
    if isinstance(df.columns, pd.MultiIndex):
        df = df.copy()
        df.columns = df.columns.get_level_values(0)
    return df


def _cache_path(key: str) -> Path:
    safe = "".join(c if c.isalnum() or c in "-_." else "_" for c in key)
    return CACHE / f"{safe}.pkl"


# ---------------------------------------------------------------- completed bars only ----
# Data note (Dec 3, 2026): runs during the trading day used to store today's still-forming Yahoo row
# (and the forming UTC crypto candle) as if it were a close, then rewrite it in the evening. These
# helpers keep only COMPLETED bars: a stock session counts only after 4:15 PM ET once its close is
# known (missing closes are filled from Yahoo's official session close, tools/yahoo_close.py, or the
# row is held back), and a crypto daily candle counts only after its UTC day has ended.
STOCK_DONE = (16, 15)


def _now_et() -> datetime:
    return datetime.now(NY)


def _stock_boundary(now: datetime | None = None) -> datetime:
    """Most recent moment a stock session became final (4:15 PM ET on a weekday)."""
    now = now or _now_et()
    d = now
    while True:
        b = d.replace(hour=STOCK_DONE[0], minute=STOCK_DONE[1], second=0, microsecond=0)
        if b.weekday() < 5 and b <= now:
            return b
        d = (d - pd.Timedelta(days=1)).replace(hour=23, minute=59)


def _crypto_boundary(now: datetime | None = None) -> datetime:
    now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    return now.replace(hour=0, minute=5, second=0, microsecond=0) if now.hour or now.minute >= 5 else (now - pd.Timedelta(days=1)).replace(hour=0, minute=5, second=0, microsecond=0)


def _cache_ok(path: Path, max_age_s: float, boundary: datetime) -> bool:
    """Cached data is reused only if it is young AND was written after the last bar completed."""
    if not path.exists():
        return False
    mt = path.stat().st_mtime
    return time.time() - mt < max_age_s and mt >= boundary.timestamp()


def _official_fill(frame: pd.DataFrame, cols_close: list[str], ohlc: bool = False) -> pd.DataFrame:
    """Fill today's missing closes (after 4:15 PM ET) with Yahoo's official session close."""
    now = _now_et()
    if frame.empty or pd.Timestamp(frame.index[-1]).date() != now.date() or (now.hour, now.minute) < STOCK_DONE or now.weekday() >= 5:
        return frame
    last = frame.index[-1]
    if ohlc:
        miss = cols_close if pd.isna(frame.at[last, "Close"]) else []
    else:
        miss = [c for c in cols_close if pd.isna(frame.at[last, c])]
    if not miss:
        return frame
    try:
        import sys as _sys
        _sys.path.insert(0, str(ROOT / "tools"))
        import yahoo_close  # noqa: E402
        oc = yahoo_close.official_closes(miss, now.date())
    except Exception:  # noqa: BLE001
        return frame
    frame = frame.copy()
    for sym, v in oc.items():
        if ohlc:
            frame.at[last, "Close"] = v["close"]
            for col, k in (("High", "high"), ("Low", "low"), ("Volume", "volume")):
                if col in frame.columns and pd.isna(frame.at[last, col]) and v.get(k) is not None:
                    frame.at[last, col] = float(v[k])
        elif sym in frame.columns:
            frame.at[last, sym] = v["close"]
    return frame


def complete_stock_rows(frame: pd.DataFrame, ohlc: bool = False) -> pd.DataFrame:
    """Drop today's row before the session is final, and any trailing row whose close is missing."""
    if frame.empty:
        return frame
    now = _now_et()
    final_today = now.weekday() < 5 and (now.hour, now.minute) >= STOCK_DONE
    while len(frame):
        last = frame.index[-1]
        d = pd.Timestamp(last).date()
        if d > now.date() or (d == now.date() and not final_today):
            frame = frame.iloc[:-1]
            continue
        if ohlc:
            if pd.isna(frame.at[last, "Close"]):
                frame = frame.iloc[:-1]
                continue
        elif len(frame) > 1:
            row, prev = frame.iloc[-1], frame.iloc[-2]
            if (row.isna() & prev.notna()).any():
                frame = frame.iloc[:-1]
                continue
        break
    return frame


def complete_crypto_rows(frame: pd.DataFrame) -> pd.DataFrame:
    """Keep only daily candles whose UTC day has ended (drops the forming candle)."""
    today_utc = datetime.now(timezone.utc).date()
    return frame[[pd.Timestamp(i).date() < today_utc for i in frame.index]]


# ---------------------------------------------------------------- missing completed sessions ----
# Data note (Dec 23, 2026): Yahoo's daily history can publish a completed session as an all-null row
# (Dec 22, 2026 for SPY, QQQ, BIL and the other ETFs here), and yfinance drops that row, so the
# S-NEW stock trackers stopped at Dec 21. When a completed NYSE session is missing after the last
# Yahoo row, it is restored from Nasdaq's official daily history (api.nasdaq.com historical), and
# only if Nasdaq's close for the previous session matches Yahoo's adjusted close within 1 cent
# (so no dividend/split adjustment separates the two sources). Restored rows are kept in
# cache/official_gap_fills.json so a filled session never becomes a hole again; Yahoo's own row
# wins once it appears. Data handling only: no trading rule changes.
GAP_FILLS = CACHE / "official_gap_fills.json"
_GAP_MEMO: dict[str, dict[str, dict]] = {}


def _num(v) -> float | None:
    try:
        x = float(str(v).replace("$", "").replace(",", ""))
        return x if x == x and x > 0 else None
    except (TypeError, ValueError):
        return None


def _nasdaq_daily(ticker: str) -> dict[str, dict]:
    if ticker in _GAP_MEMO:
        return _GAP_MEMO[ticker]
    rows: dict[str, dict] = {}
    try:
        now = _now_et().date()
        r = requests.get(
            f"https://api.nasdaq.com/api/quote/{ticker}/historical",
            params={"assetclass": "etf", "fromdate": (now - pd.Timedelta(days=20)).isoformat(),
                    "todate": now.isoformat(), "limit": 20},
            headers={"User-Agent": "Mozilla/5.0", "Accept": "application/json"}, timeout=20)
        data = (r.json() or {}).get("data") or {}
        for row in ((data.get("tradesTable") or {}).get("rows") or []):
            d = datetime.strptime(row["date"], "%m/%d/%Y").date().isoformat()
            rows[d] = {k: _num(row.get(k)) for k in ("open", "high", "low", "close", "volume")}
    except Exception:  # noqa: BLE001
        rows = {}
    _GAP_MEMO[ticker] = rows
    return rows


def _gap_store() -> dict:
    try:
        return json.loads(GAP_FILLS.read_text())
    except Exception:  # noqa: BLE001
        return {}


def _missing_sessions(frame: pd.DataFrame) -> list[pd.Timestamp]:
    """Weekdays after the last row, up to the latest completed stock session (holidays drop out later)."""
    if frame.empty:
        return []
    now = _now_et()
    last_done = now.date()
    if not (now.weekday() < 5 and (now.hour, now.minute) >= STOCK_DONE):
        last_done = last_done - pd.Timedelta(days=1)
        last_done = pd.Timestamp(last_done).date()
    start = pd.Timestamp(frame.index[-1]).normalize() + pd.Timedelta(days=1)
    out = []
    d = start
    while d.date() <= last_done and len(out) < 5:
        if d.weekday() < 5:
            out.append(d)
        d = d + pd.Timedelta(days=1)
    return out


def _restore_missing_sessions(frame: pd.DataFrame, tickers: list[str], ohlc: bool = False) -> pd.DataFrame:
    missing = _missing_sessions(frame)
    if not missing:
        return frame
    store = _gap_store()
    changed = False
    frame = frame.copy()
    for day in missing:
        ds = day.date().isoformat()
        vals: dict[str, dict] = {}
        for t in tickers:
            saved = (store.get(t) or {}).get(ds)
            nq = _nasdaq_daily(t)
            row = nq.get(ds)
            if row and row.get("close"):
                # adjustment check against the previous session both sources have
                prev = pd.Timestamp(frame.index[-1]).date().isoformat()
                y_prev = None
                if prev in nq and nq[prev].get("close"):
                    idx = [i for i in frame.index if pd.Timestamp(i).date().isoformat() == prev]
                    if idx:
                        y_prev = frame.at[idx[-1], "Close"] if ohlc else frame.at[idx[-1], t]
                if y_prev is None or pd.isna(y_prev) or abs(float(y_prev) - nq[prev]["close"]) > 0.011:
                    row = saved
            else:
                row = saved
            if not row or not row.get("close"):
                vals = {}
                break
            vals[t] = row
            if not saved:
                store.setdefault(t, {})[ds] = dict(row, source="nasdaq official daily history",
                                                   filled_et=_now_et().isoformat(timespec="seconds"))
                changed = True
        if not vals:
            break  # a real market holiday, or no official data yet: leave the gap as is
        if ohlc:
            t = tickers[0]
            v = vals[t]
            new = {c: np.nan for c in frame.columns}
            for col, k in (("Close", "close"), ("Open", "open"), ("High", "high"), ("Low", "low"), ("Volume", "volume")):
                if col in new and v.get(k) is not None:
                    new[col] = v[k]
            if pd.isna(new.get("Open", np.nan)):
                continue
            frame.loc[day] = new
        else:
            frame.loc[day] = {c: (vals[c]["close"] if c in vals else np.nan) for c in frame.columns}
    frame = frame.sort_index()
    if changed:
        try:
            GAP_FILLS.write_text(json.dumps(store, indent=1, sort_keys=True) + "\n")
        except Exception:  # noqa: BLE001
            pass
    return frame


def _apply_recorded_gaps(frame: pd.DataFrame, tickers: list[str], ohlc: bool = False) -> pd.DataFrame:
    """Re-apply recorded gap fills to sessions Yahoo still lacks (interior holes included)."""
    store = _gap_store()
    if frame.empty or not store:
        return frame
    have = {pd.Timestamp(i).date().isoformat() for i in frame.index}
    first = pd.Timestamp(frame.index[0])
    frame = frame.copy()
    days = sorted({d for t in tickers for d in (store.get(t) or {})})
    for ds in days:
        if ds in have or pd.Timestamp(ds) < first:
            continue
        if ohlc:
            v = (store.get(tickers[0]) or {}).get(ds)
            if not v:
                continue
            new = {c: np.nan for c in frame.columns}
            for col, k in (("Close", "close"), ("Open", "open"), ("High", "high"), ("Low", "low"), ("Volume", "volume")):
                if col in new and v.get(k) is not None:
                    new[col] = v[k]
            frame.loc[pd.Timestamp(ds)] = new
        else:
            if not all((store.get(c) or {}).get(ds) for c in frame.columns):
                continue
            frame.loc[pd.Timestamp(ds)] = {c: store[c][ds]["close"] for c in frame.columns}
    return frame.sort_index()


def load_yahoo(tickers: list[str] | str, start: str = "2005-01-01") -> pd.DataFrame:
    if isinstance(tickers, str):
        tickers = [tickers]
    key = f"yf_{'_'.join(tickers)}_{start}"
    path = _cache_path(key)
    if _cache_ok(path, 6 * 3600, _stock_boundary()):
        cached = complete_stock_rows(pd.read_pickle(path))
        return _restore_missing_sessions(_apply_recorded_gaps(cached, list(cached.columns)), list(cached.columns))
    raw = yf.download(tickers, start=start, progress=False, auto_adjust=True, threads=True)
    if isinstance(raw.columns, pd.MultiIndex):
        # Close panel: columns = tickers
        if "Close" in raw.columns.get_level_values(0):
            close = raw["Close"].copy()
        else:
            close = raw.copy()
            close.columns = close.columns.get_level_values(0)
    else:
        close = raw[["Close"]].copy()
        close.columns = tickers
    close = close.sort_index()
    close.index = pd.to_datetime(close.index).tz_localize(None)
    close = _official_fill(close, [c for c in close.columns])
    close = complete_stock_rows(close)
    close.to_pickle(path)
    cols = [c for c in close.columns]
    return _restore_missing_sessions(_apply_recorded_gaps(close, cols), cols)


def load_yahoo_ohlc(ticker: str, start: str = "2005-01-01") -> pd.DataFrame:
    key = f"yf_ohlc_{ticker}_{start}"
    path = _cache_path(key)
    if _cache_ok(path, 6 * 3600, _stock_boundary()):
        cached = complete_stock_rows(pd.read_pickle(path), ohlc=True)
        return _restore_missing_sessions(_apply_recorded_gaps(cached, [ticker], ohlc=True), [ticker], ohlc=True)
    raw = flatten_yf(yf.download(ticker, start=start, progress=False, auto_adjust=True))
    raw = raw.sort_index()
    raw.index = pd.to_datetime(raw.index).tz_localize(None)
    raw = _official_fill(raw, [ticker], ohlc=True)
    raw = complete_stock_rows(raw, ohlc=True)
    raw.to_pickle(path)
    return _restore_missing_sessions(_apply_recorded_gaps(raw, [ticker], ohlc=True), [ticker], ohlc=True)


def load_yahoo_ohlc_panel(tickers: list[str], start: str = "2005-01-01") -> dict[str, pd.DataFrame]:
    """Adjusted OHLC panels per ticker (dividend/split consistent via auto_adjust)."""
    out: dict[str, pd.DataFrame] = {}
    for t in tickers:
        out[t] = load_yahoo_ohlc(t, start)
    return out


def trade_key(row: dict) -> str:
    """Stable idempotency key for a simulated fill."""
    return "|".join(
        str(row.get(k, ""))
        for k in ("timestamp", "side", "symbol", "price", "qty", "reason")
    )


def write_forward_ledger(folder: Path, equity_rows: list[dict], trades: list[dict], state: dict) -> None:
    """Overwrite forward equity/trades/state. Deterministic rewrite = no duplicate fills on re-run."""
    fwd = ensure_dir(folder / "forward")
    # Deduplicate trades by key while preserving order (safety if a runner appends).
    seen: set[str] = set()
    unique: list[dict] = []
    for t in trades:
        k = trade_key(t)
        if k in seen:
            continue
        seen.add(k)
        unique.append(t)
    write_csv(
        fwd / "equity.csv",
        equity_rows,
        fieldnames=list(equity_rows[0].keys()) if equity_rows else ["date", "equity"],
    )
    write_csv(
        fwd / "trades.csv",
        unique,
        fieldnames=["timestamp", "side", "symbol", "price", "qty", "fees", "pnl", "reason"],
    )
    write_json(fwd / "state.json", state)


def classify_status(
    *,
    as_of: str | None,
    exposure: float,
    last_signal: str | None,
    data_failure: str | None,
    category: str,
    today: date | None = None,
) -> str:
    """UI status labels required by the Paper Bots front page."""
    today = today or TODAY
    if data_failure:
        return "Data stale"
    if not as_of:
        return "Awaiting first mark"
    try:
        mark = date.fromisoformat(str(as_of)[:10])
    except ValueError:
        return "Data stale"
    # Stocks: allow weekend/holiday lag; crypto: tighter.
    max_lag = 4 if category == "Stock Strategy" else 2
    if (today - mark).days > max_lag:
        return "Data stale"
    if exposure is not None and exposure < 0.005:
        if last_signal in (None, "", "none", "no_signal", "awaiting"):
            return "No signal"
        return "In cash"
    if last_signal in ("awaiting", "awaiting_first_mark"):
        return "Awaiting first mark"
    return "Invested"


def turnover_from_trades(trades: list[dict], capital: float = CAPITAL) -> float:
    """Approximate one-way turnover as sum(|notional|) / capital / 2 over the period."""
    if not trades or capital <= 0:
        return 0.0
    notionals = []
    for t in trades:
        try:
            notionals.append(abs(float(t.get("price") or 0) * float(t.get("qty") or t.get("shares") or 0)))
        except (TypeError, ValueError):
            continue
    return float(sum(notionals) / capital / 2.0) if notionals else 0.0


def fetch_coinbase_daily(product: str = "BTC-USD", start: date | None = None) -> pd.DataFrame:
    """Daily candles from Coinbase public API. Columns: Open, High, Low, Close, Volume."""
    start = start or date(2016, 1, 1)
    key = f"cb_{product}_{start.isoformat()}"
    path = _cache_path(key)
    if _cache_ok(path, 6 * 3600, _crypto_boundary()):
        return complete_crypto_rows(pd.read_pickle(path))

    rows: list[list[float]] = []
    end_ts = int(datetime.now(timezone.utc).timestamp())
    start_ts = int(datetime(start.year, start.month, start.day, tzinfo=timezone.utc).timestamp())
    cursor = end_ts
    url = f"https://api.exchange.coinbase.com/products/{product}/candles"
    while cursor > start_ts:
        params = {"granularity": 86400, "end": datetime.fromtimestamp(cursor, tz=timezone.utc).isoformat().replace("+00:00", "Z"),
                  "start": datetime.fromtimestamp(max(start_ts, cursor - 86400 * 280), tz=timezone.utc).isoformat().replace("+00:00", "Z")}
        r = requests.get(url, params=params, timeout=45)
        r.raise_for_status()
        batch = r.json()
        if not batch:
            break
        rows.extend(batch)
        oldest = min(c[0] for c in batch)
        if oldest >= cursor:
            break
        cursor = oldest - 1
        time.sleep(0.15)
    if not rows:
        raise RuntimeError(f"No Coinbase candles for {product}")
    df = pd.DataFrame(rows, columns=["time", "low", "high", "open", "close", "volume"])
    df["date"] = pd.to_datetime(df["time"], unit="s")
    df = df.drop_duplicates("time").sort_values("time")
    df = df.set_index("date")[["open", "high", "low", "close", "volume"]]
    df.columns = ["Open", "High", "Low", "Close", "Volume"]
    df = df[df.index.date >= start]
    df.to_pickle(path)
    return complete_crypto_rows(df)


def fetch_deribit_funding(currency: str = "BTC", start: date | None = None) -> pd.DataFrame:
    """8h funding interest history from Deribit public API."""
    start = start or date(2019, 1, 1)
    key = f"deribit_funding_{currency}_{start.isoformat()}"
    path = _cache_path(key)
    if path.exists() and time.time() - path.stat().st_mtime < 12 * 3600:
        return pd.read_pickle(path)
    instrument = f"{currency}-PERPETUAL"
    start_ms = int(datetime(start.year, start.month, start.day, tzinfo=timezone.utc).timestamp() * 1000)
    end_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
    url = "https://www.deribit.com/api/v2/public/get_funding_rate_history"
    rows = []
    cursor = start_ms
    while cursor < end_ms:
        chunk_end = min(cursor + 90 * 86400 * 1000, end_ms)
        r = requests.get(url, params={"instrument_name": instrument, "start_timestamp": cursor, "end_timestamp": chunk_end}, timeout=45)
        r.raise_for_status()
        batch = r.json().get("result") or []
        rows.extend(batch)
        cursor = chunk_end + 1
        time.sleep(0.12)
    if not rows:
        raise RuntimeError(f"No Deribit funding for {instrument}")
    df = pd.DataFrame(rows)
    df["time"] = pd.to_datetime(df["timestamp"], unit="ms")
    df = df.sort_values("time").drop_duplicates("timestamp")
    df["funding"] = df["interest_8h"].astype(float)
    out = df.set_index("time")[["funding", "index_price"]]
    out.to_pickle(path)
    return out


def bil_daily_yield(close: pd.Series) -> pd.Series:
    """Approximate daily T-bill yield from BIL ETF close-to-close returns (cash proxy)."""
    rets = close.pct_change().fillna(0.0)
    # Floor negative daily noise as 0 for cash-idle proxy; BIL can tick down slightly.
    return rets.clip(lower=0.0)


def max_drawdown(equity: pd.Series) -> float:
    peak = equity.cummax()
    dd = equity / peak - 1.0
    return float(dd.min()) if len(dd) else 0.0


def sharpe_ratio(daily_rets: pd.Series, periods: int = 252) -> float:
    r = daily_rets.dropna()
    if len(r) < 5 or r.std() == 0:
        return 0.0
    return float(np.sqrt(periods) * r.mean() / r.std())


def deflated_sharpe(sharpe: float, n_obs: int, skew: float = 0.0, kurt: float = 3.0, n_trials: int = 1) -> float:
    """Bailey & López de Prado deflated Sharpe ratio as a probability in [0, 1].

    Single frozen rule → n_trials=1 (no multiple-testing haircut beyond non-normality).
    """
    if n_obs < 10 or not math.isfinite(sharpe):
        return float("nan")
    sr = sharpe
    euler = 0.5772156649
    if n_trials <= 1:
        e_max = 0.0
    else:
        e_max = ((1 - euler) * norm_ppf(1 - 1.0 / n_trials) + euler * norm_ppf(1 - 1.0 / (n_trials * math.e)))
    se = math.sqrt((1 - skew * sr + (kurt - 1) / 4.0 * sr * sr) / max(n_obs - 1, 1))
    if se <= 0:
        return float("nan")
    z = (sr - e_max) / se
    # Φ(z)
    return float(0.5 * (1.0 + math.erf(z / math.sqrt(2.0))))


def norm_ppf(p: float) -> float:
    # Acklam approximation
    if p <= 0 or p >= 1:
        return float("nan")
    a = [-3.969683028665376e+01, 2.209460984245205e+02, -2.759285104469687e+02, 1.383577518672690e+02, -3.066479806614716e+01, 2.506628277459239e+00]
    b = [-5.447609879822406e+01, 1.615858368580409e+02, -1.556989798598866e+02, 6.680131188771972e+01, -1.328068071618242e+01]
    c = [-7.784894002430293e-03, -3.223964580411365e-01, -2.400758277161838e+00, -2.549732539343734e+00, 4.374664141464968e+00, 2.938163982698783e+00]
    d = [7.784695709041462e-03, 3.224671290700398e-01, 2.445134137142996e+00, 3.754408661907416e+00]
    plow, phigh = 0.02425, 1 - 0.02425
    if p < plow:
        q = math.sqrt(-2 * math.log(p))
        return (((((c[0]*q+c[1])*q+c[2])*q+c[3])*q+c[4])*q+c[5]) / ((((d[0]*q+d[1])*q+d[2])*q+d[3])*q+1)
    if p > phigh:
        q = math.sqrt(-2 * math.log(1 - p))
        return -(((((c[0]*q+c[1])*q+c[2])*q+c[3])*q+c[4])*q+c[5]) / ((((d[0]*q+d[1])*q+d[2])*q+d[3])*q+1)
    q = p - 0.5
    r = q * q
    return (((((a[0]*r+a[1])*r+a[2])*r+a[3])*r+a[4])*r+a[5]) * q / (((((b[0]*r+b[1])*r+b[2])*r+b[3])*r+b[4])*r+1)


def cagr(equity: pd.Series, periods_per_year: float = 252.0) -> float:
    if len(equity) < 2:
        return 0.0
    years = len(equity) / periods_per_year
    if years <= 0 or equity.iloc[0] <= 0:
        return 0.0
    return float((equity.iloc[-1] / equity.iloc[0]) ** (1 / years) - 1)


def summarize_backtest(
    equity: pd.Series,
    trades: list[dict],
    *,
    periods_per_year: float = 252.0,
    crash_windows: dict[str, tuple[str, str]] | None = None,
) -> dict[str, Any]:
    rets = equity.pct_change().fillna(0.0)
    closed = [t for t in trades if t.get("pnl") is not None]
    wins = [t for t in closed if t["pnl"] > 0]
    avg_trade = float(np.mean([t["pnl"] for t in closed])) if closed else 0.0
    invested = (equity != equity.shift(1)).astype(float)  # rough; better use exposure if provided
    # time in market: fraction of days where not pure cash mark relative to prior cash-only — use trade open flags if present
    in_mkt = None
    if trades and any("in_market" in t for t in trades):
        pass
    out = {
        "label": "Historical backtest, not forward results",
        "start": str(equity.index[0].date()) if len(equity) else None,
        "end": str(equity.index[-1].date()) if len(equity) else None,
        "n_days": int(len(equity)),
        "final_equity": round(float(equity.iloc[-1]), 2) if len(equity) else None,
        "total_return": float(equity.iloc[-1] / equity.iloc[0] - 1) if len(equity) else None,
        "cagr": cagr(equity, periods_per_year),
        "sharpe": sharpe_ratio(rets, int(periods_per_year)),
        "deflated_sharpe": deflated_sharpe(
            sharpe_ratio(rets, int(periods_per_year)),
            len(rets),
            float(rets.skew()) if len(rets) > 5 else 0.0,
            float(rets.kurtosis() + 3) if len(rets) > 5 else 3.0,
            n_trials=1,
        ),
        "max_drawdown": max_drawdown(equity),
        "trades": len(closed),
        "win_rate": (len(wins) / len(closed)) if closed else None,
        "average_trade": avg_trade,
        "time_in_market": None,
        "over_10pct_dd": max_drawdown(equity) < -0.10,
        "crash_periods": {},
    }
    crash_windows = crash_windows or {
        "2020": ("2020-02-15", "2020-04-15"),
        "2022": ("2022-01-01", "2022-12-31"),
    }
    for name, (a, b) in crash_windows.items():
        sl = equity.loc[a:b]
        if len(sl) >= 2:
            out["crash_periods"][name] = {
                "return": float(sl.iloc[-1] / sl.iloc[0] - 1),
                "max_drawdown": max_drawdown(sl),
            }
    return out


def write_csv(path: Path, rows: list[dict], fieldnames: list[str] | None = None) -> None:
    ensure_dir(path.parent)
    if not rows:
        fieldnames = fieldnames or []
        with path.open("w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=fieldnames)
            w.writeheader()
        return
    fieldnames = fieldnames or list(rows[0].keys())
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k) for k in fieldnames})


def write_json(path: Path, obj: Any) -> None:
    ensure_dir(path.parent)
    path.write_text(json.dumps(obj, indent=2, default=str) + "\n")


def append_trade(path: Path, row: dict) -> None:
    ensure_dir(path.parent)
    exists = path.exists()
    with path.open("a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(row.keys()))
        if not exists:
            w.writeheader()
        w.writerow(row)


@dataclass
class StrategyMeta:
    id: str
    name: str
    display_name: str
    category: str  # Stock Strategy | Crypto Bot
    source: str
    why: str
    why_fail: str
    rules: list[str]
    benchmarks: list[str]
    fee_per_side: float
    comparisons_note: str = "comparison only, not a pick"
    family: str = ""  # Stock Strategy | Bot Strategy | Memecoin Bot Strategy
    note: str = ""  # optional public note shown on the card (e.g. a data correction)

    def to_public(self) -> dict:
        d = asdict(self)
        if not d.get("note"):
            d.pop("note", None)
        d["experiment_label"] = EXPERIMENT_LABEL
        d["forward_start"] = FORWARD_START.isoformat()
        d["capital"] = CAPITAL
        d["desk_dd_limit"] = 0.10
        fam = d.get("family") or ""
        if fam not in ("Stock Strategy", "Bot Strategy", "Memecoin Bot Strategy"):
            if d.get("category") == "Stock Strategy" or str(d.get("id", "")).startswith("S-NEW"):
                fam = "Stock Strategy"
            elif str(d.get("id", "")).startswith("M-NEW"):
                fam = "Memecoin Bot Strategy"
            else:
                fam = "Bot Strategy"
        d["family"] = fam
        return d


# ---- trading calendar helpers (completed-period guards) -------------------------------
def _observed(d):
    import datetime as _dt
    if d.weekday() == 5:
        return d - _dt.timedelta(days=1)
    if d.weekday() == 6:
        return d + _dt.timedelta(days=1)
    return d


def _nth_weekday(year, month, weekday, n):
    import datetime as _dt
    d = _dt.date(year, month, 1)
    d += _dt.timedelta(days=(weekday - d.weekday()) % 7)
    return d + _dt.timedelta(weeks=n - 1)


def _last_weekday(year, month, weekday):
    import datetime as _dt
    nxt = _dt.date(year + (month == 12), month % 12 + 1, 1)
    d = nxt - _dt.timedelta(days=1)
    return d - _dt.timedelta(days=(d.weekday() - weekday) % 7)


def _easter(y):
    import datetime as _dt
    a, b, c = y % 19, y // 100, y % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    month = (h + l - 7 * m + 114) // 31
    day = (h + l - 7 * m + 114) % 31 + 1
    return _dt.date(y, month, day)


def nyse_holidays(year):
    """Regular NYSE full-day holidays (no special closures)."""
    import datetime as _dt
    days = {
        _observed(_dt.date(year, 1, 1)),
        _nth_weekday(year, 1, 0, 3),            # MLK
        _nth_weekday(year, 2, 0, 3),            # Presidents
        _easter(year) - _dt.timedelta(days=2),  # Good Friday
        _last_weekday(year, 5, 0),              # Memorial
        _observed(_dt.date(year, 7, 4)),
        _nth_weekday(year, 9, 0, 1),            # Labor
        _nth_weekday(year, 11, 3, 4),           # Thanksgiving
        _observed(_dt.date(year, 12, 25)),
    }
    if year >= 2022:
        days.add(_observed(_dt.date(year, 6, 19)))
    return days


def nyse_trading_days_left_in_month(d) -> int:
    """NYSE sessions strictly after date d in d's calendar month."""
    import datetime as _dt
    d = pd.Timestamp(d).date()
    hol = nyse_holidays(d.year)
    n, x = 0, d + _dt.timedelta(days=1)
    while x.month == d.month:
        if x.weekday() < 5 and x not in hol:
            n += 1
        x += _dt.timedelta(days=1)
    return n


def complete_month_ends(idx) -> list:
    """Last trading day of each month in idx, excluding the still-running month: its last
    row only counts once it is the month's final NYSE session."""
    idx = pd.DatetimeIndex(idx)
    if len(idx) == 0:
        return []
    out = list(pd.Series(idx, index=idx).groupby([idx.year, idx.month]).tail(1).index)
    if out and nyse_trading_days_left_in_month(out[-1]) > 0:
        out = out[:-1]
    return out
