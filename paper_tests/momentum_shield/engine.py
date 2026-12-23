#!/usr/bin/env python3
"""SIFT Momentum Shield V1 — frozen paper engine.

Paper only. No keys, no orders, no leverage. Rules are frozen in PREREGISTRATION.md.
Signals use completed month-end closes. Fills use the next available open.
"""
from __future__ import annotations

import hashlib
import json
import math
import sys
from dataclasses import dataclass, replace
from datetime import date, datetime
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
NOV = HERE.parent / "new_2026_11"
sys.path.insert(0, str(NOV))

from common import (  # noqa: E402
    TODAY,
    load_yahoo_ohlc,
)

PREREG = HERE / "PREREGISTRATION.md"
PREREG_SHA = HERE / "PREREGISTRATION.sha256"
FOLDER = HERE / "MSH-V1"

STRATEGY_ID = "MSH-V1"
DISPLAY_NAME = "SIFT Momentum Shield V1"
FORWARD_START = date(2026, 12, 23)
EXPERIMENT_LABEL = "Experimental"
CAPITAL = 10_000.0

RISK_ASSETS = ("QQQ", "SPY", "GLD", "VEA", "BTC-USD")
SITE_SYMBOL = {"BTC-USD": "BTC"}
ETF_FEE = 0.00075
BTC_FEE = 0.00375
LOOKBACK_SHORT = 6
LOOKBACK_LONG = 12
SMA_MONTHS = 10
MAX_NAMES = 3
ASSET_CAP = 0.30
BTC_CAP = 0.10
SHIELD_DD = 0.05
HALT_DD = 0.10
SHIELD_SCALE = 0.50

SOURCES = [
    {
        "author": "Meb Faber",
        "title": "A Quantitative Approach to Tactical Asset Allocation",
        "url": "https://papers.ssrn.com/sol3/papers.cfm?abstract_id=962461",
    },
    {
        "author": "Gary Antonacci",
        "title": "Risk Premia Harvesting Through Dual Momentum",
        "url": "https://papers.ssrn.com/sol3/papers.cfm?abstract_id=2042750",
    },
    {
        "author": "AQR",
        "title": "Time Series Momentum",
        "url": "https://www.aqr.com/Insights/Research/Journal-Article/Time-Series-Momentum",
    },
]


@dataclass(frozen=True)
class Params:
    lookback_short: int = LOOKBACK_SHORT
    lookback_long: int = LOOKBACK_LONG
    sma_months: int = SMA_MONTHS
    max_names: int = MAX_NAMES
    asset_cap: float = ASSET_CAP
    btc_cap: float = BTC_CAP
    shield_dd: float = SHIELD_DD
    halt_dd: float = HALT_DD
    shield_scale: float = SHIELD_SCALE
    etf_fee: float = ETF_FEE
    btc_fee: float = BTC_FEE


FROZEN = Params()


def prereg_sha256() -> str:
    return hashlib.sha256(PREREG.read_bytes()).hexdigest()


def assert_frozen_hash() -> str:
    expected = PREREG_SHA.read_text().strip().split()[0]
    actual = prereg_sha256()
    if actual != expected:
        raise RuntimeError(f"Preregistration hash mismatch: {actual} != {expected}")
    return actual


def site_symbol(symbol: str) -> str:
    return SITE_SYMBOL.get(symbol, symbol)


def fee_for(symbol: str, params: Params) -> float:
    return params.btc_fee if symbol == "BTC-USD" else params.etf_fee


def _clean_ohlc(frame: pd.DataFrame) -> pd.DataFrame:
    out = frame.copy()
    out.index = pd.to_datetime(out.index).tz_localize(None).normalize()
    out = out[~out.index.duplicated(keep="last")].sort_index()
    for col in ("Open", "Close"):
        if col not in out.columns:
            raise ValueError(f"Missing {col}")
        out[col] = pd.to_numeric(out[col], errors="coerce")
    return out


