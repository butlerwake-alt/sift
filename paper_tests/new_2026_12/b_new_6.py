"""B-NEW-6 Bitcoin Pinch — 5% BTC sleeve in T-bills, monthly rebalance.

Scan panel stamped Nov 29, 2026. Forward book starts SCAN_FORWARD_START (cash).
Paper only; long-only; no leverage; no vol-sizing / vol-brake variants.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

import numpy as np
import pandas as pd

from common import (
    CAPITAL,
    CRYPTO_FEE,
    HERE,
    SCAN_EXPERIMENT_LABEL,
    SCAN_FORWARD_START,
    SCAN_NOTE,
    StrategyMeta,
    bil_daily_yield,
    cagr,
    fetch_coinbase_daily,
    load_yahoo,
    max_drawdown,
    scan_meta_public,
    sharpe_ratio,
    summarize_backtest,
    write_csv,
    write_json,
)

FEE = CRYPTO_FEE  # 0.375%/side (1.5× desk crypto)
BTC_W = 0.05
CASH_W = 0.95
BT_START = date(2014, 9, 1)
DATA_START = date(2014, 1, 1)
DESK_DD = 0.10

PANEL = {
    "window": "Sep 2014 – Nov 2026",
    "cagr": 0.052,
    "max_drawdown": -0.062,
    "sharpe": 0.94,
    "rebalances": 147,
    "at_0375_cagr": 0.0519,
    "at_0375_max_drawdown": -0.0621,
    "note": SCAN_NOTE,
}

RULES = [
    "Target 5% BTC (Coinbase BTC-USD daily, same feed as B-NEW-5) and 95% cash earning BIL.",
    "At the first daily bar of each month, rebalance back to 5/95 at that bar's open.",
    f"Cost {FEE*100:.3f}%/side on BTC turnover (1.5× desk crypto); also report doubled cost.",
    "Long-only, no leverage, paper only — no exchange keys. No volatility sizing.",
]


def is_month_open_bar(ts: pd.Timestamp, prev: pd.Timestamp | None) -> bool:
    """True on the first daily bar of each calendar month.

    When prev is None (no prior bar in the feed), treat ts as a month-open only if
    it falls on calendar day 1–3 (covers weekends/holidays before the first print).
    """
    if prev is None:
        return int(ts.day) <= 3
    return ts.month != prev.month or ts.year != prev.year


def target_btc_fraction() -> float:
    return BTC_W


def rebalance_btc_cash(
    *,
    cash: float,
    btc_units: float,
    open_px: float,
    cost_side: float,
    target_btc_w: float = BTC_W,
) -> tuple[float, float, float, float, str | None]:
    """Rebalance to target_btc_w / (1-target) at open_px.

    Returns (cash, btc_units, fee, qty, side) where side is BUY/SELL/None.
    """
    equity = cash + btc_units * open_px
    if equity <= 0 or open_px <= 0:
        return cash, btc_units, 0.0, 0.0, None
    target_btc_val = equity * target_btc_w
    cur_btc_val = btc_units * open_px
    delta = target_btc_val - cur_btc_val
    if abs(delta) < 1e-8:
        return cash, btc_units, 0.0, 0.0, None
    if delta > 0:
        need = delta * (1.0 + cost_side)
        if cash < need:
            spend = cash / (1.0 + cost_side)
            fee = cash - spend
            qty = spend / open_px
            cash = 0.0
            btc_units += qty
            return cash, btc_units, fee, qty, "BUY"
        fee = delta * cost_side
        qty = delta / open_px
        cash -= delta + fee
        btc_units += qty
        return cash, btc_units, fee, qty, "BUY"
    sell_val = abs(delta)
    qty = sell_val / open_px
    fee = sell_val * cost_side
    cash += sell_val - fee
    btc_units -= qty
    if abs(btc_units) < 1e-12:
        btc_units = 0.0
    return cash, btc_units, fee, qty, "SELL"


def simulate_bitcoin_pinch(
    btc: pd.DataFrame,
    bil: pd.Series,
    cash_y: pd.Series,
    *,
    start: date,
    end: date | None,
    capital: float = CAPITAL,
    cost_side: float = FEE,
    forward: bool = False,
) -> tuple[list[dict], list[dict], dict]:
    """Daily equity. Rebalance at first bar of each month at that bar's open."""
    idx = btc.index
    dates = [d for d in idx if d.date() >= start and (end is None or d.date() <= end)]
    if not dates:
        state = {
            "id": "B-NEW-6",
            "cash": capital,
            "btc": 0.0,
            "as_of": start.isoformat(),
            "experiment_label": SCAN_EXPERIMENT_LABEL,
            "last_signal": "cash",
            "exposure": 0.0,
            "idle_cash_income": 0.0,
            "last_decision": {
                "holding": "CASH",
                "cash": capital,
                "note": "Fresh $10k forward book; await first month-open 5/95 rebalance.",
            },
            "status": "In cash",
        }
        return (
            [
                {
                    "date": start.isoformat(),
                    "equity": capital,
                    "benchmark_btc": capital,
                    "benchmark_bil": capital,
                    "idle_cash_income": 0.0,
                    "holding": "CASH",
                }
            ],
            [],
            state,
        )

    cash = float(capital)
    btc_units = 0.0
    idle = 0.0
    equity_rows: list[dict] = []
    trades: list[dict] = []
    # Seed prev from the last bar before the window so a mid-month start
    # (e.g. forward Nov 30) does not false-trigger as a month-open.
    prior = [d for d in idx if d.date() < start]
    prev: pd.Timestamp | None = prior[-1] if prior else None
    n_rebal = 0

    # Benchmarks
    b0 = float(btc["Close"].loc[dates[0]])
    btc_bh_units = capital / b0
    # BIL buy-and-hold from first available
    bil_a = bil.reindex(idx).ffill()
    bil0 = float(bil_a.loc[dates[0]]) if dates[0] in bil_a.index and bil_a.loc[dates[0]] > 0 else None
    bil_units = (capital / bil0) if bil0 else 0.0

    # Forward books start flat cash; first calendar month-open on/after start triggers rebalance
    for ts in dates:
        # Rebalance at month-open
        if is_month_open_bar(ts, prev):
            open_px = float(btc["Open"].loc[ts])
            if np.isfinite(open_px) and open_px > 0:
                cash, btc_units, fee, qty, side = rebalance_btc_cash(
                    cash=cash,
                    btc_units=btc_units,
                    open_px=open_px,
                    cost_side=cost_side,
                    target_btc_w=BTC_W,
                )
                if side:
                    n_rebal += 1
                    trades.append(
                        {
                            "timestamp": str(ts.date()),
                            "side": side,
                            "symbol": "BTC-USD",
                            "price": round(open_px, 6),
                            "qty": round(qty, 8),
                            "fees": round(fee, 4),
                            "pnl": None,
                            "reason": "month-open 5/95 rebalance",
                        }
                    )

        # Idle cash earns BIL
        if ts in cash_y.index and cash > 0:
            y = float(cash_y.loc[ts]) if np.isfinite(cash_y.loc[ts]) else 0.0
            if y > 0:
                earn = cash * y
                cash += earn
                idle += earn

        close_px = float(btc["Close"].loc[ts])
        equity = cash + btc_units * close_px
        bil_mark = (
            bil_units * float(bil_a.loc[ts])
            if bil_units and ts in bil_a.index and np.isfinite(bil_a.loc[ts])
            else capital
        )
        holding = "BTC+BIL" if btc_units > 0 else "CASH"
        equity_rows.append(
            {
                "date": str(ts.date()),
                "equity": round(equity, 4),
                "benchmark_btc": round(btc_bh_units * close_px, 4),
                "benchmark_bil": round(bil_mark, 4),
                "idle_cash_income": round(idle, 4),
                "holding": holding,
            }
        )
        prev = ts

    last_eq = equity_rows[-1]["equity"] if equity_rows else capital
    btc_val = btc_units * float(btc["Close"].loc[dates[-1]])
    exposure = btc_val / last_eq if last_eq > 0 else 0.0
    state = {
        "id": "B-NEW-6",
        "cash": round(cash, 4),
        "btc": round(btc_units, 8),
        "shares": round(btc_units, 8),
        "as_of": equity_rows[-1]["date"] if equity_rows else start.isoformat(),
        "experiment_label": SCAN_EXPERIMENT_LABEL,
        "last_signal": "invested" if exposure >= 0.005 else "cash",
        "exposure": round(exposure, 4),
        "idle_cash_income": round(idle, 4),
        "n_rebalances": n_rebal,
        "last_decision": {
            "holding": ["BTC-USD", "CASH"] if btc_units > 0 else ["CASH"],
            "cash": round(cash, 4),
            "btc_units": round(btc_units, 8),
            "target": "5/95",
        },
        "status": "Invested" if exposure >= 0.005 else "In cash",
    }
    return equity_rows, trades, state


