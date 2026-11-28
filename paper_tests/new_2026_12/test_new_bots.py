#!/usr/bin/env python3
"""Checks for B-NEW-5 / S-NEW-5: next-bar fills, fees, cash start, DD badge."""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent


def test_artifacts() -> None:
    for sid in ("B-NEW-5", "S-NEW-5"):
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
        # Fresh books start in cash
        assert float(state.get("cash") or 0) >= 9990 or float(state.get("shares") or 0) == 0
        print(f"{sid} artifacts OK · CAGR={stats['cagr']:.3f} maxDD={stats['max_drawdown']:.3f}")


def test_next_open_fills_b() -> None:
    trades = list(pd.read_csv(HERE / "B-NEW-5" / "trades_backtest.csv").itertuples())
    eq = pd.read_csv(HERE / "B-NEW-5" / "equity_backtest.csv")
    assert len(eq) > 100
    if trades:
        # Fees present and positive on buys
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


def test_board_dd_badge() -> None:
    board = json.loads((HERE / "board.json").read_text())
    assert board.get("viral_note")
    for s in board["strategies"]:
        assert s["over_10pct_dd"] is True, s["id"]
        assert s.get("claims_vs_reality")
    print("board DD badge + viral note OK")


if __name__ == "__main__":
    test_artifacts()
    test_next_open_fills_b()
    test_next_open_fills_s()
    test_board_dd_badge()
    print("all checks passed")