def load_market(start: str = "2007-01-01") -> dict[str, pd.DataFrame]:
    tickers = ["QQQ", "SPY", "GLD", "VEA", "SGOV", "BIL", "BTC-USD"]
    market = {}
    for ticker in tickers:
        market[ticker] = _clean_ohlc(load_yahoo_ohlc(ticker, start))
    return market


def nyse_sessions(market: dict[str, pd.DataFrame]) -> pd.DatetimeIndex:
    idx = market["SPY"].index
    for ticker in ("QQQ", "GLD", "VEA"):
        idx = idx.intersection(market[ticker].index)
    return idx.sort_values()


def completed_month_ends(sessions: pd.DatetimeIndex, as_of: pd.Timestamp | None = None) -> pd.DatetimeIndex:
    if sessions.empty:
        return sessions
    last = sessions.max() if as_of is None else min(sessions.max(), pd.Timestamp(as_of))
    use = sessions[sessions <= last]
    months = use.to_period("M")
    # Drop the running month unless the last session is the calendar month-end session.
    # A month is complete only when a later session exists in a later month, or as_of is
    # after that month and the last session of the month is in `use`.
    ends = []
    for period, group in use.to_series().groupby(months):
        month_last = group.index.max()
        later = use[use > month_last]
        if len(later) == 0:
            # Still inside this month, or the sample ends on the month's last session
            # with no later bar. Treat as incomplete unless TODAY is after month end
            # and this is the last NYSE session of that month with no later sample bar
            # because the sample itself ends. For historical completeness, a month is
            # complete when the next calendar month has started relative to TODAY.
            month_end_calendar = (period.to_timestamp(how="end")).normalize()
            if pd.Timestamp(TODAY) <= month_end_calendar:
                continue
        ends.append(month_last)
    return pd.DatetimeIndex(ends)


def month_end_closes(market: dict[str, pd.DataFrame], month_ends: pd.DatetimeIndex) -> pd.DataFrame:
    cols = {}
    for ticker in RISK_ASSETS:
        series = market[ticker]["Close"].copy()
        series.index = pd.to_datetime(series.index).normalize()
        values = []
        for day in month_ends:
            prior = series[series.index <= day].dropna()
            values.append(float(prior.iloc[-1]) if len(prior) else np.nan)
        cols[ticker] = values
    return pd.DataFrame(cols, index=month_ends)


def defensive_symbol(day: pd.Timestamp, market: dict[str, pd.DataFrame], live_only: bool) -> str | None:
    sgov = market["SGOV"]
    if day in sgov.index and pd.notna(sgov.at[day, "Close"]) and float(sgov.at[day, "Close"]) > 0:
        return "SGOV"
    if live_only:
        return None
    bil = market["BIL"]
    if day in bil.index and pd.notna(bil.at[day, "Close"]) and float(bil.at[day, "Close"]) > 0:
        return "BIL"
    prior = bil.index[bil.index <= day]
    if len(prior):
        return "BIL"
    return None


def rank_month(closes_me: pd.DataFrame, month_i: int, params: Params) -> dict:
    need = max(params.lookback_long, params.sma_months - 1)
    if month_i < need:
        return {"ready": False, "selected": [], "scores": {}, "qualified": []}
    row = closes_me.iloc[month_i]
    scores = {}
    qualified = []
    details = {}
    for ticker in RISK_ASSETS:
        px = float(row[ticker]) if pd.notna(row[ticker]) else np.nan
        px_s = closes_me[ticker].iloc[month_i - params.lookback_short]
        px_l = closes_me[ticker].iloc[month_i - params.lookback_long]
        window = closes_me[ticker].iloc[month_i - params.sma_months + 1 : month_i + 1]
        if not (np.isfinite(px) and px > 0 and pd.notna(px_s) and pd.notna(px_l) and window.notna().all()):
            details[ticker] = {"ready": False}
            continue
        ret_s = float(px / float(px_s) - 1.0)
        ret_l = float(px / float(px_l) - 1.0)
        sma = float(window.mean())
        score = 0.5 * ret_s + 0.5 * ret_l
        ok = ret_s > 0 and ret_l > 0 and px > sma
        details[ticker] = {
            "ready": True,
            "close": px,
            "ret_short": ret_s,
            "ret_long": ret_l,
            "sma": sma,
            "score": score,
            "qualified": ok,
        }
        if ok:
            qualified.append(ticker)
            scores[ticker] = score
    selected = sorted(qualified, key=lambda t: (-scores[t], t))[: params.max_names]
    return {
        "ready": True,
        "selected": selected,
        "scores": scores,
        "qualified": qualified,
        "details": details,
    }


