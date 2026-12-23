#!/usr/bin/env python3
"""Daily update for Dec 2026 viral-prompt / viral-claim / scan paper experiments.

Refreshes B-NEW-5 / S-NEW-5 / S-NEW-6 / S-NEW-7 / B-NEW-6 / B-NEW-7 forward marks, writes
board.json, and merges into new_experiments_data.js alongside the Nov 2026 board
(does not rewrite Nov ledgers, data.js inputs, or memescan/data).
"""
from __future__ import annotations

import json
import sys
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
NOV = HERE.parent / "new_2026_11"
sys.path.insert(0, str(HERE))
sys.path.append(str(HERE.parent))

from common import (  # noqa: E402
    EXPERIMENT_LABEL,
    FORWARD_START,
    SCAN_EXPERIMENT_LABEL,
    SCAN_FORWARD_START,
    TODAY,
    VIRAL_NOTE,
    classify_status,
    write_json,
)
from strategies_crypto import run_b_new_5, run_b_new_6  # noqa: E402
from b_new_7 import run_b_new_7  # noqa: E402
from ad_rules import VARIANTS as AD_VARIANTS, run_ad  # noqa: E402
from ms_variants import MS_IDS, run_ms  # noqa: E402
from forward_ledger import enrich_all  # noqa: E402
from strategies_stock import run_s_new_5, run_s_new_6, run_s_new_7  # noqa: E402

NY = ZoneInfo("America/New_York")
SCAN_IDS = {"S-NEW-7", "B-NEW-6"}


def _days_running(as_of: str | None, forward_start: date | None = None) -> int:
    start = forward_start or FORWARD_START
    try:
        mark = datetime.fromisoformat(str(as_of)).date() if as_of else TODAY
    except ValueError:
        mark = TODAY
    return max(0, (mark - start).days)


def _exposure_from_state(state: dict, equity: float) -> float:
    if state.get("exposure") is not None:
        try:
            return float(state["exposure"])
        except (TypeError, ValueError):
            pass
    if equity <= 0:
        return 0.0
    cash = float(state.get("cash") or 0)
    if state.get("btc") or state.get("eth") or state.get("positions"):
        if cash <= equity * 0.02:
            return 1.0
        return max(0.0, min(1.0, 1.0 - cash / equity))
    shares = float(state.get("shares") or 0)
    if shares > 0:
        return max(0.0, min(1.0, 1.0 - cash / equity))
    return 0.0 if cash >= equity * 0.98 else max(0.0, 1.0 - cash / equity)


def _load_fills(folder: Path, limit: int = 12) -> list[dict]:
    tp = folder / "forward" / "trades.csv"
    if not tp.exists():
        return []
    lines = tp.read_text().strip().splitlines()
    if len(lines) < 2:
        return []
    headers = lines[0].split(",")
    rows = []
    for line in lines[1:]:
        parts = line.split(",")
        if len(parts) < len(headers):
            continue
        rows.append(dict(zip(headers, parts)))
    return rows[-limit:]


def _load_backtest_equity(folder: Path) -> dict:
    """Publish existing equity_backtest.csv curves for factsheets. Never rewrite the CSV."""
    path = folder / "equity_backtest.csv"
    rel = str(path.relative_to(ROOT)).replace("\\", "/")
    if not path.exists():
        return {
            "equity_curve": [],
            "benchmark_curve": None,
            "benchmark_key": None,
            "source_path": rel,
            "as_of": None,
        }
    lines = path.read_text().strip().splitlines()
    if len(lines) < 2:
        return {
            "equity_curve": [],
            "benchmark_curve": None,
            "benchmark_key": None,
            "source_path": rel,
            "as_of": None,
        }
    headers = [h.strip() for h in lines[0].split(",")]
    equity_curve = []
    bench_key = None
    for candidate in (
        "benchmark_spy",
        "benchmark_qqq",
        "benchmark_btc",
        "benchmark_50_50",
        "benchmark_eth",
    ):
        if candidate in headers:
            bench_key = candidate
            break
    if bench_key is None:
        for h in headers:
            if h.startswith("benchmark"):
                bench_key = h
                break
    benchmark_curve = [] if bench_key else None
    eq_i = headers.index("equity") if "equity" in headers else 1
    date_i = headers.index("date") if "date" in headers else 0
    bench_i = headers.index(bench_key) if bench_key else None
    for line in lines[1:]:
        parts = line.split(",")
        if len(parts) <= max(eq_i, date_i):
            continue
        try:
            date = parts[date_i]
            equity = float(parts[eq_i])
        except (ValueError, IndexError):
            continue
        equity_curve.append({"date": date, "equity": equity})
        if bench_i is not None and len(parts) > bench_i:
            try:
                benchmark_curve.append({"date": date, "equity": float(parts[bench_i])})
            except ValueError:
                pass
    as_of = equity_curve[-1]["date"] if equity_curve else None
    return {
        "equity_curve": equity_curve,
        "benchmark_curve": benchmark_curve or None,
        "benchmark_key": bench_key,
        "source_path": rel,
        "as_of": as_of,
    }


