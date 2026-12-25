#!/usr/bin/env python3
"""Daily SIFT Buy Signals update. Paper research only. Never rewrites stored entry prices."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.buy_signals.backtest import run_backtest
from tools.buy_signals.paths import DATA, MODELS, PARAMETERS
from tools.buy_signals.performance import next_executable_entry, update_signal_marks
from tools.buy_signals.prices import bars_from_chart, fetch_chart
from tools.buy_signals.registry import (
    all_signals,
    append_signal,
    fill_pending_entry,
    ticker_has_signal,
    verify_store,
    write_watchlist,
)
from tools.buy_signals.scan import run_screen
from tools.buy_signals.util import iso_now, read_json, signal_id, write_json


def compact_screen(screen: dict) -> dict:
    rows = []
    for row in screen.get("rows") or []:
        rows.append(
            {
                "ticker": row["ticker"],
                "company": row["company"],
                "screen_passed": row["screen_passed"],
                "screen_reasons": row["screen_reasons"],
                "preferences": row["preferences"],
                "price": row["features"].get("price"),
                "market_cap": row["features"].get("market_cap"),
                "industry": row["features"].get("industry"),
                "score": row["scoring"]["score"],
                "classification": row["scoring"]["classification"],
                "gates": row["scoring"]["gates"],
            }
        )
    return {
        "generated_at": screen.get("generated_at"),
        "as_of": screen.get("as_of"),
        "discovered": screen.get("discovered"),
        "verified_candidates": screen.get("verified_candidates"),
        "skipped": screen.get("skipped"),
        "errors": screen.get("errors"),
        "screen_passed_count": len(screen.get("screen_passed") or []),
        "rows": rows,
        "note": screen.get("note"),
    }


def load_params():
    return read_json(PARAMETERS)


def load_model():
    active = read_json(DATA / "active_model.json", {"model_version": "v1"})
    return read_json(MODELS / f"{active['model_version']}.json")


def maybe_record_signals(screen: dict, params: dict, model: dict) -> list[dict]:
    recorded = []
    fee = float(params["execution"]["fee_rate"])
    slip = float(params["execution"]["slippage_rate"])
    for row in screen["rows"]:
        scoring = row["scoring"]
        if scoring["classification"] != "buy_signal" or not scoring["gates"]["passed"]:
            continue
        if not row["screen_passed"]:
            continue
        prefs = row.get("preferences") or {}
        screening = params["screening"]
        if screening.get("apply_price_preference") and not prefs.get("price_below_preference"):
            continue
        if screening.get("apply_market_cap_band") and not prefs.get("market_cap_in_band"):
            continue
        if screening.get("apply_listing_age_preference") and not prefs.get("listed_within_preference"):
            continue
        ticker = row["ticker"]
        if ticker_has_signal(ticker):
            continue
        bars = bars_from_chart(fetch_chart(ticker, "1y"))
        signal_date = row["as_of"]
        # If today's bar exists, the signal date is the latest completed session.
        if bars:
            signal_date = bars[-1]["date"]
        fill = next_executable_entry(bars, signal_date, fee, slip)
        pending = fill is None
        record = {
            "schema_version": 1,
            "id": signal_id(ticker, signal_date, model["model_version"]),
            "company": row["company"],
            "ticker": ticker,
            "industry": row["features"].get("industry"),
            "signal_date": signal_date,
            "signal_datetime": iso_now(),
            "signal_price": row["features"].get("price"),
            "paper_entry_price": None if pending else fill["paper_entry_price"],
            "original_paper_entry_price": None if pending else fill["paper_entry_price"],
            "entry_date": None if pending else fill["entry_date"],
            "entry_pending": pending,
            "market_cap_at_entry": row["features"].get("market_cap"),
            "opportunity_score": scoring["score"],
            "original_opportunity_score": scoring["score"],
            "model_version": model["model_version"],
            "score_parts": scoring["parts"],
            "reason": _reason(row),
            "thesis": _reason(row),
            "sources": row["sources"],
            "risks": _risks(row),
            "features_at_signal": {
                "price": row["features"].get("price"),
                "market_cap": row["features"].get("market_cap"),
                "revenue_growth": row["features"].get("revenue_growth"),
                "runway_months": row["features"].get("runway_months"),
                "avg_daily_dollar_volume": row["features"].get("avg_daily_dollar_volume"),
            },
            "status": "pending_entry" if pending else "tracking",
        }
        append_signal(record)
        recorded.append(record)
    return recorded


def fill_pending_entries(params: dict) -> int:
    filled = 0
    fee = float(params["execution"]["fee_rate"])
    slip = float(params["execution"]["slippage_rate"])
    for signal in all_signals():
        if not signal.get("entry_pending"):
            continue
        bars = bars_from_chart(fetch_chart(signal["ticker"], "1y", max_age_sec=1800))
        fill = next_executable_entry(bars, signal["signal_date"], fee, slip)
        if fill:
            fill_pending_entry(signal["id"], fill)
            filled += 1
    return filled


def _reason(row: dict) -> str:
    scoring = row["scoring"]
    bits = [f"Model {scoring['model_version']} score {scoring['score']}."]
    for key, notes in scoring["notes"].items():
        if notes:
            bits.append(notes[0])
    return " ".join(bits)


def _risks(row: dict) -> list[str]:
    risks = [
        "Educational paper research only. This is not a recommendation to buy or sell.",
        "Low share price alone does not indicate undervaluation.",
    ]
    runway = row["features"].get("runway_months")
    if runway is not None and runway < 12:
        risks.append("Cash runway on the latest filing is under 12 months.")
    if (row["features"].get("dilution") or 0) > 0.2:
        risks.append("Share count increased more than 20 percent versus the year-ago figure.")
    if not row["features"].get("revenue"):
        risks.append("Revenue was not verified from an available SEC filing.")
    return risks


def build_summary(screen: dict, marks: dict, portfolio: dict, backtest: dict, recorded: list) -> dict:
    signals = all_signals()
    mark_rows = marks.get("signals") or {}
    returns = []
    best = None
    latest = None
    for signal in signals:
        mark = mark_rows.get(signal["id"]) or {}
        ret = mark.get("forward_return")
        if ret is not None:
            returns.append(ret)
            if best is None or ret > best["forward_return"]:
                best = {"ticker": signal["ticker"], "forward_return": ret, "id": signal["id"]}
        if latest is None or signal["signal_date"] > latest["signal_date"]:
            latest = {"ticker": signal["ticker"], "company": signal["company"], "signal_date": signal["signal_date"], "id": signal["id"]}
    vs = []
    for signal in signals:
        mark = mark_rows.get(signal["id"]) or {}
        if mark.get("vs_qqq") is not None:
            vs.append(mark["vs_qqq"])
    return {
        "generated_at": iso_now(),
        "schema_version": 1,
        "title": "SIFT Buy Signals",
        "signal_count": len(signals),
        "latest_signal": latest,
        "average_forward_return": (sum(returns) / len(returns)) if returns else None,
        "win_rate": (sum(1 for item in returns if item > 0) / len(returns)) if returns else None,
        "best_performer": best,
        "average_vs_qqq": (sum(vs) / len(vs)) if vs else None,
        "last_successful_update": iso_now(),
        "watchlist_count": len([row for row in screen["rows"] if row["scoring"]["classification"] == "watchlist"]),
        "screening_passed": len(screen.get("screen_passed") or []),
        "new_signals_this_run": [item["id"] for item in recorded],
        "portfolio_equity": ((portfolio.get("restricted") or {}).get("equity")),
        "backtest_label": backtest.get("label"),
        "model_version": load_model()["model_version"],
        "paper_only": True,
    }


def write_research_eval(screen: dict, backtest: dict) -> None:
    write_json(
        DATA / "research_eval.json",
        {
            "generated_at": iso_now(),
            "active_model": "v1",
            "active_model_status": "experimental",
            "note": "Proposed scoring changes are tested independently and do not rewrite historical signals or backtest files.",
            "forward_signal_count": len(all_signals()),
            "screen_passed": len(screen.get("screen_passed") or []),
            "backtest_rules_hash": backtest.get("rules_hash"),
            "distinction": {
                "experimental": "Model v1 weights and screening preferences.",
                "backtest_validated": "Only rules whose published historical tests have complete sample sizes.",
                "forward": "Only signals recorded after the live registry start. None are restated as historical wins.",
            },
        },
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--skip-backtest", action="store_true")
    parser.add_argument("--force-backtest", action="store_true")
    parser.add_argument("--skip-screen", action="store_true")
    args = parser.parse_args(argv)

    DATA.mkdir(parents=True, exist_ok=True)
    params = load_params()
    model = load_model()
    errors = []
    last = {"started_at": iso_now(), "ok": False, "errors": errors}

    try:
        backtest = read_json(DATA / "backtest.json", {})
        if not args.skip_backtest:
            backtest = run_backtest(params, force=args.force_backtest)
    except Exception as err:  # noqa: BLE001
        errors.append(f"backtest: {err}")
        backtest = read_json(DATA / "backtest.json", {})

    try:
        screen = run_screen(params, model) if not args.skip_screen else read_json(DATA / "screening.json", {"rows": [], "screen_passed": []})
        write_json(DATA / "screening.json", compact_screen(screen))
    except Exception as err:  # noqa: BLE001
        errors.append(f"screen: {err}")
        screen = read_json(DATA / "screening.json", {"rows": [], "screen_passed": []})

    recorded = []
    try:
        recorded = maybe_record_signals(screen, params, model)
        fill_pending_entries(params)
    except Exception as err:  # noqa: BLE001
        errors.append(f"record: {err}")

    watch = {
        "generated_at": iso_now(),
        "items": [
            {
                "ticker": row["ticker"],
                "company": row["company"],
                "score": row["scoring"]["score"],
                "classification": row["scoring"]["classification"],
                "price": row["features"].get("price"),
                "market_cap": row["features"].get("market_cap"),
                "industry": row["features"].get("industry"),
                "screen_passed": row["screen_passed"],
            }
            for row in screen.get("rows") or []
            if row["scoring"]["classification"] == "watchlist"
        ],
    }
    write_watchlist(watch)

    try:
        perf = update_signal_marks(params)
    except Exception as err:  # noqa: BLE001
        errors.append(f"performance: {err}")
        perf = {"marks": read_json(DATA / "marks.json", {"signals": {}}), "portfolio": read_json(DATA / "portfolio.json", {})}

    summary = build_summary(screen, perf.get("marks") or {}, perf.get("portfolio") or {}, backtest, recorded)
    write_json(DATA / "summary.json", summary)
    write_research_eval(screen, backtest)
    store_errors = verify_store()
    errors.extend(store_errors)
    last.update(
        {
            "finished_at": iso_now(),
            "ok": not errors,
            "errors": errors,
            "signal_count": summary["signal_count"],
            "watchlist_count": summary["watchlist_count"],
            "screening_passed": summary["screening_passed"],
        }
    )
    write_json(DATA / "last_update.json", last)
    write_json(DATA / "errors.json", {"generated_at": iso_now(), "errors": errors})
    print(
        f"buy signals update: signals={summary['signal_count']} "
        f"watchlist={summary['watchlist_count']} screen_passed={summary['screening_passed']} "
        f"errors={len(errors)}"
    )
    return 0 if not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
