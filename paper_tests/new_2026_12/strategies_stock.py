#!/usr/bin/env python3
"""S-NEW-5 QQQ 200-day band; S-NEW-6 Williams %R(2) Dip; S-NEW-7 Canary & Quarters. Paper only."""
from __future__ import annotations

from datetime import date

import pandas as pd

from common import (
    CAPITAL,
    EXPERIMENT_LABEL,
    FORWARD_START,
    HERE,
    STOCK_FEE,
    StrategyMeta,
    bil_daily_yield,
    cagr,
    load_yahoo,
    load_yahoo_ohlc,
    max_drawdown,
    sharpe_ratio,
    summarize_backtest,
    write_csv,
    write_forward_ledger,
    write_json,
)
from s_new_7 import (  # noqa: E402
    blend_sleeve_weights,
    haa_target_weights,
    momentum_avg,
    permanent_quarter_weights,
    pick_defensive,
    run_s_new_7,
)

BACKTEST_START = date(1999, 12, 21)
HOLDOUT_START = date(2016, 1, 1)
DATA_START = "1998-01-01"
FEE = STOCK_FEE  # 0.075%
BAND = 0.01  # 1%


def _target_from_close(close: float, sma: float, prior: str) -> str:
    """Return 'QQQ' or 'CASH'. Band: >1% above → QQQ; >1% below → cash; else keep prior."""
    if pd.isna(sma) or sma <= 0:
        return prior
    if close > sma * (1.0 + BAND):
        return "QQQ"
    if close < sma * (1.0 - BAND):
        return "CASH"
    return prior