def _forward_summary(folder: Path) -> dict:
    state = json.loads((folder / "forward" / "state.json").read_text())
    eq_path = folder / "forward" / "equity.csv"
    rows = eq_path.read_text().strip().splitlines()
    latest: dict = {}
    if len(rows) >= 2:
        headers = rows[0].split(",")
        latest = dict(zip(headers, rows[-1].split(",")))
    trades_lines: list[str] = []
    tp = folder / "forward" / "trades.csv"
    if tp.exists():
        lines = tp.read_text().strip().splitlines()
        trades_lines = lines[1:] if len(lines) > 1 else []
    meta = json.loads((folder / "META.json").read_text())
    stats = json.loads((folder / "backtest_stats.json").read_text())
    equity = float(latest.get("equity") or 10000)
    start_eq = 10000.0
    ret = equity / start_eq - 1
    vals = []
    for line in rows[1:]:
        parts = line.split(",")
        if len(parts) >= 2:
            try:
                vals.append(float(parts[1]))
            except ValueError:
                pass
    peak = start_eq
    max_dd = 0.0
    for v in vals:
        peak = max(peak, v)
        max_dd = min(max_dd, v / peak - 1 if peak else 0)
    bench = None
    bench_key = None
    # Prefer primary benchmark column order
    for k in (
        "benchmark_btc",
        "benchmark_qqq",
        "benchmark_50_50",
        "benchmark_spy",
        "benchmark_60_40",
        "benchmark_bil",
    ):
        if k in latest and latest[k] not in (None, ""):
            try:
                bench = float(latest[k])
                bench_key = k
                break
            except ValueError:
                pass
    if bench is None:
        for k, v in latest.items():
            if k.startswith("benchmark"):
                try:
                    bench = float(v)
                    bench_key = k
                    break
                except ValueError:
                    pass
    bench_ret = (bench / start_eq - 1) if bench is not None else None
    as_of = latest.get("date") or state.get("as_of")
    exposure = _exposure_from_state(state, equity)
    last_signal = state.get("last_signal")
    if last_signal is None:
        last_signal = "invested" if exposure >= 0.005 else "cash"
    data_failure = state.get("data_failure")
    status = state.get("status") or classify_status(
        as_of=as_of,
        exposure=exposure,
        last_signal=last_signal,
        data_failure=data_failure,
        category=meta["category"] if meta["category"] != "Bot Strategy" else "Crypto Bot",
    )
    bt_over = bool(stats.get("over_10pct_dd"))
    # User-facing breach badge: historical desk-limit breach OR live forward breach.
    over_dd = (max_dd < -0.10) or bt_over
    awaiting_hist = bool(stats.get("awaiting_verified_historical_data"))
    viral_claim = bool(meta.get("viral_claim_check") or state.get("viral_claim_check"))
    is_scan = meta.get("id") in SCAN_IDS or bool(meta.get("forward_start") == SCAN_FORWARD_START.isoformat())
    bt_eq = _load_backtest_equity(folder)
    family = meta.get("family")
    if family not in ("Stock Strategy", "Bot Strategy", "Memecoin Bot Strategy"):
        family = (
            "Stock Strategy"
            if meta.get("category") == "Stock Strategy" or str(meta.get("id", "")).startswith("S-NEW")
            else "Memecoin Bot Strategy"
            if str(meta.get("id", "")).startswith("M-NEW")
            else "Bot Strategy"
        )
    exp_label = meta.get("experiment_label") or (
        SCAN_EXPERIMENT_LABEL if is_scan else EXPERIMENT_LABEL
    )
    fwd_start = meta.get("forward_start") or (
        SCAN_FORWARD_START.isoformat() if is_scan else FORWARD_START.isoformat()
    )
    try:
        fwd_start_date = date.fromisoformat(str(fwd_start)[:10])
    except ValueError:
        fwd_start_date = SCAN_FORWARD_START if is_scan else FORWARD_START
    return {
        "id": meta["id"],
        "name": meta["name"],
        "display_name": meta.get("display_name") or meta["name"],
        "category": meta["category"],
        "family": family,
        "experiment_label": exp_label,
        "source": meta["source"],
        "why": meta["why"],
        "why_fail": meta["why_fail"],
        "rules": meta["rules"],
        "claims_vs_reality": meta.get("claims_vs_reality"),
        "note": meta.get("note"),
        "badge": meta.get("badge") or ("New experiment" if is_scan else None),
        "viral_claim_check": viral_claim,
        "viral_prompt_check": bool(meta.get("viral_prompt_check", False if is_scan else not viral_claim)),
        "forward_start": fwd_start,
        "as_of": as_of,
        "days_running": _days_running(as_of, fwd_start_date),
        "equity": round(equity, 2),
        "return": ret,
        "benchmark_equity": bench,
        "benchmark_return": bench_ret,
        "benchmark_key": bench_key,
        "beat_benchmark": (ret > bench_ret) if bench_ret is not None else None,
        "max_drawdown": max_dd if vals else stats.get("max_drawdown"),
        "over_10pct_dd": over_dd,
        "forward_trades": len(trades_lines),
        "exposure": round(exposure, 4),
        "status": status,
        "last_signal": last_signal,
        "latest_decision": state.get("last_decision"),
        "last_data_update": as_of,
        "data_failure": data_failure,
        "fills": _load_fills(folder),
        "idle_cash_income": (
            float(latest["idle_cash_income"])
            if latest.get("idle_cash_income") not in (None, "")
            else state.get("idle_cash_income") or 0.0
        ),
        "idle_cash_label": (
            "Idle cash (BIL)"
            if meta["category"] == "Stock Strategy"
            else "Idle cash (USD, no T-bill on this rule)"
        ),
        "backtest": {
            "cagr": stats.get("cagr"),
            "sharpe": stats.get("sharpe"),
            "deflated_sharpe": stats.get("deflated_sharpe"),
            "max_drawdown": stats.get("max_drawdown"),
            "trades": stats.get("trades"),
            "fill_count": stats.get("fill_count"),
            "turnover": stats.get("turnover"),
            "win_rate": stats.get("win_rate"),
            "average_trade": stats.get("average_trade"),
            "time_in_market": stats.get("time_in_market"),
            "exposure": stats.get("exposure") or stats.get("time_in_market"),
            "over_10pct_dd": stats.get("over_10pct_dd"),
            "crash_periods": stats.get("crash_periods"),
            "label": stats.get("label"),
            "start": stats.get("start"),
            "end": stats.get("end"),
            "holdout_start": stats.get("holdout_start"),
            "holdout_end": stats.get("holdout_end"),
            "data_source": stats.get("data_source"),
            "awaiting_verified_historical_data": awaiting_hist,
            "awaiting_reason": stats.get("reason") if awaiting_hist else None,
            "benchmark_gap": stats.get("benchmark_gap"),
            "in_sample": stats.get("in_sample"),
            "out_of_sample": stats.get("out_of_sample"),
            "full_sample": stats.get("full_sample"),
            "equity_curve": bt_eq["equity_curve"],
            "benchmark_curve": bt_eq["benchmark_curve"],
            "benchmark_key": bt_eq["benchmark_key"],
            "equity_source_path": bt_eq["source_path"],
            "equity_as_of": bt_eq["as_of"],
            "extra": {
                k: stats[k]
                for k in stats
                if k.startswith("benchmark")
                or k.startswith("comparison")
                or k in ("in_sample", "out_of_sample", "full_sample", "fill_count", "turnover", "exposure")
            },
        },
        "equity_curve": [
            {"date": line.split(",")[0], "equity": float(line.split(",")[1])}
            for line in rows[1:]
            if len(line.split(",")) >= 2
        ],
        "state": state,
    }


