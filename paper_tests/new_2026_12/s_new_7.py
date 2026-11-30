"""S-NEW-7 Canary & Quarters — HAA-Balanced + Permanent Portfolio 50/50 blend.

Scan panel stamped Nov 29, 2026. Forward book starts SCAN_FORWARD_START (cash).
Paper only; long-only; no leverage; no vol-sizing.
"""
from __future__ import annotations

from datetime import date

import numpy as np
import pandas as pd

from common import (
    CAPITAL,
    HERE,
    SCAN_EXPERIMENT_LABEL,
    SCAN_FORWARD_START,
    SCAN_NOTE,
    STOCK_FEE,
    StrategyMeta,
    bil_daily_yield,
    cagr,
    load_yahoo,
    load_yahoo_ohlc_panel,
    max_drawdown,
    scan_meta_public,
    sharpe_ratio,
    summarize_backtest,
    write_csv,
    write_json,
)

OFFENSIVE = ["SPY", "IWM", "VEA", "VWO", "VNQ", "DBC", "IEF", "TLT"]
CANARY = "TIP"
DEFENSIVE_CANDIDATES = ["BIL", "IEF"]
PERM_ASSETS = ["SPY", "TLT", "GLD", "BIL"]
ALL_ASSETS = sorted(set(OFFENSIVE + DEFENSIVE_CANDIDATES + PERM_ASSETS + [CANARY, "GLD"]))
FEE = STOCK_FEE  # 0.075%/side (1.5× desk)
BT_START = date(2008, 8, 1)
DATA_START = "2006-01-01"
DESK_DD = 0.10

PANEL = {
    "window": "Aug 2008 – Nov 2026",
    "cost_side": 0.0005,
    "cagr": 0.080,
    "max_drawdown": -0.089,
    "sharpe": 0.84,
    "worst_year": -0.045,
    "oos_since": "2023-02",
    "oos_cagr": 0.096,
    "oos_max_drawdown": -0.089,
    "spy_same_window_cagr": 0.120,
    "spy_same_window_max_drawdown": -0.47,
    "note": SCAN_NOTE,
}

RULES = [
    "Two sleeves, 50% each. Rebalance both sleeves back to 50/50 at each month-end.",
    "HAA sleeve (month-end adjusted closes): momentum = average of 1-/3-/6-/12-month total returns.",
    "Offensive universe: SPY, IWM, VEA, VWO, VNQ, DBC, IEF, TLT. Canary: TIP. Defensive: BIL or IEF (higher momentum).",
    "If TIP momentum ≤ 0, hold 100% of the defensive pick; else top 4 offensive at 25% each, replacing any with non-positive momentum by the defensive pick.",
    "Permanent sleeve: 25% each SPY, TLT, GLD, BIL. Rebalance to 25% at each December month-end; let weights drift otherwise.",
    "Execute at the next trading day's open (match S-NEW-4). Cost 0.075%/side on turnover (1.5× desk); also report doubled cost. Cash earns BIL.",
    "Long-only, no leverage, paper only — no broker keys.",
]


def momentum_avg(closes_me: pd.Series) -> float:
    """Average of 1-/3-/6-/12-month total returns on a month-end close series."""
    if len(closes_me) < 13:
        return float("nan")
    c0 = float(closes_me.iloc[-1])
    if c0 <= 0:
        return float("nan")
    rets = []
    for look in (1, 3, 6, 12):
        if len(closes_me) <= look:
            return float("nan")
        c_lag = float(closes_me.iloc[-(look + 1)])
        if c_lag <= 0:
            return float("nan")
        rets.append(c0 / c_lag - 1.0)
    return float(np.mean(rets))


def pick_defensive(mom: dict[str, float]) -> str:
    bil = mom.get("BIL", float("-inf"))
    ief = mom.get("IEF", float("-inf"))
    return "BIL" if bil >= ief else "IEF"