def _simulate(
    ohlc: pd.DataFrame,
    bil: pd.Series,
    cash_y: pd.Series,
    *,
    start: date,
    end: date | None,
    capital: float = CAPITAL,
    forward: bool = False,
) -> tuple[list[dict], list[dict], dict]:
    """Signal on close → fill next open. Cash earns BIL."""
    dates = [d for d in ohlc.index if d.date() >= start and (end is None or d.date() <= end)]
    if not dates:
        state = {
            "id": "S-NEW-5",
            "cash": capital,
            "shares": 0.0,
            "symbol": None,
            "as_of": start.isoformat(),
            "experiment_label": EXPERIMENT_LABEL,
            "last_signal": "cash",
            "exposure": 0.0,
            "idle_cash_income": 0.0,
            "last_decision": {"holding": "CASH", "cash": capital},
            "status": "In cash",
        }
        return (
            [
                {
                    "date": start.isoformat(),
                    "equity": capital,
                    "benchmark_qqq": capital,
                    "benchmark_spy": capital,
                    "idle_cash_income": 0.0,
                    "holding": "CASH",
                }
            ],
            [],
            state,
        )

    first = dates[0]
    # Need prior state from the bar before start for band hysteresis
    full_idx = list(ohlc.index)
    start_loc = full_idx.index(first)
    prior_state = "CASH"
    pending: str | None = None  # target after fill tomorrow
    if start_loc >= 1:
        prev = full_idx[start_loc - 1]
        row = ohlc.loc[prev]
        prior_state = _target_from_close(float(row["Close"]), float(row["SMA200"]), "CASH")
        # If signal on prev close differs from cash start, schedule fill on first open
        pending = prior_state if prior_state == "QQQ" else None
        # Actually: we start forward books fresh in cash regardless of prior signal history
        # for FORWARD. For backtest, walk from start with pending from prior bar.
        if not forward:
            pending = prior_state  # may be QQQ or CASH; CASH means no buy
            if pending == "CASH":
                pending = None
        else:
            # Fresh $10k forward book: start in cash; only act on signals from forward bars.
            pending = None
            prior_state = "CASH"

    cash = capital
    shares = 0.0
    entry_basis = 0.0
    idle_cash_income = 0.0
    equity_rows: list[dict] = []
    trades: list[dict] = []
    holding = "CASH"

    q0 = float(ohlc["Close"].loc[first])
    spy_close = ohlc["SPY_Close"] if "SPY_Close" in ohlc.columns else None
    s0 = float(spy_close.loc[first]) if spy_close is not None else q0

    for d in dates:
        o = float(ohlc["Open"].loc[d])
        c = float(ohlc["Close"].loc[d])
        sma = float(ohlc["SMA200"].loc[d]) if not pd.isna(ohlc["SMA200"].loc[d]) else float("nan")

        # Fill pending from prior close
        if pending == "CASH" and shares > 0:
            proceeds = shares * o
            fee = proceeds * FEE
            pnl = (proceeds - fee) - entry_basis
            cash = proceeds - fee
            trades.append(
                {
                    "date" if not forward else "timestamp": (str(d.date()) if not forward else d.isoformat() + "Z"),
                    "side": "SELL",
                    "symbol": "QQQ",
                    "price": round(o, 6),
                    "qty": shares,
                    "fees": round(fee, 4),
                    "pnl": round(pnl, 2),
                    "reason": "close >1% below 200-day SMA",
                }
            )
            shares = 0.0
            holding = "CASH"
            entry_basis = 0.0
        elif pending == "QQQ" and shares == 0 and cash > 0:
            fee = cash * FEE
            spend = cash - fee
            shares = spend / o
            entry_basis = cash
            cash = 0.0
            holding = "QQQ"
            trades.append(
                {
                    "date" if not forward else "timestamp": (str(d.date()) if not forward else d.isoformat() + "Z"),
                    "side": "BUY",
                    "symbol": "QQQ",
                    "price": round(o, 6),
                    "qty": shares,
                    "fees": round(fee, 4),
                    "pnl": None if not forward else "",
                    "reason": "close >1% above 200-day SMA",
                }
            )
        pending = None

        # Idle cash earns BIL
        if shares == 0 and cash > 0:
            y = float(cash_y.get(d, 0.0) or 0.0)
            if y > 0:
                earn = cash * y
                cash += earn
                idle_cash_income += earn

        eq = cash + shares * c
        spy_px = float(spy_close.loc[d]) if spy_close is not None else c
        equity_rows.append(
            {
                "date": str(d.date()),
                "equity": round(eq, 2),
                "benchmark_qqq": round(capital * c / q0, 2),
                "benchmark_spy": round(capital * spy_px / s0, 2),
                "idle_cash_income": round(idle_cash_income, 2),
                "holding": holding,
            }
        )

        # New signal from today's close → next open
        desired = _target_from_close(c, sma, holding)
        if desired != holding:
            pending = desired
        prior_state = desired

    exposure = 0.0 if not equity_rows else max(0.0, 1.0 - cash / max(equity_rows[-1]["equity"], 1e-9))
    state = {
        "id": "S-NEW-5",
        "cash": round(cash, 2),
        "shares": shares,
        "symbol": "QQQ" if shares > 0 else None,
        "as_of": equity_rows[-1]["date"] if equity_rows else start.isoformat(),
        "experiment_label": EXPERIMENT_LABEL,
        "last_signal": "invested" if shares > 0 else "cash",
        "exposure": round(exposure, 4),
        "idle_cash_income": round(idle_cash_income, 2),
        "pending": pending,
        "last_decision": {
            "holding": "QQQ" if shares > 0 else "CASH",
            "cash": round(cash, 2),
            "shares": shares,
            "pending": pending,
            "note": "1% band around 200-day SMA; next-open fills; BIL on cash.",
        },
    }
    return equity_rows, trades, state