def main() -> int:
    print(f"Dec 2026 viral-prompt/claim/scan update {TODAY.isoformat()} — {EXPERIMENT_LABEL}")
    runners = [
        ("S-NEW-5", run_s_new_5),
        ("S-NEW-6", run_s_new_6),
        ("S-NEW-7", run_s_new_7),
        ("B-NEW-5", run_b_new_5),
        ("B-NEW-6", run_b_new_6),
        ("B-NEW-7", run_b_new_7),
    ]
    # AD-1 / AD-2A-E: BTC experiments inspired by public market commentary (forward replay only; frozen backtest panels).
    runners += [(sid, (lambda sid=sid: run_ad(sid))) for sid in AD_VARIANTS]
    # MS-X1 / MS-R1: memescan exit variant + red-market overlay (reads memescan/data/variants_*.json; never writes memescan/data).
    runners += [(sid, (lambda sid=sid: run_ms(sid))) for sid in MS_IDS]
    results = []
    for sid, fn in runners:
        print(f"  running {sid}…")
        try:
            out = fn()
            print(
                f"    forward equity={out['forward'].get('equity')} "
                f"backtest CAGR={out['stats'].get('cagr')} "
                f"maxDD={out['stats'].get('max_drawdown')}"
            )
            results.append(_forward_summary(HERE / sid))
        except Exception as err:
            print(f"    FAILED {sid}: {err}", file=sys.stderr)
            if (HERE / sid / "forward" / "state.json").exists():
                try:
                    summary = _forward_summary(HERE / sid)
                    summary["status"] = "Data stale"
                    summary["data_failure"] = str(err)
                    results.append(summary)
                    continue
                except Exception:
                    pass
            if sid == "B-NEW-7" or sid in AD_VARIANTS or sid in MS_IDS:  # experiment: never block the other cards if its data feed is down
                continue
            raise

    board = {
        "generated_at": datetime.now(NY).isoformat(),
        "experiment_label": EXPERIMENT_LABEL,
        "forward_start": FORWARD_START.isoformat(),
        "viral_note": VIRAL_NOTE,
        "cost_note": "Viral-prompt trackers use the same 1.5× desk fee/slippage as Nov tests. Crypto cash earns 0; stock cash earns BIL.",
        "dd_limit": 0.10,
        "strategies": results,
    }
    write_json(HERE / "board.json", board)

    # Merge with Nov board so the site keeps all new experiments.
    nov_board_path = NOV / "board.json"
    merged_strategies = []
    desk_bot = None
    nov_meta = {}
    if nov_board_path.exists():
        nov = json.loads(nov_board_path.read_text())
        merged_strategies.extend(nov.get("strategies") or [])
        desk_bot = nov.get("desk_bot_existing")
        nov_meta = {
            "nov_experiment_label": nov.get("experiment_label"),
            "nov_forward_start": nov.get("forward_start"),
        }
    # Drop any accidental ID collisions (December wins only for its own IDs).
    dec_ids = {s["id"] for s in results}
    merged_strategies = [s for s in merged_strategies if s["id"] not in dec_ids]
    merged_strategies.extend(results)

    # Full forward ledger + forward benchmark path for the Paper Strategy Lab (idempotent).
    enrich_all(merged_strategies)

    site = {
        "generated_at": datetime.now(NY).isoformat(),
        "experiment_label": EXPERIMENT_LABEL,
        "forward_start": FORWARD_START.isoformat(),
        "viral_note": VIRAL_NOTE,
        "cost_note": (
            "New tests use 1.5× the desk's usual fee/slippage. Idle cash earns BIL where the rules allow. "
            + VIRAL_NOTE
        ),
        "dd_limit": 0.10,
        "ranking_note": "Vol-targeted trend b1/b2 variants are excluded from all rankings. Viral-prompt Dec trackers are not candidates for real money. S-NEW-7 / B-NEW-6 are new scan experiments (Nov 30, 2026 forward start).",
        "strategies": merged_strategies,
        "desk_bot_existing": desk_bot,
        **nov_meta,
    }
    js = (
        "/* Generated by paper_tests/new_2026_12/update_daily.py — merges Nov + Dec experiments. */\n"
        "window.NEW_EXPERIMENTS = " + json.dumps(site, indent=1) + ";\n"
    )
    (ROOT / "new_experiments_data.js").write_text(js)
    print(f"Wrote board.json and merged new_experiments_data.js ({len(merged_strategies)} strategies)")
    # Keep Momentum Shield on the Paper Bot list after this rebuild. Non-fatal if its data feed is down.
    shield = ROOT / "paper_tests" / "momentum_shield" / "update_daily.py"
    if shield.exists():
        try:
            import subprocess
            subprocess.run([sys.executable, str(shield)], check=False)
        except Exception as err:
            print(f"    Momentum Shield refresh skipped: {err}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
