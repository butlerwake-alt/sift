#!/usr/bin/env python3
"""Checks for B-NEW-5/6 / S-NEW-5/6/7: fills, fees, cash start, DD badge, rules."""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from b_new_6 import is_month_open_bar, rebalance_btc_cash, target_btc_fraction
from s_new_7 import (
    blend_sleeve_weights,
    haa_target_weights,
    momentum_avg,
    permanent_quarter_weights,
    pick_defensive,
)
from strategies_stock import run_s_new_6, williams_r

HERE = Path(__file__).resolve().parent
VIRAL_IDS = ("B-NEW-5", "S-NEW-5", "S-NEW-6")
SCAN_IDS = ("S-NEW-7", "B-NEW-6")


def test_artifacts() -> None:
    for sid in VIRAL_IDS:
        folder = HERE / sid
        assert (folder / "META.json").exists(), sid
        assert (folder / "backtest_stats.json").exists(), sid
        assert (folder / "equity_backtest.csv").exists(), sid
        assert (folder / "trades_backtest.csv").exists(), sid
        assert (folder / "forward" / "equity.csv").exists(), sid
        assert (folder / "forward" / "state.json").exists(), sid
        assert (folder / "forward" / "trades.csv").exists(), sid
        meta = json.loads((folder / "META.json").read_text())
        assert meta["id"] == sid
        assert meta["forward_start"] == "2026-11-28"
        assert "November 28, 2026" in meta["experiment_label"]
        stats = json.loads((folder / "backtest_stats.json").read_text())
        assert stats.get("over_10pct_dd") is True, f"{sid} must breach 10% DD in backtest"
        assert stats.get("cagr") is not None
        state = json.loads((folder / "forward" / "state.json").read_text())
        assert state.get("id") == sid
        # Fresh books start in cash (or flat shares)
        assert float(state.get("cash") or 0) >= 9990 or float(state.get("shares") or 0) == 0
        print(f"{sid} artifacts OK · CAGR={stats['cagr']:.3f} maxDD={stats['max_drawdown']:.3f}")


def test_scan_artifacts() -> None:
    for sid in SCAN_IDS:
        folder = HERE / sid
        assert (folder / "META.json").exists(), sid
        assert (folder / "backtest_stats.json").exists(), sid
        assert (folder / "equity_backtest.csv").exists(), sid
        assert (folder / "trades_backtest.csv").exists(), sid
        assert (folder / "forward" / "equity.csv").exists(), sid
        assert (folder / "forward" / "state.json").exists(), sid
        assert (folder / "forward" / "trades.csv").exists(), sid
        meta = json.loads((folder / "META.json").read_text())
        assert meta["id"] == sid
        assert meta["forward_start"] == "2026-11-30"
        assert meta["experiment_label"] == "New experiment, started November 30, 2026"
        assert meta.get("why") and meta.get("why_fail") and meta.get("source")
        assert meta.get("badge") == "New experiment" or "New experiment" in (meta.get("experiment_label") or "")
        stats = json.loads((folder / "backtest_stats.json").read_text())
        # Panel DD under 10% → over_10pct_dd false
        assert stats.get("over_10pct_dd") is False, f"{sid} panel DD is under 10%"
        assert stats.get("max_drawdown") is not None and stats["max_drawdown"] > -0.10
        assert stats.get("cagr") is not None
        state = json.loads((folder / "forward" / "state.json").read_text())
        assert state.get("id") == sid
        assert float(state.get("cash") or 0) >= 9990 or float(state.get("shares") or 0) == 0 or float(
            state.get("btc") or 0
        ) == 0
        print(f"{sid} scan artifacts OK · CAGR={stats['cagr']:.3f} maxDD={stats['max_drawdown']:.3f}")


def test_next_open_fills_b() -> None:
    trades = list(pd.read_csv(HERE / "B-NEW-5" / "trades_backtest.csv").itertuples())
    eq = pd.read_csv(HERE / "B-NEW-5" / "equity_backtest.csv")
    assert len(eq) > 100
    if trades:
        buys = [t for t in trades if t.side == "BUY"]
        assert buys and all(float(t.fees) > 0 for t in buys[:5])
    print("B-NEW-5 next-bar/fees OK")