def target_weights(selected: list[str], params: Params, shielded: bool) -> dict[str, float]:
    weights: dict[str, float] = {}
    n = len(selected)
    if n:
        raw = 1.0 / n
        scale = params.shield_scale if shielded else 1.0
        for ticker in selected:
            cap = params.btc_cap if ticker == "BTC-USD" else params.asset_cap
            weights[ticker] = min(cap, raw) * scale
    used = sum(weights.values())
    weights["DEFENSIVE"] = max(0.0, 1.0 - used)
    return weights


def _price_on(frame: pd.DataFrame, day: pd.Timestamp, field: str) -> float | None:
    if day in frame.index and pd.notna(frame.at[day, field]) and float(frame.at[day, field]) > 0:
        return float(frame.at[day, field])
    prior = frame.index[frame.index <= day]
    if field == "Close" and len(prior):
        value = frame.at[prior[-1], "Close"]
        if pd.notna(value) and float(value) > 0:
            return float(value)
    return None


def next_session(sessions: pd.DatetimeIndex, day: pd.Timestamp) -> pd.Timestamp | None:
    later = sessions[sessions > day]
    return later[0] if len(later) else None


def first_valid_month_index(closes_me: pd.DataFrame, params: Params) -> int | None:
    need = max(params.lookback_long, params.sma_months - 1)
    for i in range(need, len(closes_me)):
        decision = rank_month(closes_me, i, params)
        if decision["ready"] and all(decision["details"].get(t, {}).get("ready") for t in RISK_ASSETS):
            return i
    return None


def _rebalance(
    *,
    day: pd.Timestamp,
    targets: dict[str, float],
    shares: dict[str, float],
    cash: float,
    opens: dict[str, float],
    params: Params,
    reason: str,
    cost_basis: dict[str, float],
) -> tuple[dict[str, float], float, list[dict], dict[str, float]]:
    symbols = [s for s in list(shares) if s != "CASH"]
    equity_open = cash + sum(shares.get(s, 0.0) * opens[s] for s in symbols if s in opens)
    if equity_open <= 0:
        return shares, cash, [], cost_basis
    # Convert target notionals with a few fee iterations so buys stay funded.
    tradable = {s: targets.get(s, 0.0) for s in opens}
    net = equity_open
    for _ in range(8):
        desired = {s: tradable.get(s, 0.0) * net for s in opens}
        current = {s: shares.get(s, 0.0) * opens[s] for s in opens}
        turnover = sum(abs(desired[s] - current[s]) for s in opens)
        fees = sum(abs(desired[s] - current[s]) * fee_for(s, params) for s in opens)
        net = max(0.0, equity_open - fees)
        if turnover == 0:
            break
    desired = {s: tradable.get(s, 0.0) * net for s in opens}
    trades = []
    # Sells first.
    for symbol in opens:
        px = opens[symbol]
        want_shares = desired[symbol] / px if px else 0.0
        have = shares.get(symbol, 0.0)
        delta = want_shares - have
        if delta >= -1e-12:
            continue
        qty = -delta
        notional = qty * px
        fee = notional * fee_for(symbol, params)
        cash += notional - fee
        shares[symbol] = have - qty
        basis = cost_basis.get(symbol, 0.0)
        sold_basis = basis * (qty / have) if have else 0.0
        pnl = (notional - fee) - sold_basis
        cost_basis[symbol] = max(0.0, basis - sold_basis)
        trades.append(
            {
                "timestamp": str(day.date()),
                "side": "SELL",
                "symbol": site_symbol(symbol),
                "price": round(px, 6),
                "qty": round(qty, 8),
                "fees": round(fee, 6),
                "pnl": round(pnl, 6),
                "reason": reason,
            }
        )
    for symbol in opens:
        px = opens[symbol]
        want_shares = desired[symbol] / px if px else 0.0
        have = shares.get(symbol, 0.0)
        delta = want_shares - have
        if delta <= 1e-12:
            continue
        # Spend available cash, including fee.
        max_notional = cash / (1.0 + fee_for(symbol, params))
        notional = min(delta * px, max_notional)
        if notional <= 1e-8:
            continue
        qty = notional / px
        fee = notional * fee_for(symbol, params)
        cash -= notional + fee
        shares[symbol] = have + qty
        cost_basis[symbol] = cost_basis.get(symbol, 0.0) + notional + fee
        trades.append(
            {
                "timestamp": str(day.date()),
                "side": "BUY",
                "symbol": site_symbol(symbol),
                "price": round(px, 6),
                "qty": round(qty, 8),
                "fees": round(fee, 6),
                "pnl": None,
                "reason": reason,
            }
        )
    shares = {k: v for k, v in shares.items() if v > 1e-12}
    return shares, cash, trades, cost_basis