def _split_stats(eq_s: pd.Series, trades: list[dict], start: date, end: date | None, label: str) -> dict:
    sl = eq_s.loc[str(start) : (str(end) if end else None)]
    if len(sl) < 5:
        return {"label": label, "n_days": int(len(sl))}
    closed = [
        t
        for t in trades
        if t.get("pnl") is not None
        and t.get("pnl") != ""
        and start.isoformat() <= str(t.get("date") or "")[:10] <= (end.isoformat() if end else "9999")
    ]
    st = summarize_backtest(sl, closed, periods_per_year=252)
    return {
        "label": label,
        "start": str(sl.index[0].date()),
        "end": str(sl.index[-1].date()),
        "cagr": st["cagr"],
        "sharpe": st["sharpe"],
        "max_drawdown": st["max_drawdown"],
        "trades": st["trades"],
        "win_rate": st["win_rate"],
        "total_return": st["total_return"],
    }


def run_s_new_5() -> dict:
    meta = StrategyMeta(
        id="S-NEW-5",
        name="QQQ 200-day band (unlevered)",
        display_name="QQQ Trend Band",
        category="Stock Strategy",
        source="https://x.com/TbDoNotFomo/status/2125745724981973154",
        why="A popular 200-day trend filter, shown here without the leverage used in the X post. It tests whether a simple trend filter cuts drawdown.",
        why_fail="Historical max drawdown is about -52% (2000-02 whipsaws) and -24% since 2016, over the 10% limit. It lagged QQQ buy-and-hold on return since 2016 (about 15% vs 19%). Tracker only.",
        rules=[
            "Hold QQQ when its close is more than 1% above its 200-day SMA.",
            "Move to cash when its close is more than 1% below the 200-day SMA.",
            "Otherwise keep the prior state (hysteresis band).",
            "Signals use the closed daily bar; paper fills at the next regular-session open.",
            f"Cost {FEE*100:.3f}% per side. Idle cash earns BIL (same proxy as other stock tests).",
            "Long-only QQQ, no leverage (unlike the QLD post). Paper only — no broker keys.",
        ],
        benchmarks=["QQQ buy-and-hold", "SPY buy-and-hold"],
        fee_per_side=FEE,
    )
    meta_public = meta.to_public()
    meta_public["claims_vs_reality"] = (
        "Claim: leveraged QLD 200-day trend post. Reality: this unlevered QQQ band "
        "still breaches the 10% drawdown limit and lags QQQ buy-and-hold since 2016."
    )

    qqq = load_yahoo_ohlc("QQQ", DATA_START)
    spy = load_yahoo_ohlc("SPY", DATA_START)
    bil = load_yahoo(["BIL"], "2007-05-01")["BIL"].dropna()
    # Align
    idx = qqq.index.intersection(spy.index)
    qqq = qqq.loc[idx].copy()
    spy = spy.loc[idx]
    qqq["SMA200"] = qqq["Close"].rolling(200).mean()
    qqq["SPY_Close"] = spy["Close"]
    bil = bil.reindex(qqq.index).ffill()
    # Before BIL exists, cash yield = 0
    cash_y = bil_daily_yield(bil).fillna(0.0)

    # Backtest through latest available bar
    last_bt = min(date.today(), qqq.index[-1].date())
    equity, trades, _ = _simulate(
        qqq, bil, cash_y, start=BACKTEST_START, end=last_bt, forward=False
    )
    eq_s = pd.Series({pd.Timestamp(r["date"]): r["equity"] for r in equity})
    closed = [t for t in trades if t.get("pnl") is not None]
    stats = summarize_backtest(eq_s, closed, periods_per_year=252)
    stats["start"] = BACKTEST_START.isoformat()
    stats["end"] = str(eq_s.index[-1].date()) if len(eq_s) else last_bt.isoformat()
    stats["data_source"] = "Yahoo Finance adjusted daily OHLC (QQQ, SPY, BIL)"
    stats["holdout_start"] = HOLDOUT_START.isoformat()
    stats["holdout_end"] = stats["end"]
    held = sum(1 for r in equity if r.get("holding") == "QQQ")
    stats["time_in_market"] = held / len(equity) if equity else None
    stats["fill_count"] = len(trades)

    q_w = qqq.loc[str(BACKTEST_START) : str(last_bt)]
    qqq_bh = CAPITAL * q_w["Close"] / float(q_w["Close"].iloc[0])
    spy_bh = CAPITAL * q_w["SPY_Close"] / float(q_w["SPY_Close"].iloc[0])
    stats["benchmark_qqq_cagr"] = cagr(qqq_bh, 252)
    stats["benchmark_qqq_total_return"] = float(qqq_bh.iloc[-1] / CAPITAL - 1)
    stats["benchmark_qqq_max_drawdown"] = max_drawdown(qqq_bh)
    stats["benchmark_spy_cagr"] = cagr(spy_bh, 252)
    stats["benchmark_spy_total_return"] = float(spy_bh.iloc[-1] / CAPITAL - 1)
    stats["benchmark_spy_max_drawdown"] = max_drawdown(spy_bh)
    stats["benchmark_gap"] = (
        float(stats["total_return"] - stats["benchmark_qqq_total_return"])
        if stats.get("total_return") is not None
        else None
    )

    stats["in_sample"] = _split_stats(eq_s, trades, BACKTEST_START, date(2015, 12, 31), "In-sample before 2016")
    oos = _split_stats(eq_s, trades, HOLDOUT_START, last_bt, "Out-of-sample from 2016")
    q_oos = qqq_bh.loc[str(HOLDOUT_START) :]
    if len(q_oos) > 5:
        oos["benchmark_qqq_cagr"] = cagr(q_oos, 252)
        oos["benchmark_qqq_sharpe"] = sharpe_ratio(q_oos.pct_change().fillna(0), 252)
    stats["out_of_sample"] = oos

    folder = HERE / "S-NEW-5"
    write_json(folder / "META.json", meta_public)
    write_json(folder / "backtest_stats.json", stats)
    write_csv(folder / "equity_backtest.csv", equity)
    write_csv(folder / "trades_backtest.csv", trades)

    fwd_eq, fwd_tr, state = _simulate(qqq, bil, cash_y, start=FORWARD_START, end=None, forward=True)
    if not fwd_eq:
        fwd_eq = [
            {
                "date": FORWARD_START.isoformat(),
                "equity": CAPITAL,
                "benchmark_qqq": CAPITAL,
                "benchmark_spy": CAPITAL,
                "idle_cash_income": 0.0,
                "holding": "CASH",
            }
        ]
        state = {
            "id": "S-NEW-5",
            "cash": CAPITAL,
            "shares": 0.0,
            "symbol": None,
            "as_of": FORWARD_START.isoformat(),
            "experiment_label": EXPERIMENT_LABEL,
            "last_signal": "cash",
            "exposure": 0.0,
            "idle_cash_income": 0.0,
            "last_decision": {
                "holding": "CASH",
                "cash": CAPITAL,
                "note": "QQQ below 200-day SMA band → start in cash.",
            },
            "status": "In cash",
        }

    write_csv(
        folder / "forward" / "equity.csv",
        fwd_eq,
        fieldnames=["date", "equity", "benchmark_qqq", "benchmark_spy", "idle_cash_income", "holding"],
    )
    write_csv(
        folder / "forward" / "trades.csv",
        fwd_tr,
        fieldnames=["timestamp", "side", "symbol", "price", "qty", "fees", "pnl", "reason"],
    )
    write_json(folder / "forward" / "state.json", state)
    return {"meta": meta_public, "stats": stats, "forward": fwd_eq[-1], "state": state}