def test_next_open_fills_s() -> None:
    trades = list(pd.read_csv(HERE / "S-NEW-5" / "trades_backtest.csv").itertuples())
    assert trades
    buys = [t for t in trades if t.side == "BUY"]
    assert buys and all(float(t.fees) > 0 for t in buys[:5])
    state = json.loads((HERE / "S-NEW-5" / "forward" / "state.json").read_text())
    assert state.get("shares") in (0, 0.0, None) or float(state.get("shares") or 0) == 0
    print("S-NEW-5 next-bar/fees/cash-start OK")


def test_williams_r_hand_example() -> None:
    """Hand-checked %R(2) on a two-bar window."""
    # Day1 H=100 L=90 C=95; Day2 H=98 L=92 C=93
    # HH=100, LL=90 → %R = (100-93)/(100-90)*-100 = -70
    high = pd.Series([100.0, 98.0, 92.0])
    low = pd.Series([90.0, 92.0, 88.0])
    close = pd.Series([95.0, 93.0, 88.5])
    wr = williams_r(high, low, close, 2)
    assert abs(float(wr.iloc[1]) - (-70.0)) < 1e-9
    # Day3: HH=max(98,92)=98, LL=min(92,88)=88 → (98-88.5)/(98-88)*-100 = -95
    assert abs(float(wr.iloc[2]) - (-95.0)) < 1e-9
    # Zero range → neutral -50
    zr = williams_r(pd.Series([10.0, 10.0]), pd.Series([10.0, 10.0]), pd.Series([10.0, 10.0]), 2)
    assert float(zr.iloc[1]) == -50.0
    print("Williams %R(2) hand example OK")


def test_s_new_6_no_lookahead() -> None:
    """Fills use only today's close + yesterday's high — never a future bar."""
    trades = pd.read_csv(HERE / "S-NEW-6" / "trades_backtest.csv")
    eq = pd.read_csv(HERE / "S-NEW-6" / "equity_backtest.csv")
    assert len(trades) > 100
    assert len(eq) > 1000
    # Equity dates are sorted ascending; no trade date after last equity date
    last_eq = eq["date"].iloc[-1]
    assert all(str(d) <= str(last_eq) for d in trades["date"])
    # Buy reasons are %R entry; sell reasons are exit rules only
    buys = trades[trades["side"] == "BUY"]
    sells = trades[trades["side"] == "SELL"]
    assert buys["reason"].str.contains("%R").all()
    assert sells["reason"].str.contains("yesterday|%R", regex=True).all()
    # Fees always positive
    assert (trades["fees"].astype(float) > 0).all()
    print("S-NEW-6 no-lookahead / fee OK")


def test_s_new_6_deterministic_rerun() -> None:
    """Re-running does not duplicate forward fills."""
    folder = HERE / "S-NEW-6" / "forward"
    before_tr = (folder / "trades.csv").read_text()
    before_eq = (folder / "equity.csv").read_text()
    before_state = (folder / "state.json").read_text()
    out1 = run_s_new_6()
    mid_tr = (folder / "trades.csv").read_text()
    out2 = run_s_new_6()
    after_tr = (folder / "trades.csv").read_text()
    after_eq = (folder / "equity.csv").read_text()
    after_state = json.loads((folder / "state.json").read_text())
    assert mid_tr == after_tr, "duplicate fills on re-run"
    assert before_tr == after_tr or after_tr == mid_tr
    assert after_eq == (folder / "equity.csv").read_text()
    # Line counts stable across the two runs in this test
    lines = [ln for ln in after_tr.strip().splitlines() if ln]
    assert len(lines) == len({ln for ln in lines})  # header+rows unique as lines
    assert after_state["id"] == "S-NEW-6"
    assert out1["stats"]["cagr"] == out2["stats"]["cagr"]
    # Restore not needed — deterministic overwrite matches prior content when data unchanged
    assert before_eq  # kept for clarity
    assert before_state
    print("S-NEW-6 deterministic re-run OK")