def simulate(
    market: dict[str, pd.DataFrame],
    *,
    start: pd.Timestamp,
    end: pd.Timestamp,
    params: Params = FROZEN,
    live_only: bool = False,
    initial_signal_day: pd.Timestamp | None = None,
) -> dict:
    sessions = nyse_sessions(market)
    sessions = sessions[(sessions >= start) & (sessions <= end)]
    if sessions.empty:
        raise RuntimeError("No sessions in window")
    month_ends = completed_month_ends(nyse_sessions(market), as_of=end)
    closes_me = month_end_closes(market, month_ends)
    month_index = {day: i for i, day in enumerate(month_ends)}

    shares: dict[str, float] = {}
    cash = CAPITAL
    cost_basis: dict[str, float] = {}
    peak = CAPITAL
    shielded = False
    halted = False
    pending: dict | None = None
    last_targets = target_weights([], params, False)
    last_decision = {"selected": [], "signal_day": None}
    equity_rows = []
    trades: list[dict] = []
    modes = []

    # Optional launch fill: use the last completed month-end before `start`.
    if initial_signal_day is not None and initial_signal_day in month_index:
        decision = rank_month(closes_me, month_index[initial_signal_day], params)
        last_targets = target_weights(decision["selected"], params, False)
        last_decision = {
            "selected": [site_symbol(t) for t in decision["selected"]],
            "signal_day": str(initial_signal_day.date()),
            "scores": {site_symbol(k): v for k, v in decision["scores"].items()},
        }
        pending = {
            "targets": last_targets,
            "reason": f"launch fill from {initial_signal_day.date()} month-end signal",
            "signal_day": initial_signal_day,
        }

    for i, day in enumerate(sessions):
        defensive = defensive_symbol(day, market, live_only=live_only)
        if defensive is None:
            raise RuntimeError(f"No defensive price on {day.date()}")
        opens = {}
        closes = {}
        needed = set(RISK_ASSETS) | {defensive} | set(shares)
        for symbol in needed:
            frame = market[symbol]
            cl = _price_on(frame, day, "Close")
            if cl is None:
                raise RuntimeError(f"Missing close for {symbol} on {day.date()}")
            closes[symbol] = cl
            op = _price_on(frame, day, "Open")
            if op is not None:
                opens[symbol] = op
        missing_open = False
        if pending is not None:
            trade_symbols = set(shares) | {defensive}
            for key in pending["targets"]:
                trade_symbols.add(defensive if key == "DEFENSIVE" else key)
            missing_open = any(symbol not in opens for symbol in trade_symbols)
        if pending is not None and not missing_open:
            # Map DEFENSIVE to the live defensive ticker.
            mapped = {}
            for key, weight in pending["targets"].items():
                mapped[defensive if key == "DEFENSIVE" else key] = mapped.get(
                    defensive if key == "DEFENSIVE" else key, 0.0
                ) + weight
            # Include zeros for currently held names so they can be sold.
            for symbol in list(shares):
                mapped.setdefault(symbol, 0.0)
                if symbol not in opens:
                    op = _price_on(market[symbol], day, "Open")
                    if op is None:
                        missing_open = True
                        break
                    opens[symbol] = op
            if not missing_open:
                shares, cash, day_trades, cost_basis = _rebalance(
                    day=day,
                    targets=mapped,
                    shares=shares,
                    cash=cash,
                    opens=opens,
                    params=params,
                    reason=pending["reason"],
                    cost_basis=cost_basis,
                )
                trades.extend(day_trades)
                pending = None

        equity = cash + sum(shares.get(s, 0.0) * closes[s] for s in shares)
        peak = max(peak, equity)
        dd = equity / peak - 1.0 if peak else 0.0
        risk_value = sum(qty * closes[sym] for sym, qty in shares.items() if sym in RISK_ASSETS)
        exposure = risk_value / equity if equity else 0.0
        if halted:
            mode = "Paused"
        elif shielded:
            mode = "Shielded"
        elif exposure < 0.005:
            mode = "Defensive"
        else:
            mode = "Risk-on"
        modes.append(mode)
        equity_rows.append(
            {
                "date": str(day.date()),
                "equity": round(equity, 4),
                "drawdown": dd,
                "peak": peak,
                "mode": mode,
                "exposure": exposure,
                "cash": cash,
            }
        )

        if halted:
            continue

        # Drawdown checks on the close, fills later.
        if dd <= -params.halt_dd:
            halted = True
            shielded = False
            pending = {
                "targets": {"DEFENSIVE": 1.0},
                "reason": f"halt after {dd:.2%} peak-to-trough drawdown on {day.date()}",
                "signal_day": day,
            }
            continue
        if dd <= -params.shield_dd and not shielded:
            shielded = True
            pending = {
                "targets": target_weights(
                    [t for t in RISK_ASSETS if site_symbol(t) in last_decision.get("selected", []) or t in last_decision.get("selected", [])],
                    params,
                    True,
                ),
                "reason": f"shield after {dd:.2%} peak-to-trough drawdown on {day.date()}",
                "signal_day": day,
            }
            # last_decision stores site symbols; rebuild selected raw tickers below.
            raw_selected = []
            for name in last_decision.get("selected", []):
                raw_selected.append("BTC-USD" if name == "BTC" else name)
            pending["targets"] = target_weights(raw_selected, params, True)
        elif shielded and dd > -params.shield_dd:
            shielded = False
            raw_selected = [("BTC-USD" if name == "BTC" else name) for name in last_decision.get("selected", [])]
            pending = {
                "targets": target_weights(raw_selected, params, False),
                "reason": f"lift shield on {day.date()} after drawdown recovered to {dd:.2%}",
                "signal_day": day,
            }

        if day in month_index and pending is None:
            decision = rank_month(closes_me, month_index[day], params)
            if decision["ready"]:
                last_decision = {
                    "selected": [site_symbol(t) for t in decision["selected"]],
                    "signal_day": str(day.date()),
                    "scores": {site_symbol(k): v for k, v in decision["scores"].items()},
                    "details": {
                        site_symbol(k): v for k, v in decision.get("details", {}).items()
                    },
                }
                last_targets = target_weights(decision["selected"], params, shielded)
                nxt = next_session(nyse_sessions(market), day)
                if nxt is not None and nxt <= end:
                    pending = {
                        "targets": last_targets,
                        "reason": f"month-end rebalance from {day.date()} signal",
                        "signal_day": day,
                    }

    equity = pd.Series({pd.Timestamp(r["date"]): r["equity"] for r in equity_rows})
    return {
        "equity_rows": equity_rows,
        "equity": equity,
        "trades": trades,
        "shares": shares,
        "cash": cash,
        "peak": peak,
        "shielded": shielded,
        "halted": halted,
        "last_decision": last_decision,
        "pending": pending,
        "mode": modes[-1] if modes else "Defensive",
        "params": params,
    }