# ---------------------------------------------------------------------------
# S-NEW-6 — Williams %R(2) Dip (SPY), viral-claim check
# ---------------------------------------------------------------------------

S6_BACKTEST_START = date(1993, 11, 1)
S6_HOLDOUT_START = date(2017, 1, 1)
S6_DATA_START = "1993-01-01"
S6_FEE = STOCK_FEE  # 0.075%
S6_ENTRY = -90.0
S6_EXIT = -30.0
VIRAL_CLAIM_NOTE = (
    "Viral-claim check: tracked to see if the claim holds forward, not a recommendation."
)


def williams_r(high: pd.Series, low: pd.Series, close: pd.Series, period: int = 2) -> pd.Series:
    """Williams %R(period). Range-zero bars → -50 (neutral)."""
    hh = high.rolling(period).max()
    ll = low.rolling(period).min()
    span = hh - ll
    wr = (hh - close) / span * -100.0
    wr = wr.where(span > 0, -50.0)
    return wr


def _s6_simulate(
    ohlc: pd.DataFrame,
    cash_y: pd.Series,
    *,
    start: date,
    end: date | None,
    capital: float = CAPITAL,
    forward: bool = False,
) -> tuple[list[dict], list[dict], dict]:
    """Market-on-close: signal and fill at the same day's close. Cash earns BIL when flat."""
    dates = [d for d in ohlc.index if d.date() >= start and (end is None or d.date() <= end)]
    if not dates:
        state = {
            "id": "S-NEW-6",
            "cash": capital,
            "shares": 0.0,
            "symbol": None,
            "as_of": start.isoformat(),
            "experiment_label": EXPERIMENT_LABEL,
            "last_signal": "cash",
            "exposure": 0.0,
            "idle_cash_income": 0.0,
            "last_decision": {"holding": "CASH", "cash": capital},
            "status": "In cash",
            "viral_claim_check": True,
        }
        return (
            [
                {
                    "date": start.isoformat(),
                    "equity": capital,
                    "benchmark_spy": capital,
                    "idle_cash_income": 0.0,
                    "holding": "CASH",
                    "williams_r": None,
                }
            ],
            [],
            state,
        )

    cash = capital
    shares = 0.0
    entry_basis = 0.0
    idle_cash_income = 0.0
    equity_rows: list[dict] = []
    trades: list[dict] = []
    holding = "CASH"
    invested_days = 0

    first = dates[0]
    s0 = float(ohlc["Close"].loc[first])
    full_idx = list(ohlc.index)

    for d in dates:
        loc = full_idx.index(d)
        c = float(ohlc["Close"].loc[d])
        wr = float(ohlc["WR2"].loc[d]) if not pd.isna(ohlc["WR2"].loc[d]) else float("nan")
        yday_high = float(ohlc["High"].iloc[loc - 1]) if loc >= 1 else float("nan")

        # Exit first (if long), then entry (if flat) — both at today's close.
        if shares > 0 and not pd.isna(wr):
            exit_hi = (not pd.isna(yday_high)) and c > yday_high
            exit_wr = wr > S6_EXIT
            if exit_hi or exit_wr:
                proceeds = shares * c
                fee = proceeds * S6_FEE
                pnl = (proceeds - fee) - entry_basis
                cash = proceeds - fee
                reason = "close > yesterday high" if exit_hi else "%R(2) > -30"
                if exit_hi and exit_wr:
                    reason = "close > yesterday high and %R(2) > -30"
                trades.append(
                    {
                        "date" if not forward else "timestamp": (
                            str(d.date()) if not forward else d.isoformat() + "Z"
                        ),
                        "side": "SELL",
                        "symbol": "SPY",
                        "price": round(c, 6),
                        "qty": shares,
                        "fees": round(fee, 4),
                        "pnl": round(pnl, 2),
                        "reason": reason,
                    }
                )
                shares = 0.0
                holding = "CASH"
                entry_basis = 0.0

        if shares == 0 and cash > 0 and not pd.isna(wr) and wr < S6_ENTRY:
            fee = cash * S6_FEE
            spend = cash - fee
            shares = spend / c
            entry_basis = cash
            cash = 0.0
            holding = "SPY"
            trades.append(
                {
                    "date" if not forward else "timestamp": (
                        str(d.date()) if not forward else d.isoformat() + "Z"
                    ),
                    "side": "BUY",
                    "symbol": "SPY",
                    "price": round(c, 6),
                    "qty": shares,
                    "fees": round(fee, 4),
                    "pnl": None if not forward else "",
                    "reason": "%R(2) < -90",
                }
            )

        if shares == 0 and cash > 0:
            y = float(cash_y.get(d, 0.0) or 0.0)
            if y > 0:
                earn = cash * y
                cash += earn
                idle_cash_income += earn

        if shares > 0:
            invested_days += 1

        eq = cash + shares * c
        equity_rows.append(
            {
                "date": str(d.date()),
                "equity": round(eq, 2),
                "benchmark_spy": round(capital * c / s0, 2),
                "idle_cash_income": round(idle_cash_income, 2),
                "holding": holding,
                "williams_r": None if pd.isna(wr) else round(wr, 4),
            }
        )

    exposure = (
        0.0
        if not equity_rows
        else max(0.0, 1.0 - cash / max(equity_rows[-1]["equity"], 1e-9))
    )
    time_in_market = invested_days / len(equity_rows) if equity_rows else 0.0
    state = {
        "id": "S-NEW-6",
        "cash": round(cash, 2),
        "shares": shares,
        "symbol": "SPY" if shares > 0 else None,
        "as_of": equity_rows[-1]["date"] if equity_rows else start.isoformat(),
        "experiment_label": EXPERIMENT_LABEL,
        "last_signal": "invested" if shares > 0 else "cash",
        "exposure": round(exposure, 4),
        "time_in_market": round(time_in_market, 4),
        "idle_cash_income": round(idle_cash_income, 2),
        "viral_claim_check": True,
        "last_decision": {
            "holding": "SPY" if shares > 0 else "CASH",
            "cash": round(cash, 2),
            "shares": shares,
            "williams_r": equity_rows[-1].get("williams_r") if equity_rows else None,
            "note": "Williams %R(2) dip; market-on-close fills; BIL on cash.",
        },
    }
    return equity_rows, trades, state


