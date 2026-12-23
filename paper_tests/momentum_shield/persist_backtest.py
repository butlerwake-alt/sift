#!/usr/bin/env python3
"""Write Momentum Shield V1 historical artifacts once. Refuses to overwrite."""
from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from engine import (  # noqa: E402
    DISPLAY_NAME,
    EXPERIMENT_LABEL,
    FOLDER,
    FORWARD_START,
    FROZEN,
    SOURCES,
    STRATEGY_ID,
    assert_frozen_hash,
    run_research,
    write_csv,
    write_json,
)


def main() -> int:
    digest = assert_frozen_hash()
    marker = FOLDER / "backtest_stats.json"
    if marker.exists():
        print(f"{marker} already exists; historical backtest is frozen.")
        return 0
    research = run_research()
    primary = research["_primary_result"]
    spy = research["_spy"]
    qqq = research["_qqq"]
    FOLDER.mkdir(parents=True, exist_ok=True)

    equity_rows = []
    for day, equity in primary["equity"].items():
        equity_rows.append(
            {
                "date": str(day.date()),
                "equity": round(float(equity), 4),
                "benchmark_spy": round(float(spy.loc[day]), 4),
                "benchmark_qqq": round(float(qqq.loc[day]), 4),
            }
        )
    write_csv(FOLDER / "equity_backtest.csv", equity_rows)
    write_csv(
        FOLDER / "trades_backtest.csv",
        primary["trades"],
        fieldnames=["timestamp", "side", "symbol", "price", "qty", "fees", "pnl", "reason"],
    )

    public = {k: v for k, v in research.items() if not k.startswith("_")}
    stats = {
        "id": STRATEGY_ID,
        "label": "Historical backtest, not forward results",
        "preregistration_sha256": digest,
        "cagr": public["primary"]["cagr"],
        "total_return": public["primary"]["total_return"],
        "max_drawdown": public["primary"]["max_drawdown"],
        "sharpe": public["primary"]["sharpe"],
        "worst_year": public["primary"]["worst_year"],
        "worst_year_return": public["primary"]["worst_year_return"],
        "ending": public["primary"]["ending"],
        "trades": public["primary"]["trades"],
        "fees_paid": public["primary"]["fees_paid"],
        "start": public["primary"]["start"],
        "end": public["primary"]["end"],
        "over_10pct_dd": public["primary"]["over_10pct_dd"],
        "halted": public["primary"]["halted"],
        "proxy": True,
        "data_source": "Yahoo Finance adjusted daily OHLC (auto_adjust). BTC-USD is the Bitcoin series. BIL is the defensive proxy before SGOV exists.",
        "benchmark_spy": public["primary"]["benchmark_spy"],
        "benchmark_qqq": public["primary"]["benchmark_qqq"],
        "in_sample": public["in_sample"],
        "out_of_sample_continuous": public["out_of_sample_continuous"],
        "out_of_sample_fresh_start": public["out_of_sample_fresh_start"],
        "live_sgov": public["live_sgov"],
        "walk_forward_years": public["walk_forward_years"],
        "primary": public["primary"],
    }
    write_json(FOLDER / "backtest_stats.json", stats)
    write_json(FOLDER / "research.json", public)
    write_json(FOLDER / "sensitivity.json", public["sensitivity"])

    meta = {
        "id": STRATEGY_ID,
        "name": DISPLAY_NAME,
        "display_name": DISPLAY_NAME,
        "category": "Stock Strategy",
        "family": "Stock Strategy",
        "experiment_label": EXPERIMENT_LABEL,
        "badge": "Experimental",
        "forward_start": FORWARD_START.isoformat(),
        "capital": 10000,
        "source": SOURCES[0]["url"],
        "sources": SOURCES,
        "why": (
            "Published trend and dual-momentum rules are simple enough to freeze: "
            "Faber’s 10-month average, Antonacci’s absolute-plus-relative momentum, "
            "and AQR’s long-horizon trend filter. This paper book tests that combination "
            "with fixed caps and drawdown shields, without searching for a better historical fit."
        ),
        "why_fail": (
            "Monthly trend rules lag sharp reversals. The 10% halt can fire after a close "
            "and fill at the next open, so realized loss can exceed 10%. Bitcoin history "
            "before 2015 is short, and BIL is a proxy for SGOV before 2020. A halt pauses "
            "the book; later market gains are not captured."
        ),
        "rules": [
            "Paper only. $10,000 starting capital. No leverage, no exchange keys, no real orders.",
            "Universe: QQQ, SPY, GLD, VEA, BTC. Unused capital goes to SGOV, or BIL before SGOV exists in historical tests.",
            "Each month-end, rank risk assets by the equal-weight average of 6-month and 12-month total returns.",
            "An asset qualifies only if both returns are positive and its month-end price is above its 10-month simple moving average.",
            "Hold up to three qualifying assets. Maximum 30% per asset and 10% in Bitcoin. Remainder in SGOV or cash.",
            "At a 5% peak-to-trough drawdown, cut risk exposure by 50% at the next executable prices. At a 10% drawdown, sell risk assets and pause.",
            "Signals use completed month-end closes. Fills use the next available open. Costs: 0.075% per ETF side and 0.375% per Bitcoin side, including slippage.",
            "Copy trading stays disabled until the forward book meets the qualification rules.",
        ],
        "benchmarks": ["SPY buy-and-hold with dividends", "QQQ buy-and-hold with dividends"],
        "fee_per_side": FROZEN.etf_fee,
        "btc_fee_per_side": FROZEN.btc_fee,
        "copy_trading_enabled": False,
        "viral_prompt_check": False,
        "viral_claim_check": False,
        "note": "Experimental paper strategy. Historical results are not forward performance. Not financial advice.",
    }
    write_json(FOLDER / "META.json", meta)
    print(json.dumps({
        "primary_ending": stats["ending"],
        "primary_cagr": stats["cagr"],
        "primary_dd": stats["max_drawdown"],
        "halted": stats["halted"],
        "fresh_oos": None if not stats["out_of_sample_fresh_start"] else {
            "ending": stats["out_of_sample_fresh_start"]["ending"],
            "cagr": stats["out_of_sample_fresh_start"]["cagr"],
            "dd": stats["out_of_sample_fresh_start"]["max_drawdown"],
            "halted": stats["out_of_sample_fresh_start"]["halted"],
        },
        "live": None if not stats["live_sgov"] else {
            "ending": stats["live_sgov"]["ending"],
            "cagr": stats["live_sgov"]["cagr"],
            "dd": stats["live_sgov"]["max_drawdown"],
            "halted": stats["live_sgov"]["halted"],
        },
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