def buy_and_hold(
    market: dict[str, pd.DataFrame],
    symbol: str,
    sessions: pd.DatetimeIndex,
    fee: float,
) -> pd.Series:
    first = sessions[0]
    px = _price_on(market[symbol], first, "Open")
    if px is None:
        raise RuntimeError(f"No opening price for {symbol} on {first.date()}")
    spend = CAPITAL / (1.0 + fee)
    qty = spend / px
    values = []
    for day in sessions:
        close = _price_on(market[symbol], day, "Close")
        values.append(qty * close)
    return pd.Series(values, index=sessions)


def cagr(equity: pd.Series) -> float:
    if len(equity) < 2 or equity.iloc[0] <= 0:
        return float("nan")
    years = (equity.index[-1] - equity.index[0]).days / 365.2425
    if years <= 0:
        return float("nan")
    return float((equity.iloc[-1] / equity.iloc[0]) ** (1.0 / years) - 1.0)


def max_drawdown(equity: pd.Series) -> float:
    peak = equity.cummax()
    dd = equity / peak - 1.0
    return float(dd.min()) if len(dd) else 0.0


def sharpe_ratio(equity: pd.Series) -> float:
    rets = equity.pct_change().dropna()
    if len(rets) < 5 or float(rets.std()) == 0:
        return 0.0
    return float(np.sqrt(252) * rets.mean() / rets.std())