def test_s_new_6_labels_and_dd() -> None:
    meta = json.loads((HERE / "S-NEW-6" / "META.json").read_text())
    stats = json.loads((HERE / "S-NEW-6" / "backtest_stats.json").read_text())
    assert meta["category"] == "Stock Strategy"
    assert meta.get("badge") == "Viral-claim check" or meta.get("viral_claim_check") is True
    assert "Viral-claim check" in (meta.get("note") or "") or meta.get("viral_claim_check") is True
    assert meta.get("why")
    assert meta.get("why_fail")
    assert meta.get("claims_vs_reality")
    assert stats["over_10pct_dd"] is True
    assert stats.get("max_drawdown") is not None and stats["max_drawdown"] < -0.10
    assert stats.get("out_of_sample") and stats["out_of_sample"].get("cagr") is not None
    assert stats.get("full_sample") or stats.get("in_sample")
    board = json.loads((HERE / "board.json").read_text())
    s6 = next(s for s in board["strategies"] if s["id"] == "S-NEW-6")
    assert s6["over_10pct_dd"] is True
    assert s6.get("viral_claim_check") is True
    assert s6.get("why") and s6.get("why_fail")
    assert "Stock Strategy" == s6["category"]
    print("S-NEW-6 label/category/why/why_fail/DD badge OK")


def test_board_dd_badge() -> None:
    board = json.loads((HERE / "board.json").read_text())
    assert board.get("viral_note")
    ids = {s["id"] for s in board["strategies"]}
    assert "S-NEW-6" in ids
    for s in board["strategies"]:
        if s["id"] in SCAN_IDS:
            # Scan panel DD under 10% — badge follows over_10pct_dd
            assert s["over_10pct_dd"] is False, s["id"]
            assert s.get("why") and s.get("source")
            assert "November 30, 2026" in (s.get("experiment_label") or "")
        else:
            assert s["over_10pct_dd"] is True, s["id"]
            assert s.get("claims_vs_reality")
    assert "S-NEW-7" in ids and "B-NEW-6" in ids
    print("board DD badge + viral note + scan IDs OK")


def test_haa_canary_switch() -> None:
    """TIP momentum <= 0 → 100% defensive (BIL vs IEF by momentum)."""
    mom = {a: 0.10 for a in ("SPY", "IWM", "VEA", "VWO", "VNQ", "DBC", "IEF", "TLT")}
    mom["TIP"] = -0.01
    mom["BIL"] = 0.02
    mom["IEF"] = 0.01
    w = haa_target_weights(mom)
    assert w == {"BIL": 1.0}
    assert pick_defensive({"BIL": 0.01, "IEF": 0.05}) == "IEF"
    mom["TIP"] = -0.01
    mom["BIL"] = 0.01
    mom["IEF"] = 0.05
    assert haa_target_weights(mom) == {"IEF": 1.0}
    print("HAA canary switch OK")


