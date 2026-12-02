#!/usr/bin/env python3
"""Build data/replay/<BOT>.json for the Bot Trade Replay page from recorded paper-test files.

Only recorded data is used: the forward ledger (forward/trades.csv, forward/equity.csv), the frozen
historical backtest (trades_backtest.csv, equity_backtest.csv), the recorded benchmark curves
(comparisons/*.csv, forward/equity.csv) and META.json. Nothing is simulated here. Where a detail was
never recorded (intraday time, the exact trigger weight), the file says so in `gaps`.

    python3 tools/build_replay.py            # rebuild every replay in REPLAYS
"""

from __future__ import annotations

import csv
import datetime as dt
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "data" / "replay"

REPLAYS = [
    {
        "id": "B-NEW-4",
        "dir": "paper_tests/new_2026_11/B-NEW-4",
        "benchmark_key": "drift",
        "benchmark_label": "50/50 buy-and-hold (drift)",
        "benchmark_forward_col": "benchmark_drift",
        "benchmark_backtest_file": "comparisons/drift_equity.csv",
        "weights_file": "comparisons/weights.csv",
        "band": [0.40, 0.60],
        "target": 0.50,
        "pick_reason": (
            "Chosen for the first replay because every piece is recorded: dated fills with a stated rule, "
            "a matching benchmark curve for both the forward test and the backtest, and few enough "
            "rebalances (21 in the backtest) to read one by one."
        ),
    }
]