def _stamp_panel(stats: dict) -> dict:
    stats = dict(stats)
    stats["label"] = "Historical backtest, not forward results"
    stats["panel_note"] = SCAN_NOTE
    stats["panel_source"] = PANEL
    stats["cagr"] = PANEL["cagr"]
    stats["max_drawdown"] = PANEL["max_drawdown"]
    stats["sharpe"] = PANEL["sharpe"]
    stats["rebalances"] = PANEL["rebalances"]
    stats["over_10pct_dd"] = PANEL["max_drawdown"] < -DESK_DD
    return stats


def run_b_new_6() -> dict:
    meta = StrategyMeta(
        id="B-NEW-6",
        name="5% Bitcoin sleeve in T-bills (monthly rebalance)",
        display_name="Bitcoin Pinch",
        category="Bot Strategy",
        family="Bot Strategy",
        source="https://www.nber.org/papers/w24877",
        why=(
            "Instead of timing BTC, which failed the desk's drawdown tests in H1/H2, "
            "hold a fixed 5% pinch of Bitcoin and 95% T-bills and rebalance monthly. "
            "That harvests BTC's uncorrelated return and caps the damage of an 80% crash. "
            "Max DD was -6.2% in a 12-year backtest. "
            "Source: https://www.nber.org/papers/w24877"
        ),
        why_fail=(
            "The return comes almost entirely from BTC's historic bull run. "
            "Since 2021 it is CAGR 4.5% with Sharpe 0.45, barely above T-bills at times. "
            "The 10% version breached the limit (-13.5%)."
        ),
        rules=RULES,
        benchmarks=["BTC buy-and-hold", "BIL"],
        fee_per_side=FEE,
    )
    meta_public = scan_meta_public(meta)
    meta_public["badge"] = "New experiment"
    meta_public["note"] = SCAN_NOTE

    btc = fetch_coinbase_daily("BTC-USD", DATA_START)
    bil = load_yahoo(["BIL"], "2007-05-01")["BIL"].dropna()
    bil = bil.reindex(btc.index).ffill()
    cash_y = bil_daily_yield(bil).fillna(0.0)

    last_complete = datetime.now(timezone.utc).date() - timedelta(days=1)
    last_bt = min(last_complete, btc.index[-1].date())
    equity, trades, _ = simulate_bitcoin_pinch(
        btc, bil, cash_y, start=BT_START, end=last_bt, forward=False
    )
    eq_s = pd.Series({pd.Timestamp(r["date"]): r["equity"] for r in equity})
    stats = summarize_backtest(eq_s, trades, periods_per_year=365)
    stats["start"] = BT_START.isoformat()
    stats["end"] = str(eq_s.index[-1].date()) if len(eq_s) else last_bt.isoformat()
    stats["data_source"] = "Coinbase Exchange public daily candles (BTC-USD) + Yahoo BIL"
    stats["fill_count"] = len(trades)
    stats["computed_cagr"] = stats.get("cagr")
    stats["computed_max_drawdown"] = stats.get("max_drawdown")
    stats = _stamp_panel(stats)

    eq2, tr2, _ = simulate_bitcoin_pinch(
        btc, bil, cash_y, start=BT_START, end=last_bt, cost_side=FEE * 2, forward=False
    )
    eq2_s = pd.Series({pd.Timestamp(r["date"]): r["equity"] for r in eq2})
    stats["doubled_cost_cagr"] = cagr(eq2_s, 365) if len(eq2_s) > 5 else None
    stats["doubled_cost_max_drawdown"] = max_drawdown(eq2_s) if len(eq2_s) > 5 else None
    # Panel also reports at 0.375%/side (same as FEE)
    stats["at_desk_cost_cagr"] = PANEL["at_0375_cagr"]
    stats["at_desk_cost_max_drawdown"] = PANEL["at_0375_max_drawdown"]

    btc_bh = pd.Series({pd.Timestamp(r["date"]): r["benchmark_btc"] for r in equity})
    stats["benchmark_btc_cagr"] = cagr(btc_bh, 365) if len(btc_bh) > 5 else None
    stats["benchmark_btc_max_drawdown"] = max_drawdown(btc_bh) if len(btc_bh) > 5 else None
    bil_bh = pd.Series({pd.Timestamp(r["date"]): r["benchmark_bil"] for r in equity})
    stats["benchmark_bil_cagr"] = cagr(bil_bh, 365) if len(bil_bh) > 5 else None

    folder = HERE / "B-NEW-6"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "forward").mkdir(exist_ok=True)
    write_json(folder / "META.json", meta_public)
    write_json(folder / "backtest_stats.json", stats)
    write_csv(folder / "equity_backtest.csv", equity)
    write_csv(folder / "trades_backtest.csv", trades)

    fwd_end = last_complete if last_complete >= SCAN_FORWARD_START else None
    if fwd_end is None:
        fwd_eq, fwd_tr, state = [], [], {}
    else:
        fwd_eq, fwd_tr, state = simulate_bitcoin_pinch(
            btc, bil, cash_y, start=SCAN_FORWARD_START, end=fwd_end, forward=True
        )

    if not fwd_eq:
        fwd_eq = [
            {
                "date": SCAN_FORWARD_START.isoformat(),
                "equity": CAPITAL,
                "benchmark_btc": CAPITAL,
                "benchmark_bil": CAPITAL,
                "idle_cash_income": 0.0,
                "holding": "CASH",
            }
        ]
        fwd_tr = []
        state = {
            "id": "B-NEW-6",
            "cash": CAPITAL,
            "btc": 0.0,
            "shares": 0.0,
            "as_of": SCAN_FORWARD_START.isoformat(),
            "experiment_label": SCAN_EXPERIMENT_LABEL,
            "last_signal": "cash",
            "exposure": 0.0,
            "idle_cash_income": 0.0,
            "last_decision": {
                "holding": ["CASH"],
                "cash": CAPITAL,
                "note": "Fresh $10k forward book; await first month-open 5/95 rebalance.",
            },
            "status": "In cash",
        }

    write_csv(
        folder / "forward" / "equity.csv",
        fwd_eq,
        fieldnames=[
            "date",
            "equity",
            "benchmark_btc",
            "benchmark_bil",
            "idle_cash_income",
            "holding",
        ],
    )
    write_csv(
        folder / "forward" / "trades.csv",
        fwd_tr,
        fieldnames=["timestamp", "side", "symbol", "price", "qty", "fees", "pnl", "reason"],
    )
    write_json(folder / "forward" / "state.json", state)
    return {"meta": meta_public, "stats": stats, "forward": fwd_eq[-1], "state": state}