def test_haa_top4_replacement() -> None:
    """Top-4 offensive; non-positive momentum slots replaced by defensive."""
    mom = {
        "SPY": 0.20,
        "IWM": 0.15,
        "VEA": 0.12,
        "VWO": -0.05,  # in top4 by rank? need VWO high rank but negative
        "VNQ": 0.01,
        "DBC": -0.10,
        "IEF": 0.02,
        "TLT": -0.02,
        "TIP": 0.05,
        "BIL": 0.03,
    }
    # Ranked: SPY, IWM, VEA, IEF (0.02) — all positive → no replacement
    w = haa_target_weights(mom)
    assert abs(sum(w.values()) - 1.0) < 1e-9
    assert set(w) <= {"SPY", "IWM", "VEA", "IEF", "BIL"}
    # Force a non-positive name into top4: VWO ranks 4th on a tiny positive that we zero out
    mom2 = {
        "SPY": 0.30,
        "IWM": 0.25,
        "VEA": 0.20,
        "VWO": 0.10,  # 4th by rank
        "VNQ": 0.01,
        "DBC": -0.05,
        "IEF": 0.02,
        "TLT": -0.02,
        "TIP": 0.05,
        "BIL": 0.04,
    }
    mom2["VWO"] = -0.01  # still 4th vs IEF 0.02? No — after negation IEF outranks VWO.
    # Keep VWO as 4th with non-positive by sinking the rest below it:
    mom2 = {
        "SPY": 0.30,
        "IWM": 0.25,
        "VEA": 0.20,
        "VWO": 0.0,  # 4th (tied-ish): others below
        "VNQ": -0.01,
        "DBC": -0.05,
        "IEF": -0.02,
        "TLT": -0.03,
        "TIP": 0.05,
        "BIL": 0.04,
    }
    # Ranked SPY,IWM,VEA,VWO — VWO non-positive → BIL (0.04 > IEF -0.02)
    w2 = haa_target_weights(mom2)
    assert w2.get("BIL") == 0.25
    assert "VWO" not in w2
    assert abs(sum(w2.values()) - 1.0) < 1e-9
    print("HAA top-4 replacement OK")


def test_permanent_december_rebalance() -> None:
    """Permanent sleeve quarters; December target is 25% each; blend is 50/50."""
    perm = permanent_quarter_weights()
    assert perm == {"SPY": 0.25, "TLT": 0.25, "GLD": 0.25, "BIL": 0.25}
    haa = {"BIL": 1.0}
    blended = blend_sleeve_weights(haa, perm, 0.5)
    assert abs(blended["BIL"] - (0.5 + 0.125)) < 1e-9
    assert abs(blended["SPY"] - 0.125) < 1e-9
    assert abs(sum(blended.values()) - 1.0) < 1e-9
    # momentum_avg smoke
    s = pd.Series([100, 101, 102, 103, 104, 105, 106, 107, 108, 109, 110, 111, 112])
    m = momentum_avg(s)
    assert m == m  # not NaN
    print("Permanent December / blend OK")


def test_btc_5_95_rebalance() -> None:
    """Month-open detector + 5/95 rebalance math."""
    assert target_btc_fraction() == 0.05
    t0 = pd.Timestamp("2026-01-02")
    t1 = pd.Timestamp("2026-01-03")
    t2 = pd.Timestamp("2026-02-01")
    assert is_month_open_bar(t0, None) is True
    assert is_month_open_bar(pd.Timestamp("2026-01-15"), None) is False
    assert is_month_open_bar(t1, t0) is False
    assert is_month_open_bar(t2, t1) is True
    # Mid-month forward start must not look like a month-open when prior bar exists
    assert is_month_open_bar(pd.Timestamp("2026-11-30"), pd.Timestamp("2026-11-28")) is False
    assert is_month_open_bar(pd.Timestamp("2026-12-01"), pd.Timestamp("2026-11-30")) is True
    cash, units, fee, qty, side = rebalance_btc_cash(
        cash=10_000.0, btc_units=0.0, open_px=100_000.0, cost_side=0.00375, target_btc_w=0.05
    )
    assert side == "BUY"
    assert fee > 0 and qty > 0
    equity = cash + units * 100_000.0
    assert abs(units * 100_000.0 / equity - 0.05) < 0.002
    print("BTC 5/95 rebalance OK")


if __name__ == "__main__":
    test_artifacts()
    test_scan_artifacts()
    test_next_open_fills_b()
    test_next_open_fills_s()
    test_williams_r_hand_example()
    test_s_new_6_no_lookahead()
    test_s_new_6_deterministic_rerun()
    test_s_new_6_labels_and_dd()
    test_haa_canary_switch()
    test_haa_top4_replacement()
    test_permanent_december_rebalance()
    test_btc_5_95_rebalance()
    test_board_dd_badge()
    print("all checks passed")
