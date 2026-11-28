#!/usr/bin/env python3
"""Shared helpers for the Dec 2026 viral-prompt paper experiments. Paper only."""
from __future__ import annotations

import importlib.util
import sys
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
_NOV_COMMON = HERE.parent / "new_2026_11" / "common.py"

_spec = importlib.util.spec_from_file_location("new_2026_11_common", _NOV_COMMON)
_nov = importlib.util.module_from_spec(_spec)
assert _spec and _spec.loader
sys.modules["new_2026_11_common"] = _nov
_spec.loader.exec_module(_nov)

CAPITAL = _nov.CAPITAL
CRYPTO_FEE = _nov.CRYPTO_FEE
STOCK_FEE = _nov.STOCK_FEE
TODAY = _nov.TODAY
bil_daily_yield = _nov.bil_daily_yield
cagr = _nov.cagr
classify_status = _nov.classify_status
fetch_coinbase_daily = _nov.fetch_coinbase_daily
load_yahoo = _nov.load_yahoo
load_yahoo_ohlc = _nov.load_yahoo_ohlc
max_drawdown = _nov.max_drawdown
sharpe_ratio = _nov.sharpe_ratio
summarize_backtest = _nov.summarize_backtest
turnover_from_trades = _nov.turnover_from_trades
write_csv = _nov.write_csv
write_forward_ledger = _nov.write_forward_ledger
write_json = _nov.write_json
_StrategyMeta = _nov.StrategyMeta

FORWARD_START = date(2026, 11, 28)
EXPERIMENT_LABEL = "New experiment, started November 28, 2026"
VIRAL_NOTE = "Viral-prompt check: these are not winners"


class StrategyMeta(_StrategyMeta):
    """Same public shape as Nov metas, with December forward label/start."""

    def to_public(self) -> dict:
        d = super().to_public()
        d["experiment_label"] = EXPERIMENT_LABEL
        d["forward_start"] = FORWARD_START.isoformat()
        d["capital"] = CAPITAL
        d["desk_dd_limit"] = 0.10
        d["viral_prompt_check"] = True
        return d