def calendar_year_returns(equity: pd.Series) -> dict[str, float]:
    out = {}
    years = sorted(set(equity.index.year))
    for year in years:
        chunk = equity[equity.index.year == year]
        prior = equity[equity.index.year < year]
        start_val = float(prior.iloc[-1]) if len(prior) else float(chunk.iloc[0])
        # If the series starts mid-year, measure from the first mark of that year
        # only when there is no prior mark.
        if len(prior) == 0:
            start_val = float(chunk.iloc[0])
        end_val = float(chunk.iloc[-1])
        if start_val > 0:
            out[str(year)] = end_val / start_val - 1.0
    return out


def summarize(equity: pd.Series, trades: list[dict], label: str) -> dict:
    years = calendar_year_returns(equity)
    worst_year = min(years, key=years.get) if years else None
    fees = sum(float(t.get("fees") or 0) for t in trades)
    return {
        "label": label,
        "start": str(equity.index[0].date()),
        "end": str(equity.index[-1].date()),
        "ending": round(float(equity.iloc[-1]), 2),
        "total_return": float(equity.iloc[-1] / equity.iloc[0] - 1.0),
        "cagr": cagr(equity),
        "max_drawdown": max_drawdown(equity),
        "sharpe": sharpe_ratio(equity),
        "worst_year": worst_year,
        "worst_year_return": years.get(worst_year) if worst_year else None,
        "year_returns": years,
        "trades": len(trades),
        "fees_paid": round(fees, 2),
        "over_10pct_dd": max_drawdown(equity) < -0.10,
    }


def window_slice(equity: pd.Series, start: str, end: str) -> pd.Series:
    return equity.loc[start:end]