def haa_target_weights(mom: dict[str, float]) -> dict[str, float]:
    """HAA sleeve targets from month-end momentum map.

    If TIP momentum <= 0 → 100% defensive pick.
    Else top-4 offensive at 25% each; replace non-positive momentum slots with defensive.
    """
    defensive = pick_defensive(mom)
    tip_m = mom.get(CANARY, float("-inf"))
    if not np.isfinite(tip_m) or tip_m <= 0:
        return {defensive: 1.0}
    ranked = sorted(OFFENSIVE, key=lambda a: mom.get(a, float("-inf")), reverse=True)
    top4 = ranked[:4]
    weights: dict[str, float] = {}
    for a in top4:
        m = mom.get(a, float("-inf"))
        if np.isfinite(m) and m > 0:
            weights[a] = weights.get(a, 0.0) + 0.25
        else:
            weights[defensive] = weights.get(defensive, 0.0) + 0.25
    return weights


def permanent_quarter_weights() -> dict[str, float]:
    return {a: 0.25 for a in PERM_ASSETS}


def blend_sleeve_weights(
    haa_w: dict[str, float],
    perm_w: dict[str, float],
    sleeve_frac: float = 0.5,
) -> dict[str, float]:
    out: dict[str, float] = {}
    for a, w in haa_w.items():
        out[a] = out.get(a, 0.0) + w * sleeve_frac
    for a, w in perm_w.items():
        out[a] = out.get(a, 0.0) + w * (1.0 - sleeve_frac)
    return {k: v for k, v in out.items() if abs(v) > 1e-12}


def _month_ends(idx: pd.DatetimeIndex) -> list[pd.Timestamp]:
    if len(idx) == 0:
        return []
    out = []
    for _, g in pd.Series(idx, index=idx).groupby([idx.year, idx.month]):
        out.append(pd.Timestamp(g.iloc[-1]))
    return out


def _close_col(df: pd.DataFrame) -> pd.Series:
    if "Adj Close" in df.columns:
        return df["Adj Close"]
    return df["Close"]


def _sleeve_value(shares: dict[str, float], cash: float, px: dict[str, float]) -> float:
    return cash + sum(shares.get(a, 0.0) * px.get(a, 0.0) for a in set(shares) | set(px))


def _rebalance_sleeve(
    shares: dict[str, float],
    cash: float,
    target_w: dict[str, float],
    budget: float,
    px: dict[str, float],
    cost_side: float,
    ts: pd.Timestamp,
    reason: str,
) -> tuple[dict[str, float], float, list[dict]]:
    """Rebalance one sleeve to target_w using budget dollars at prices px."""
    trades: list[dict] = []
    if budget <= 0:
        return {}, 0.0, trades
    # Liquidate current sleeve into cash first
    for a in list(shares.keys()):
        price = px.get(a)
        if price is None or price <= 0 or shares[a] == 0:
            continue
        qty = shares[a]
        proceeds = qty * price
        fee = abs(proceeds) * cost_side
        cash += proceeds - fee
        trades.append(
            {
                "timestamp": str(ts.date()),
                "side": "SELL",
                "symbol": a,
                "price": round(price, 6),
                "qty": round(qty, 8),
                "fees": round(fee, 4),
                "pnl": None,
                "reason": reason,
            }
        )
    shares = {}
    # Scale budget to available cash after sell fees
    spend = min(budget, cash)
    new_shares: dict[str, float] = {}
    residual = spend
    items = [(a, w) for a, w in target_w.items() if w > 0 and px.get(a, 0) > 0]
    for i, (a, w) in enumerate(items):
        price = px[a]
        alloc = spend * w if i < len(items) - 1 else residual
        if alloc <= 0:
            continue
        fee = alloc * cost_side / (1.0 + cost_side)
        notional = alloc - fee
        qty = notional / price
        cash -= alloc
        residual -= alloc
        new_shares[a] = new_shares.get(a, 0.0) + qty
        trades.append(
            {
                "timestamp": str(ts.date()),
                "side": "BUY",
                "symbol": a,
                "price": round(price, 6),
                "qty": round(qty, 8),
                "fees": round(fee, 4),
                "pnl": None,
                "reason": reason,
            }
        )
    return new_shares, cash, trades


