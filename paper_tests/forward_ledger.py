#!/usr/bin/env python3
"""Publish the full recorded forward ledger and forward benchmark path for each paper experiment.

The daily updaters (new_2026_11 and new_2026_12 update_daily.py) call enrich_all() before
writing new_experiments_data.js, so these fields survive every scheduled rebuild.

Added fields (all read from the experiment's own forward/ files, never computed or invented):
  forward_fills            every row of forward/trades.csv, uncapped, numbers parsed.
                           fees and pnl stay None when the row has no value.
  forward_benchmark_curve  the benchmark column named by benchmark_key in forward/equity.csv,
                           on the same dates as equity_curve. None when the column is missing.
  forward_ledger_complete  True when forward_fills covers every recorded forward trade.

Run `python3 paper_tests/forward_ledger.py --apply` to add the fields to an existing
new_experiments_data.js without re-running the strategies (no network needed).
"""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DATA_JS = ROOT / "new_experiments_data.js"
JS_PREFIX = "window.NEW_EXPERIMENTS = "


def _number(value):
    if value is None:
        return None
    text = str(value).strip()
    if text == "" or text.lower() in {"none", "nan", "null"}:
        return None
    try:
        out = float(text)
    except ValueError:
        return None
    return out if out == out and out not in (float("inf"), float("-inf")) else None


def find_folder(strategy_id: str, root: Path | None = None) -> Path | None:
    base = root or HERE
    for candidate in sorted(base.glob(f"*/{strategy_id}")):
        if (candidate / "forward").is_dir():
            return candidate
    return None


def load_forward_fills(folder: Path) -> list[dict]:
    path = folder / "forward" / "trades.csv"
    if not path.exists():
        return []
    fills = []
    with path.open(newline="") as handle:
        for row in csv.DictReader(handle):
            stamp = (row.get("timestamp") or row.get("date") or "").strip()
            if not stamp:
                continue
            fills.append({
                "timestamp": stamp,
                "side": (row.get("side") or "").strip(),
                "symbol": (row.get("symbol") or row.get("asset") or "").strip(),
                "price": _number(row.get("price")),
                "qty": _number(row.get("qty") or row.get("shares") or row.get("units")),
                "fees": _number(row.get("fees") or row.get("fee")),
                "pnl": _number(row.get("pnl")),
                "reason": (row.get("reason") or "").strip(),
            })
    return fills


def load_forward_benchmark(folder: Path, benchmark_key: str | None) -> list[dict] | None:
    path = folder / "forward" / "equity.csv"
    if not benchmark_key or not path.exists():
        return None
    curve = []
    with path.open(newline="") as handle:
        reader = csv.DictReader(handle)
        if benchmark_key not in (reader.fieldnames or []):
            return None
        for row in reader:
            value = _number(row.get(benchmark_key))
            stamp = (row.get("date") or "").strip()
            if stamp and value is not None:
                curve.append({"date": stamp, "equity": value})
    return curve or None


def enrich_strategy(strategy: dict, folder: Path | None = None) -> dict:
    folder = folder or find_folder(str(strategy.get("id") or ""))
    if folder is None:
        return strategy
    fills = load_forward_fills(folder)
    strategy["forward_fills"] = fills
    recorded = strategy.get("forward_trades")
    strategy["forward_ledger_complete"] = recorded is None or len(fills) == recorded
    strategy["forward_benchmark_curve"] = load_forward_benchmark(folder, strategy.get("benchmark_key"))
    return strategy


def enrich_all(strategies: list[dict]) -> list[dict]:
    for strategy in strategies:
        enrich_strategy(strategy)
    return strategies


def apply_to_data_js(path: Path = DATA_JS) -> int:
    text = path.read_text()
    start = text.index(JS_PREFIX)
    head = text[:start]
    body = text[start + len(JS_PREFIX):].rstrip()
    if body.endswith(";"):
        body = body[:-1]
    board = json.loads(body)
    enrich_all(board.get("strategies") or [])
    path.write_text(head + JS_PREFIX + json.dumps(board, indent=1) + ";\n")
    return len(board.get("strategies") or [])


if __name__ == "__main__":
    if "--apply" in sys.argv[1:]:
        print(f"Enriched {apply_to_data_js()} strategies in {DATA_JS.name}")
    else:
        print(__doc__)