def read_csv(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    with path.open(newline="") as fh:
        return list(csv.DictReader(fh))


def num(value, default=None):
    try:
        if value is None or value == "":
            return default
        return float(value)
    except (TypeError, ValueError):
        return default


def max_drawdown(values: list[float]) -> float | None:
    if not values:
        return None
    peak = values[0]
    worst = 0.0
    for v in values:
        peak = max(peak, v)
        worst = min(worst, v / peak - 1.0)
    return worst


def series_from(rows: list[dict], column: str) -> dict[str, float]:
    out = {}
    for r in rows:
        v = num(r.get(column))
        if r.get("date") and v is not None:
            out[r["date"]] = v
    return out


def fill_row(r: dict) -> dict:
    qty = num(r.get("qty"), num(r.get("shares")))
    return {
        "side": (r.get("side") or "").upper(),
        "symbol": r.get("symbol"),
        "price": num(r.get("price")),
        "qty": qty,
        "fees": num(r.get("fees")),
        "reason": r.get("reason") or "",
    }


def stats(dates: list[str], strat: list[float], bench: list[float], capital: float) -> dict:
    s0 = [capital] + strat
    b0 = [capital] + bench
    ret = strat[-1] / capital - 1.0 if strat else None
    bret = bench[-1] / capital - 1.0 if bench else None
    d0 = dt.date.fromisoformat(dates[0]) if dates else None
    d1 = dt.date.fromisoformat(dates[-1]) if dates else None
    return {
        "marks": len(dates),
        "days_tracked": (d1 - d0).days if d0 and d1 else None,
        "return": ret,
        "benchmark_return": bret,
        "gap_pts": None if ret is None or bret is None else (ret - bret) * 100.0,
        "max_drawdown": max_drawdown(s0),
        "benchmark_max_drawdown": max_drawdown(b0),
        "final_equity": strat[-1] if strat else None,
        "benchmark_final_equity": bench[-1] if bench else None,
    }


def group_events(trades: list[dict], weights: dict[str, float], band: list[float], target: float,
                 timestamp_recorded: bool, prefix: str) -> list[dict]:
    by_key: dict[str, list[dict]] = {}
    order: list[str] = []
    for r in trades:
        stamp = r.get("timestamp") or r.get("date") or ""
        day = stamp[:10]
        if day not in by_key:
            by_key[day] = []
            order.append(day)
        by_key[day].append(r)
    events = []
    for day in order:
        rows = by_key[day]
        fills = [fill_row(r) for r in rows]
        reasons = {f["reason"] for f in fills}
        is_seed = any("seed" in x.lower() for x in reasons)
        prev = (dt.date.fromisoformat(day) - dt.timedelta(days=1)).isoformat()
        w = weights.get(prev)
        gaps = []
        if is_seed:
            trigger = {
                "text": "Opening allocation: seed 50% BTC and 50% ETH at the first daily bar open. No band trigger; this is the start of the test.",
                "weight": None,
            }
        elif w is not None:
            side = "below the 40% floor" if w < band[0] else "above the 60% ceiling" if w > band[1] else "inside the band"
            trigger = {
                "text": (f"BTC weight was {w * 100:.1f}% at the {prev} UTC close, {side}. "
                         f"Rule: rebalance back to {target * 100:.0f}/{(1 - target) * 100:.0f} at the next daily open."),
                "weight": w,
                "weight_date": prev,
            }
        else:
            trigger = {"text": "The band rule fired, but the weight on the signal day was not recorded.", "weight": None}
            gaps.append("Exact trigger weight not recorded.")
        stamps = {r.get("timestamp") for r in rows if r.get("timestamp")}
        stamp = sorted(stamps)[0] if stamps else None
        events.append({
            "id": f"{prefix}-{day}",
            "date": day,
            "timestamp": stamp,
            "timestamp_note": (
                "00:00 UTC is the daily bar open used for the simulated fill, not a measured execution time."
                if timestamp_recorded else
                "Date only. The backtest fills at the next daily bar open; no time of day was recorded."
            ),
            "kind": "seed" if is_seed else "rebalance",
            "fills": fills,
            "trigger": trigger,
            "gaps": gaps,
        })
    return events


def build_tab(label: str, kind: str, equity_rows: list[dict], bench: dict[str, float], trades: list[dict],
              capital: float, weights: dict[str, float], band: list[float], target: float,
              timestamp_recorded: bool, strat_col: str = "equity") -> dict:
    dates, strat, benchv = [], [], []
    for r in equity_rows:
        d = r.get("date")
        e = num(r.get(strat_col))
        b = bench.get(d)
        if d and e is not None and b is not None:
            dates.append(d)
            strat.append(round(e, 2))
            benchv.append(round(b, 2))
    tab = {
        "label": label,
        "kind": kind,
        "capital": capital,
        "start": dates[0] if dates else None,
        "end": dates[-1] if dates else None,
        "series": {"dates": dates, "strategy": strat, "benchmark": benchv},
        "stats": stats(dates, strat, benchv, capital) if dates else None,
        "events": group_events(trades, weights, band, target, timestamp_recorded, "f" if kind == "forward" else "b"),
    }
    tab["fill_count"] = len(trades)
    return tab


def build_replay(spec: dict) -> dict:
    d = ROOT / spec["dir"]
    meta = json.loads((d / "META.json").read_text())
    bstats = json.loads((d / "backtest_stats.json").read_text()) if (d / "backtest_stats.json").is_file() else {}
    capital = float(meta.get("capital") or 10000.0)
    weights = series_from(read_csv(d / spec["weights_file"]), "btc_weight") if spec.get("weights_file") else {}

    fwd_eq = read_csv(d / "forward" / "equity.csv")
    fwd_trades = read_csv(d / "forward" / "trades.csv")
    fwd_bench = series_from(fwd_eq, spec["benchmark_forward_col"])
    bt_eq = read_csv(d / "equity_backtest.csv")
    bt_trades = read_csv(d / "trades_backtest.csv")
    bt_bench = series_from(read_csv(d / spec["benchmark_backtest_file"]), "equity")

    forward = build_tab("Forward Paper Test", "forward", fwd_eq, fwd_bench, fwd_trades, capital, weights,
                        spec["band"], spec["target"], True)
    backtest = build_tab("Historical Backtest", "backtest", bt_eq, bt_bench, bt_trades, capital, weights,
                         spec["band"], spec["target"], False)
    backtest["label_note"] = bstats.get("label") or "Historical backtest, not forward results"
    backtest["log_scale"] = True
    backtest["recorded_max_drawdown"] = bstats.get("max_drawdown")

    fwd_sells = sum(1 for t in fwd_trades if (t.get("side") or "").upper() == "SELL")
    gaps_fwd = [
        "Execution times are not measured. Fills are simulated at the daily bar open (00:00 UTC) of Coinbase BTC-USD and ETH-USD.",
        f"Only {len(forward['events'])} dated fill event{'s' if len(forward['events']) != 1 else ''} recorded so far"
        + ("; no sell or rebalance has triggered yet." if not fwd_sells else "."),
        "Until the first rebalance the strategy and its drift benchmark hold the same coins, so they move together by construction.",
    ]
    gaps_bt = [
        "Backtest fills carry a date only. No time of day was recorded; fills are modeled at the next daily bar open.",
        "Data ends at the last recorded daily bar (" + (backtest["end"] or "unknown") + ").",
        "Daily candles only: prices between the daily open and close, and the order the day's moves happened in, are not recorded.",
    ]
    forward["gaps"] = gaps_fwd
    backtest["gaps"] = gaps_bt

    out = {
        "schema": 1,
        "id": spec["id"],
        "name": meta.get("name"),
        "display_name": meta.get("display_name") or meta.get("name"),
        "category": meta.get("category"),
        "experiment_label": meta.get("experiment_label"),
        "source_url": meta.get("source"),
        "why": meta.get("why"),
        "why_fail": meta.get("why_fail"),
        "pick_reason": spec["pick_reason"],
        "rules": meta.get("rules") or [],
        "frozen": meta.get("forward_start"),
        "benchmark": {"key": spec["benchmark_key"], "label": spec["benchmark_label"]},
        "assumptions": {
            "fee_per_side": meta.get("fee_per_side"),
            "band": spec["band"],
            "target_weight": spec["target"],
            "data_source": bstats.get("data_source"),
            "fill_rule": "Signals use the completed UTC day; fills are simulated at the next daily bar open.",
        },
        "vs_published_research": bstats.get("vs_published_research"),
        "as_of": forward["end"],
        "tabs": {"forward": forward, "backtest": backtest},
        "source_files": sorted(str(p.relative_to(ROOT)) for p in [
            d / "META.json", d / "forward" / "trades.csv", d / "forward" / "equity.csv",
            d / "trades_backtest.csv", d / "equity_backtest.csv", d / spec["benchmark_backtest_file"],
            d / spec["weights_file"], d / "backtest_stats.json",
        ] if p.is_file()),
        "disclaimer": "Paper only. Simulated fills on a $10,000 book. Not financial advice. Backtests are not forward results.",
    }
    return out


def write_json(path: Path, obj: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, separators=(",", ":")) + "\n")
    tmp.replace(path)


def main(argv: list[str] | None = None) -> int:
    index = []
    for spec in REPLAYS:
        try:
            replay = build_replay(spec)
        except Exception as exc:
            print(f"build_replay: {spec['id']} skipped: {exc}", file=sys.stderr)
            continue
        write_json(OUT_DIR / f"{spec['id']}.json", replay)
        index.append({
            "id": spec["id"],
            "display_name": replay["display_name"],
            "as_of": replay["as_of"],
            "path": f"replay.html?bot={spec['id']}",
        })
        print(f"build_replay: wrote data/replay/{spec['id']}.json "
              f"({replay['tabs']['forward']['fill_count']} forward fills, {replay['tabs']['backtest']['fill_count']} backtest fills)")
    if index:
        write_json(OUT_DIR / "index.json", {"schema": 1, "replays": index})
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