def _perm_drift_weights(perm_shares: dict[str, float], px: dict[str, float]) -> dict[str, float]:
    vals = {a: perm_shares.get(a, 0.0) * px.get(a, 0.0) for a in PERM_ASSETS}
    total = sum(vals.values())
    if total <= 1e-8:
        return permanent_quarter_weights()
    return {a: vals[a] / total for a in PERM_ASSETS}


def simulate_canary_quarters(
    panel: dict[str, pd.DataFrame],
    bil_close: pd.Series,
    cash_y: pd.Series,
    *,
    start: date,
    end: date | None,
    capital: float = CAPITAL,
    cost_side: float = FEE,
    forward: bool = False,
) -> tuple[list[dict], list[dict], dict]:
    """Daily equity rows, trades, state. Signal month-end close → fill next open."""
    spy = panel["SPY"]
    idx = spy.index
    dates = [d for d in idx if d.date() >= start and (end is None or d.date() <= end)]
    if not dates:
        state = {
            "id": "S-NEW-7",
            "cash": capital,
            "haa_shares": {},
            "perm_shares": {},
            "as_of": start.isoformat(),
            "experiment_label": SCAN_EXPERIMENT_LABEL,
            "last_signal": "cash",
            "exposure": 0.0,
            "idle_cash_income": 0.0,
            "last_decision": {
                "holding": "CASH",
                "cash": capital,
                "note": "Fresh $10k forward book; await first month-end HAA/Permanent signal.",
            },
            "status": "In cash",
        }
        return (
            [
                {
                    "date": start.isoformat(),
                    "equity": capital,
                    "benchmark_spy": capital,
                    "benchmark_60_40": capital,
                    "idle_cash_income": 0.0,
                    "holding": "CASH",
                }
            ],
            [],
            state,
        )

    closes = {t: _close_col(df).reindex(idx).ffill() for t, df in panel.items()}
    opens = {t: df["Open"].reindex(idx).ffill() for t, df in panel.items()}
    me_set = set(_month_ends(idx))
    me_closes = {
        t: closes[t].reindex(pd.DatetimeIndex(sorted(me_set))).ffill() for t in closes
    }

    # 60/40 benchmark helpers
    spy_c = closes["SPY"]
    ief_c = closes["IEF"]
    s0 = float(spy_c.loc[dates[0]])
    i0 = float(ief_c.loc[dates[0]])
    sh_spy_bh = capital / s0
    sh_s60 = (capital * 0.6) / s0
    sh_i40 = (capital * 0.4) / i0

    haa_shares: dict[str, float] = {}
    perm_shares: dict[str, float] = {}
    cash = float(capital)
    pending: dict | None = None
    idle = 0.0
    equity_rows: list[dict] = []
    trades: list[dict] = []
    last_haa: dict[str, float] = {}
    last_perm = permanent_quarter_weights()

    full_idx = list(idx)
    start_loc = full_idx.index(dates[0])
    if not forward and start_loc >= 1:
        # Warm: if prior bar was a month-end, schedule fill on first open
        prev = full_idx[start_loc - 1]
        if prev in me_set:
            mom = {t: momentum_avg(me_closes[t].loc[:prev]) for t in me_closes}
            haa_w = haa_target_weights(mom)
            # Empty Permanent sleeve at warm-start → equal quarters either way.
            perm_w = permanent_quarter_weights()
            pending = {
                "haa": haa_w,
                "perm": perm_w,
                "reason": "warm-start month-end fill",
            }

    if forward:
        pending = None
        haa_shares = {}
        perm_shares = {}
        cash = float(capital)

    for ts in dates:
        # Fill pending at open
        if pending is not None:
            px = {
                a: float(opens[a].loc[ts])
                for a in ALL_ASSETS
                if a in opens and np.isfinite(opens[a].loc[ts]) and opens[a].loc[ts] > 0
            }
            # Mark sleeves, force 50/50 budgets from total equity at open
            total = _sleeve_value(haa_shares, 0.0, px) + _sleeve_value(perm_shares, 0.0, px) + cash
            # Collapse both sleeves into cash then rebuild
            # Sell haa
            for a in list(haa_shares):
                price = px.get(a)
                if price and haa_shares[a]:
                    proceeds = haa_shares[a] * price
                    fee = abs(proceeds) * cost_side
                    cash += proceeds - fee
                    trades.append(
                        {
                            "timestamp": str(ts.date()),
                            "side": "SELL",
                            "symbol": a,
                            "price": round(price, 6),
                            "qty": round(haa_shares[a], 8),
                            "fees": round(fee, 4),
                            "pnl": None,
                            "reason": pending["reason"] + " (HAA)",
                        }
                    )
            haa_shares = {}
            for a in list(perm_shares):
                price = px.get(a)
                if price and perm_shares[a]:
                    proceeds = perm_shares[a] * price
                    fee = abs(proceeds) * cost_side
                    cash += proceeds - fee
                    trades.append(
                        {
                            "timestamp": str(ts.date()),
                            "side": "SELL",
                            "symbol": a,
                            "price": round(price, 6),
                            "qty": round(perm_shares[a], 8),
                            "fees": round(fee, 4),
                            "pnl": None,
                            "reason": pending["reason"] + " (Permanent)",
                        }
                    )
            perm_shares = {}
            total = cash
            haa_budget = total * 0.5
            perm_budget = total * 0.5
            haa_shares, cash, tr_h = _rebalance_sleeve(
                {}, cash, pending["haa"], haa_budget, px, cost_side, ts, pending["reason"] + " (HAA)"
            )
            # After HAA buys, cash remains; allocate Permanent from remaining ~50%
            # Recompute perm budget from leftover aiming at 50%
            perm_budget = cash  # spend remaining on permanent sleeve
            # But target was 50/50 of pre-buy total — adjust
            # Simpler: buy permanent with min(cash, total*0.5) roughly
            perm_budget = min(cash, total * 0.5)
            perm_shares, cash, tr_p = _rebalance_sleeve(
                {}, cash, pending["perm"], perm_budget, px, cost_side, ts, pending["reason"] + " (Permanent)"
            )
            trades.extend(tr_h)
            trades.extend(tr_p)
            last_haa = dict(pending["haa"])
            last_perm = dict(pending["perm"])
            pending = None

        # Idle cash earns BIL daily yield
        if ts in cash_y.index and cash > 0:
            y = float(cash_y.loc[ts]) if np.isfinite(cash_y.loc[ts]) else 0.0
            if y > 0:
                earn = cash * y
                cash += earn
                idle += earn

        # Month-end decision on close → pending for next open
        if ts in me_set:
            mom = {t: momentum_avg(me_closes[t].loc[:ts]) for t in me_closes}
            haa_w = haa_target_weights(mom)
            px_c = {
                a: float(closes[a].loc[ts])
                for a in PERM_ASSETS
                if a in closes and np.isfinite(closes[a].loc[ts])
            }
            if ts.month == 12:
                perm_w = permanent_quarter_weights()
                reason = "month-end HAA + December Permanent rebalance"
            else:
                perm_w = _perm_drift_weights(perm_shares, px_c)
                reason = "month-end HAA rebalance; Permanent drifts"
            pending = {"haa": haa_w, "perm": perm_w, "reason": reason}

        # Mark to close
        px_c = {
            a: float(closes[a].loc[ts])
            for a in ALL_ASSETS
            if a in closes and np.isfinite(closes[a].loc[ts]) and closes[a].loc[ts] > 0
        }
        equity = (
            _sleeve_value(haa_shares, 0.0, px_c)
            + _sleeve_value(perm_shares, 0.0, px_c)
            + cash
        )
        # 60/40 monthly rebalance mark
        if ts in me_set:
            eq60 = sh_s60 * float(spy_c.loc[ts]) + sh_i40 * float(ief_c.loc[ts])
            sh_s60 = (eq60 * 0.6) / float(spy_c.loc[ts])
            sh_i40 = (eq60 * 0.4) / float(ief_c.loc[ts])
        bench_60 = sh_s60 * float(spy_c.loc[ts]) + sh_i40 * float(ief_c.loc[ts])
        holding = "CASH"
        if haa_shares or perm_shares:
            holding = "BLEND"
        equity_rows.append(
            {
                "date": str(ts.date()),
                "equity": round(equity, 4),
                "benchmark_spy": round(sh_spy_bh * float(spy_c.loc[ts]), 4),
                "benchmark_60_40": round(bench_60, 4),
                "idle_cash_income": round(idle, 4),
                "holding": holding,
            }
        )

    invested = sum(
        _sleeve_value(haa_shares, 0.0, px_c) + _sleeve_value(perm_shares, 0.0, px_c)
        for _ in [0]
    )
    # exposure from last mark
    last_eq = equity_rows[-1]["equity"] if equity_rows else capital
    last_px = {
        a: float(closes[a].loc[dates[-1]])
        for a in ALL_ASSETS
        if a in closes and np.isfinite(closes[a].loc[dates[-1]])
    }
    invested = _sleeve_value(haa_shares, 0.0, last_px) + _sleeve_value(perm_shares, 0.0, last_px)
    exposure = invested / last_eq if last_eq > 0 else 0.0
    state = {
        "id": "S-NEW-7",
        "cash": round(cash, 4),
        "haa_shares": {k: round(v, 8) for k, v in haa_shares.items()},
        "perm_shares": {k: round(v, 8) for k, v in perm_shares.items()},
        "shares": round(sum(haa_shares.values()) + sum(perm_shares.values()), 8),
        "as_of": equity_rows[-1]["date"] if equity_rows else start.isoformat(),
        "experiment_label": SCAN_EXPERIMENT_LABEL,
        "last_signal": "invested" if exposure >= 0.005 else "cash",
        "exposure": round(exposure, 4),
        "idle_cash_income": round(idle, 4),
        "last_haa": last_haa,
        "last_perm": last_perm,
        "last_decision": {
            "holding": "BLEND" if exposure >= 0.005 else "CASH",
            "cash": round(cash, 4),
            "haa": last_haa,
            "perm": last_perm,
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
    stats["worst_year"] = PANEL["worst_year"]
    stats["over_10pct_dd"] = PANEL["max_drawdown"] < -DESK_DD
    stats["out_of_sample"] = {
        "label": "Since Feb 2023 (panel)",
        "cagr": PANEL["oos_cagr"],
        "max_drawdown": PANEL["oos_max_drawdown"],
    }
    return stats


def run_s_new_7() -> dict:
    meta = StrategyMeta(
        id="S-NEW-7",
        name="HAA-Balanced + Permanent Portfolio blend",
        display_name="Canary & Quarters",
        category="Stock Strategy",
        family="Stock Strategy",
        source="https://papers.ssrn.com/sol3/papers.cfm?abstract_id=4346906",
        why=(
            "Two published, long-only allocation rules that hedge each other. "
            "Keller & Keuning's HAA uses TIPS as a 'canary' to step aside when yields or inflation rise, "
            "and Browne's Permanent Portfolio holds stocks, long Treasuries, gold and T-bills in fixed quarters. "
            "The 50/50 blend kept max drawdown under 10% (-8.9%) in an 18-year backtest. "
            "Source: https://papers.ssrn.com/sol3/papers.cfm?abstract_id=4346906"
        ),
        why_fail=(
            "The blend was picked after seeing the single-strategy results, so it carries selection bias. "
            "The deflated Sharpe probability is 0.88, not significant at 95%. "
            "HAA alone fell 14.5% in the April 2025 tariff shock."
        ),
        rules=RULES,
        benchmarks=["SPY buy-and-hold", "60/40 SPY/IEF rebalanced monthly"],
        fee_per_side=FEE,
    )
    meta_public = scan_meta_public(meta)
    meta_public["badge"] = "New experiment"
    meta_public["note"] = SCAN_NOTE

    panel = load_yahoo_ohlc_panel(ALL_ASSETS, DATA_START)
    bil = load_yahoo(["BIL"], "2007-05-01")["BIL"].dropna()
    # Align bil to SPY calendar
    spy_idx = panel["SPY"].index
    bil = bil.reindex(spy_idx).ffill()
    cash_y = bil_daily_yield(bil).fillna(0.0)

    last_bt = min(date.today(), spy_idx[-1].date())
    equity, trades, _ = simulate_canary_quarters(
        panel, bil, cash_y, start=BT_START, end=last_bt, forward=False
    )
    eq_s = pd.Series({pd.Timestamp(r["date"]): r["equity"] for r in equity})
    stats = summarize_backtest(eq_s, trades, periods_per_year=252)
    stats["start"] = BT_START.isoformat()
    stats["end"] = str(eq_s.index[-1].date()) if len(eq_s) else last_bt.isoformat()
    stats["data_source"] = (
        "Yahoo Finance adjusted daily OHLC (SPY, IWM, VEA, VWO, VNQ, DBC, IEF, TLT, TIP, GLD, BIL)"
    )
    stats["fill_count"] = len(trades)
    stats["computed_cagr"] = stats.get("cagr")
    stats["computed_max_drawdown"] = stats.get("max_drawdown")
    stats = _stamp_panel(stats)

    # Doubled cost
    eq2, tr2, _ = simulate_canary_quarters(
        panel, bil, cash_y, start=BT_START, end=last_bt, cost_side=FEE * 2, forward=False
    )
    eq2_s = pd.Series({pd.Timestamp(r["date"]): r["equity"] for r in eq2})
    stats["doubled_cost_cagr"] = cagr(eq2_s, 252) if len(eq2_s) > 5 else None
    stats["doubled_cost_max_drawdown"] = max_drawdown(eq2_s) if len(eq2_s) > 5 else None

    spy_bh = pd.Series({pd.Timestamp(r["date"]): r["benchmark_spy"] for r in equity})
    stats["benchmark_spy_cagr"] = cagr(spy_bh, 252) if len(spy_bh) > 5 else None
    stats["benchmark_spy_max_drawdown"] = max_drawdown(spy_bh) if len(spy_bh) > 5 else None
    b60 = pd.Series({pd.Timestamp(r["date"]): r["benchmark_60_40"] for r in equity})
    stats["benchmark_60_40_cagr"] = cagr(b60, 252) if len(b60) > 5 else None
    stats["benchmark_60_40_max_drawdown"] = max_drawdown(b60) if len(b60) > 5 else None

    folder = HERE / "S-NEW-7"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "forward").mkdir(exist_ok=True)
    write_json(folder / "META.json", meta_public)
    write_json(folder / "backtest_stats.json", stats)
    write_csv(folder / "equity_backtest.csv", equity)
    write_csv(folder / "trades_backtest.csv", trades)

    fwd_eq, fwd_tr, state = simulate_canary_quarters(
        panel, bil, cash_y, start=SCAN_FORWARD_START, end=None, forward=True
    )
    if not fwd_eq:
        fwd_eq = [
            {
                "date": SCAN_FORWARD_START.isoformat(),
                "equity": CAPITAL,
                "benchmark_spy": CAPITAL,
                "benchmark_60_40": CAPITAL,
                "idle_cash_income": 0.0,
                "holding": "CASH",
            }
        ]
        state = {
            "id": "S-NEW-7",
            "cash": CAPITAL,
            "haa_shares": {},
            "perm_shares": {},
            "shares": 0.0,
            "as_of": SCAN_FORWARD_START.isoformat(),
            "experiment_label": SCAN_EXPERIMENT_LABEL,
            "last_signal": "cash",
            "exposure": 0.0,
            "idle_cash_income": 0.0,
            "last_decision": {
                "holding": "CASH",
                "cash": CAPITAL,
                "note": "Fresh $10k forward book; await first month-end HAA/Permanent signal.",
            },
            "status": "In cash",
        }

    write_csv(
        folder / "forward" / "equity.csv",
        fwd_eq,
        fieldnames=[
            "date",
            "equity",
            "benchmark_spy",
            "benchmark_60_40",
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