def run_research(market: dict[str, pd.DataFrame] | None = None) -> dict:
    assert_frozen_hash()
    market = market or load_market()
    sessions = nyse_sessions(market)
    month_ends = completed_month_ends(sessions)
    closes_me = month_end_closes(market, month_ends)
    first_i = first_valid_month_index(closes_me, FROZEN)
    if first_i is None:
        raise RuntimeError("Not enough history for a full-universe signal")
    signal_day = month_ends[first_i]
    start = next_session(sessions, signal_day)
    if start is None:
        raise RuntimeError("No fill session after first signal")
    btc_last = market["BTC-USD"]["Close"].dropna().index.max()
    end = sessions[sessions <= btc_last].max()

    primary = simulate(
        market,
        start=start,
        end=end,
        params=FROZEN,
        live_only=False,
        initial_signal_day=signal_day,
    )
    spy = buy_and_hold(market, "SPY", primary["equity"].index, ETF_FEE)
    qqq = buy_and_hold(market, "QQQ", primary["equity"].index, ETF_FEE)

    # Live SGOV window
    sgov_days = market["SGOV"].index.intersection(sessions)
    live = None
    if len(sgov_days):
        live_start_candidate = sgov_days.min()
        live_signal = month_ends[month_ends < live_start_candidate]
        if len(live_signal):
            live_signal_day = live_signal[-1]
            live_start = next_session(sessions, max(live_signal_day, live_start_candidate - pd.Timedelta(days=1)))
            # First session on/after SGOV listing that is after a completed month-end signal.
            live_sessions = sessions[sessions >= sgov_days.min()]
            if len(live_sessions):
                live_start = live_sessions[0]
                prior_signals = month_ends[month_ends < live_start]
                if len(prior_signals):
                    live = simulate(
                        market,
                        start=live_start,
                        end=end,
                        params=FROZEN,
                        live_only=True,
                        initial_signal_day=prior_signals[-1],
                    )

    oos_start = pd.Timestamp("2020-01-01")
    is_equity = primary["equity"][primary["equity"].index < oos_start]
    oos_equity = primary["equity"][primary["equity"].index >= oos_start]
    # Fresh $10,000 holdout: the continuous primary book halted in-sample, so a
    # separate restart on 2020-01-02 shows the frozen rule without inheriting that halt.
    oos_signal_candidates = month_ends[month_ends < oos_start]
    fresh_oos = None
    if len(oos_signal_candidates):
        fresh_start = sessions[sessions >= oos_start][0]
        fresh_oos = simulate(
            market,
            start=fresh_start,
            end=end,
            params=FROZEN,
            live_only=False,
            initial_signal_day=oos_signal_candidates[-1],
        )

    sensitivity = []
    variants = [
        ("lookbacks_5_12", replace(FROZEN, lookback_short=5, lookback_long=12)),
        ("lookbacks_6_12_frozen", FROZEN),
        ("lookbacks_6_11", replace(FROZEN, lookback_short=6, lookback_long=11)),
        ("lookbacks_7_12", replace(FROZEN, lookback_short=7, lookback_long=12)),
        ("sma_9", replace(FROZEN, sma_months=9)),
        ("sma_10_frozen", FROZEN),
        ("sma_11", replace(FROZEN, sma_months=11)),
        ("max_names_2", replace(FROZEN, max_names=2)),
        ("max_names_3_frozen", FROZEN),
        ("max_names_4", replace(FROZEN, max_names=4)),
        ("asset_cap_25", replace(FROZEN, asset_cap=0.25)),
        ("asset_cap_30_frozen", FROZEN),
        ("asset_cap_35", replace(FROZEN, asset_cap=0.35)),
        ("btc_cap_5", replace(FROZEN, btc_cap=0.05)),
        ("btc_cap_10_frozen", FROZEN),
        ("btc_cap_15", replace(FROZEN, btc_cap=0.15)),
        ("shield_4", replace(FROZEN, shield_dd=0.04)),
        ("shield_5_frozen", FROZEN),
        ("shield_6", replace(FROZEN, shield_dd=0.06)),
        ("halt_8", replace(FROZEN, halt_dd=0.08)),
        ("halt_10_frozen", FROZEN),
        ("halt_12", replace(FROZEN, halt_dd=0.12)),
    ]
    seen = set()
    for name, params in variants:
        key = (params.lookback_short, params.lookback_long, params.sma_months, params.max_names, params.asset_cap, params.btc_cap, params.shield_dd, params.halt_dd)
        # Always record the named cell, even if params repeat.
        result = simulate(
            market,
            start=start,
            end=end,
            params=params,
            live_only=False,
            initial_signal_day=signal_day,
        )
        summary = summarize(result["equity"], result["trades"], name)
        summary["frozen_default"] = params == FROZEN
        sensitivity.append(summary)
        seen.add(key)

    primary_summary = summarize(primary["equity"], primary["trades"], "primary_proxy_bil_then_sgov")
    payload = {
        "preregistration_sha256": assert_frozen_hash(),
        "frozen_parameters": FROZEN.__dict__,
        "primary": {
            **primary_summary,
            "window_note": "Longest reliable full-universe window. Defensive leg uses BIL before SGOV exists, then SGOV. This BIL splice is a proxy.",
            "proxy": True,
            "halted": primary["halted"],
            "benchmark_spy": summarize(spy, [], "SPY buy-and-hold"),
            "benchmark_qqq": summarize(qqq, [], "QQQ buy-and-hold"),
        },
        "in_sample": summarize(is_equity, [], "in_sample_through_2019") if len(is_equity) > 2 else None,
        "out_of_sample_continuous": summarize(oos_equity, [], "out_of_sample_continuous_from_2020") if len(oos_equity) > 2 else None,
        "out_of_sample_fresh_start": None,
        "walk_forward_years": primary_summary["year_returns"],
        "live_sgov": None,
        "sensitivity": sensitivity,
        "sensitivity_note": "Neighbor cells are reported for stability only. Frozen defaults were not replaced by the best historical cell.",
    }
    if live is not None:
        live_sessions = live["equity"].index
        payload["live_sgov"] = {
            **summarize(live["equity"], live["trades"], "live_sgov_window"),
            "window_note": "Live instruments only: SGOV, no BIL splice. BTC-USD, QQQ, SPY, GLD, VEA.",
            "proxy": False,
            "halted": live["halted"],
            "benchmark_spy": summarize(buy_and_hold(market, "SPY", live_sessions, ETF_FEE), [], "SPY buy-and-hold"),
            "benchmark_qqq": summarize(buy_and_hold(market, "QQQ", live_sessions, ETF_FEE), [], "QQQ buy-and-hold"),
        }
    payload["_primary_result"] = primary
    payload["_spy"] = spy
    payload["_qqq"] = qqq
    payload["_live_result"] = live
    payload["_fresh_oos"] = fresh_oos
    if fresh_oos is not None:
        fresh_sessions = fresh_oos["equity"].index
        payload["out_of_sample_fresh_start"] = {
            **summarize(fresh_oos["equity"], fresh_oos["trades"], "fresh_10000_start_2020"),
            "window_note": "Separate $10,000 start on the first 2020 session using the frozen rules. Not a continuation of the halted primary book.",
            "halted": fresh_oos["halted"],
            "benchmark_spy": summarize(buy_and_hold(market, "SPY", fresh_sessions, ETF_FEE), [], "SPY buy-and-hold"),
            "benchmark_qqq": summarize(buy_and_hold(market, "QQQ", fresh_sessions, ETF_FEE), [], "QQQ buy-and-hold"),
        }
    return payload


def write_json(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, default=_json_default) + "\n")


def _json_default(value):
    if isinstance(value, (pd.Timestamp, datetime, date)):
        return str(value)
    if isinstance(value, (np.floating,)):
        return float(value)
    if isinstance(value, (np.integer,)):
        return int(value)
    raise TypeError(type(value))


def write_csv(path: Path, rows: list[dict], fieldnames: list[str] | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    frame = pd.DataFrame(rows)
    if fieldnames:
        for name in fieldnames:
            if name not in frame.columns:
                frame[name] = None
        frame = frame[fieldnames]
    frame.to_csv(path, index=False)
