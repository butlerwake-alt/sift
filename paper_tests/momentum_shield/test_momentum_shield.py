#!/usr/bin/env python3
"""Momentum Shield V1 checks. Paper only. Uses frozen rules and saved artifacts."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(HERE))

from engine import (  # noqa: E402
    FOLDER,
    FROZEN,
    Params,
    assert_frozen_hash,
    rank_month,
    target_weights,
)

PASS = 0


def check(cond: bool, msg: str) -> None:
    global PASS
    if not cond:
        raise AssertionError(msg)
    PASS += 1
    print("ok", msg)


def test_hash_and_frozen_defaults() -> None:
    digest = assert_frozen_hash()
    check(len(digest) == 64, "preregistration hash is sha256")
    check(FROZEN.lookback_short == 6 and FROZEN.lookback_long == 12, "frozen 6/12 lookbacks")
    check(FROZEN.sma_months == 10, "frozen 10-month SMA")
    check(FROZEN.max_names == 3 and FROZEN.asset_cap == 0.30 and FROZEN.btc_cap == 0.10, "frozen caps")
    check(FROZEN.shield_dd == 0.05 and FROZEN.halt_dd == 0.10, "frozen drawdown limits")
    check(FROZEN.etf_fee == 0.00075 and FROZEN.btc_fee == 0.00375, "frozen costs")


def test_rank_and_caps() -> None:
    idx = pd.date_range("2014-01-31", periods=14, freq="ME")
    # Build a panel where QQQ and SPY trend up, GLD/VEA/BTC do not all qualify.
    data = {
        "QQQ": [100 + i for i in range(14)],
        "SPY": [100 + 0.5 * i for i in range(14)],
        "GLD": [100 - i for i in range(14)],
        "VEA": [100.0] * 14,
        "BTC-USD": [100 + 2 * i for i in range(14)],
    }
    closes = pd.DataFrame(data, index=idx)
    decision = rank_month(closes, 13, FROZEN)
    check(decision["ready"], "rank window is ready")
    check("GLD" not in decision["selected"], "negative trend does not qualify")
    check(len(decision["selected"]) <= 3, "at most three names")
    weights = target_weights(["QQQ", "SPY", "BTC-USD"], FROZEN, False)
    check(weights["QQQ"] <= 0.30 + 1e-12 and weights["SPY"] <= 0.30 + 1e-12, "30% asset cap")
    check(weights["BTC-USD"] <= 0.10 + 1e-12, "10% bitcoin cap")
    check(abs(sum(weights.values()) - 1.0) < 1e-12, "weights sum to 1 with defensive remainder")
    shielded = target_weights(["QQQ", "SPY", "BTC-USD"], FROZEN, True)
    check(abs(shielded["QQQ"] - weights["QQQ"] * 0.5) < 1e-12, "shield halves risk weights")
    empty = target_weights([], FROZEN, False)
    check(empty["DEFENSIVE"] == 1.0, "no qualifier means full defensive allocation")


def test_artifacts_and_no_lookahead() -> None:
    check((FOLDER / "META.json").exists(), "META exists")
    check((FOLDER / "backtest_stats.json").exists(), "backtest stats exist")
    check((FOLDER / "equity_backtest.csv").exists(), "backtest equity exists")
    check((FOLDER / "trades_backtest.csv").exists(), "backtest trades exist")
    meta = json.loads((FOLDER / "META.json").read_text())
    stats = json.loads((FOLDER / "backtest_stats.json").read_text())
    check(meta["id"] == "MSH-V1", "strategy id")
    check(meta["badge"] == "Experimental", "experimental label")
    check(meta["copy_trading_enabled"] is False, "copy trading disabled")
    check(meta["forward_start"] == "2026-12-23", "frozen forward start")
    check(stats["preregistration_sha256"] == assert_frozen_hash(), "stats hash matches preregistration")
    check(stats["cagr"] is not None and stats["ending"] is not None, "backtest metrics recorded")
    check(stats["live_sgov"] is not None and "proxy" in stats["live_sgov"], "live-instrument test recorded")
    check(stats["primary"]["proxy"] is True, "primary window labeled as proxy where BIL is spliced")
    trades = pd.read_csv(FOLDER / "trades_backtest.csv")
    check(len(trades) == stats["trades"], "trade count matches stats")
    for reason in trades["reason"].astype(str):
        if "month-end rebalance from " in reason:
            signal = reason.split("month-end rebalance from ")[1].split(" ")[0]
            # fill dates are checked pairwise below
            check(len(signal) == 10, "month-end signal date present")
            break
    for row in trades.itertuples():
        reason = str(row.reason)
        fill = str(row.timestamp)[:10]
        if "from " in reason and "signal" in reason:
            signal = reason.split("from ")[1][:10]
            check(fill > signal, f"fill {fill} is after signal {signal}")
        if "drawdown on " in reason:
            signal = reason.split("drawdown on ")[1][:10]
            check(fill > signal, f"drawdown fill {fill} is after trigger {signal}")
    # Caps: no recorded buy should be required here; weights are unit-tested.
    research = json.loads((FOLDER / "research.json").read_text())
    frozen_cells = [c for c in research["sensitivity"] if c.get("frozen_default")]
    check(frozen_cells, "sensitivity keeps frozen default cells")
    check(all(abs(c["cagr"] - stats["cagr"]) < 1e-12 for c in frozen_cells), "frozen default was not replaced")
    fwd_state = FOLDER / "forward" / "state.json"
    check(fwd_state.exists(), "forward state exists")
    state = json.loads(fwd_state.read_text())
    check(state["forward_start"] == "2026-12-23", "forward start preserved")
    check(float(state["starting_capital"]) == 10000, "forward book starts at 10000")
    check(state.get("copy_trading_enabled") is False, "forward copy trading disabled")


def main() -> int:
    test_hash_and_frozen_defaults()
    test_rank_and_caps()
    if (FOLDER / "backtest_stats.json").exists() and (FOLDER / "forward" / "state.json").exists():
        test_artifacts_and_no_lookahead()
    else:
        print("artifacts not written yet; skipped artifact checks")
    print(f"{PASS} checks passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