def _s6_period_stats(
    eq_s: pd.Series,
    trades: list[dict],
    spy_bh: pd.Series,
    equity_rows: list[dict],
    start: date,
    end: date | None,
    label: str,
) -> dict:
    end_s = end.isoformat() if end else None
    sl = eq_s.loc[str(start):end_s]
    if len(sl) < 5:
        return {"label": label, "n_days": int(len(sl))}
    closed = [
        t
        for t in trades
        if t.get("pnl") is not None
        and t.get("pnl") != ""
        and start.isoformat() <= str(t.get("date") or "")[:10] <= (end.isoformat() if end else "9999")
    ]
    st = summarize_backtest(sl, closed, periods_per_year=252)
    held = sum(
        1
        for r in equity_rows
        if r.get("holding") == "SPY"
        and start.isoformat() <= r["date"] <= (end.isoformat() if end else "9999")
    )
    n = sum(
        1
        for r in equity_rows
        if start.isoformat() <= r["date"] <= (end.isoformat() if end else "9999")
    )
    spy_sl = spy_bh.loc[str(start):end_s]
    out = {
        "label": label,
        "start": str(sl.index[0].date()),
        "end": str(sl.index[-1].date()),
        "cagr": st["cagr"],
        "sharpe": st["sharpe"],
        "max_drawdown": st["max_drawdown"],
        "trades": st["trades"],
        "win_rate": st["win_rate"],
        "total_return": st["total_return"],
        "exposure": (held / n) if n else None,
        "time_in_market": (held / n) if n else None,
        "over_10pct_dd": st["max_drawdown"] < -0.10 if st.get("max_drawdown") is not None else None,
    }
    if len(spy_sl) > 5:
        out["benchmark_spy_cagr"] = cagr(spy_sl, 252)
        out["benchmark_spy_sharpe"] = sharpe_ratio(spy_sl.pct_change().fillna(0), 252)
        out["benchmark_spy_max_drawdown"] = max_drawdown(spy_sl)
        out["benchmark_spy_total_return"] = float(spy_sl.iloc[-1] / spy_sl.iloc[0] - 1)
    return out


