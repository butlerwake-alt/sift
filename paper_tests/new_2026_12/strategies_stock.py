#!/usr/bin/env python3
"""S-NEW-5 QQQ 200-day band (unlevered). Paper only."""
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
    write_json,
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