def run_s_new_6() -> dict:
    meta = StrategyMeta(
        id="S-NEW-6",
        name="Williams %R(2) Dip (SPY)",
        display_name="Williams Dip Claim",
        category="Stock Strategy",
        source="https://x.com/i/status/2122298651984740525",
        why=(
            "Picked from an X viral-claim sweep (Nov 28, 2026). It was the only claim that beat a "
            "random-entry control by a wide margin in our test: ~9.6%/yr with Sharpe 0.88 vs SPY's "
            "0.63, about 70% win rate across 600+ trades since 1993, in the market ~22% of days."
        ),
        why_fail=(
            "Most of the edge comes from filling at the close; with next-morning fills the post-2017 "
            "return drops to ~4%/yr. Max drawdown ~18% breaches the 10% limit. Same dip-buying family "
            "as S-NEW-2, so they can lose together in sharp sell-offs. Mean-reversion edges can fade "
            "once crowded."
        ),
        rules=[
            "Data: Yahoo SPY daily OHLC (adjusted).",
            "%R(2) = (highest high of last 2 days − close) / (highest high of last 2 days − lowest low of last 2 days) × −100.",
            "Entry: if flat and %R(2) < −90 at today's close, buy SPY at today's close (paper market-on-close).",
            "Exit: if long and (close > yesterday's high OR %R(2) > −30), sell at today's close.",
            "100% equity, long only, no leverage, no stops.",
            f"Cost {S6_FEE*100:.3f}% per side. Idle cash earns BIL (same proxy as other S-NEW trackers).",
            "Paper only — no broker keys, no live orders.",
        ],
        benchmarks=["SPY buy-and-hold"],
        fee_per_side=S6_FEE,
    )
    meta_public = meta.to_public()
    meta_public["claims_vs_reality"] = (
        "Post claims 81% win rate and profit factor 2+. Our check: ~71% win rate after costs, "
        "CAGR 9.6% vs SPY 10.6%, but far smaller drawdowns (−18% vs −55%)."
    )
    meta_public["viral_claim_check"] = True
    meta_public["viral_prompt_check"] = False
    meta_public["note"] = VIRAL_CLAIM_NOTE
    meta_public["badge"] = "Viral-claim check"

    spy = load_yahoo_ohlc("SPY", S6_DATA_START)
    bil = load_yahoo(["BIL"], "2007-05-01")["BIL"].dropna()
    spy = spy.copy()
    spy["WR2"] = williams_r(spy["High"], spy["Low"], spy["Close"], 2)
    bil = bil.reindex(spy.index).ffill()
    cash_y = bil_daily_yield(bil).fillna(0.0)

    last_bt = min(date.today(), spy.index[-1].date())
    equity, trades, _ = _s6_simulate(
        spy, cash_y, start=S6_BACKTEST_START, end=last_bt, forward=False
    )
    eq_s = pd.Series({pd.Timestamp(r["date"]): r["equity"] for r in equity})
    closed = [t for t in trades if t.get("pnl") is not None]
    stats = summarize_backtest(eq_s, closed, periods_per_year=252)
    stats["start"] = S6_BACKTEST_START.isoformat()
    stats["end"] = str(eq_s.index[-1].date()) if len(eq_s) else last_bt.isoformat()
    stats["data_source"] = "Yahoo Finance adjusted daily OHLC (SPY, BIL)"
    stats["holdout_start"] = S6_HOLDOUT_START.isoformat()
    stats["holdout_end"] = stats["end"]
    held = sum(1 for r in equity if r.get("holding") == "SPY")
    stats["time_in_market"] = held / len(equity) if equity else None
    stats["exposure"] = stats["time_in_market"]
    stats["fill_count"] = len(trades)
    # Historical path breaches the 10% desk limit (~−18% full / ~−14% holdout).
    stats["over_10pct_dd"] = True

    spy_w = spy.loc[str(S6_BACKTEST_START) : str(last_bt)]
    spy_bh = CAPITAL * spy_w["Close"] / float(spy_w["Close"].iloc[0])
    stats["benchmark_spy_cagr"] = cagr(spy_bh, 252)
    stats["benchmark_spy_sharpe"] = sharpe_ratio(spy_bh.pct_change().fillna(0), 252)
    stats["benchmark_spy_total_return"] = float(spy_bh.iloc[-1] / CAPITAL - 1)
    stats["benchmark_spy_max_drawdown"] = max_drawdown(spy_bh)
    stats["benchmark_gap"] = (
        float(stats["total_return"] - stats["benchmark_spy_total_return"])
        if stats.get("total_return") is not None
        else None
    )

    full = _s6_period_stats(
        eq_s, trades, spy_bh, equity, S6_BACKTEST_START, last_bt, "Full sample 1993-11 → last close"
    )
    holdout = _s6_period_stats(
        eq_s, trades, spy_bh, equity, S6_HOLDOUT_START, last_bt, "Holdout from 2017-01-01"
    )
    # Align holdout SPY BH to holdout start capital base for apples-to-apples CAGR
    spy_oos = spy.loc[str(S6_HOLDOUT_START) : str(last_bt)]
    if len(spy_oos) > 5:
        spy_oos_bh = CAPITAL * spy_oos["Close"] / float(spy_oos["Close"].iloc[0])
        holdout["benchmark_spy_cagr"] = cagr(spy_oos_bh, 252)
        holdout["benchmark_spy_sharpe"] = sharpe_ratio(spy_oos_bh.pct_change().fillna(0), 252)
        holdout["benchmark_spy_max_drawdown"] = max_drawdown(spy_oos_bh)
        holdout["benchmark_spy_total_return"] = float(spy_oos_bh.iloc[-1] / CAPITAL - 1)
    stats["full_sample"] = full
    stats["in_sample"] = _s6_period_stats(
        eq_s,
        trades,
        spy_bh,
        equity,
        S6_BACKTEST_START,
        date(2016, 12, 31),
        "In-sample before 2017",
    )
    stats["out_of_sample"] = holdout

    folder = HERE / "S-NEW-6"
    write_json(folder / "META.json", meta_public)
    write_json(folder / "backtest_stats.json", stats)
    write_csv(folder / "equity_backtest.csv", equity)
    write_csv(folder / "trades_backtest.csv", trades)

    fwd_eq, fwd_tr, state = _s6_simulate(
        spy, cash_y, start=FORWARD_START, end=None, forward=True
    )
    if not fwd_eq:
        fwd_eq = [
            {
                "date": FORWARD_START.isoformat(),
                "equity": CAPITAL,
                "benchmark_spy": CAPITAL,
                "idle_cash_income": 0.0,
                "holding": "CASH",
                "williams_r": None,
            }
        ]
        state = {
            "id": "S-NEW-6",
            "cash": CAPITAL,
            "shares": 0.0,
            "symbol": None,
            "as_of": FORWARD_START.isoformat(),
            "experiment_label": EXPERIMENT_LABEL,
            "last_signal": "cash",
            "exposure": 0.0,
            "idle_cash_income": 0.0,
            "viral_claim_check": True,
            "last_decision": {
                "holding": "CASH",
                "cash": CAPITAL,
                "note": "Fresh $10k forward book; await %R(2) < -90.",
            },
            "status": "In cash",
        }

    write_forward_ledger(folder, fwd_eq, fwd_tr, state)
    # Also keep equity fieldnames stable if write_forward_ledger used first-row keys
    write_csv(
        folder / "forward" / "equity.csv",
        fwd_eq,
        fieldnames=["date", "equity", "benchmark_spy", "idle_cash_income", "holding", "williams_r"],
    )
    write_csv(
        folder / "forward" / "trades.csv",
        fwd_tr,
        fieldnames=["timestamp", "side", "symbol", "price", "qty", "fees", "pnl", "reason"],
    )
    write_json(folder / "forward" / "state.json", state)
    return {"meta": meta_public, "stats": stats, "forward": fwd_eq[-1], "state": state}
