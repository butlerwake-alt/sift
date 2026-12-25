from __future__ import annotations

from typing import Any

from .paths import DATA
from .prices import (
    bars_from_chart,
    fetch_chart,
    max_drawdown,
    max_gain,
    next_bar_after,
    split_factor_after,
    splits_from_chart,
)
from .registry import all_signals, write_chart, write_marks
from .util import finite, iso_now, read_json, write_json


def _return_from_entry(current: float | None, entry: float | None, split_factor: float) -> float | None:
    if current is None or entry is None or entry <= 0 or split_factor <= 0:
        return None
    adjusted_entry = entry / split_factor
    return current / adjusted_entry - 1.0


def update_signal_marks(params: dict[str, Any]) -> dict[str, Any]:
    qqq = bars_from_chart(fetch_chart("QQQ", "max"))
    iwm = bars_from_chart(fetch_chart("IWM", "max"))
    qqq_by_date = {row["date"]: row["close"] for row in qqq}
    iwm_by_date = {row["date"]: row["close"] for row in iwm}
    marks = {"generated_at": iso_now(), "signals": {}}
    for signal in all_signals():
        ticker = signal["ticker"]
        try:
            chart = fetch_chart(ticker, "max", max_age_sec=1800)
            bars = bars_from_chart(chart)
            splits = splits_from_chart(chart)
        except Exception as err:  # noqa: BLE001
            marks["signals"][signal["id"]] = {
                "status": "price_unavailable",
                "error": str(err),
                "current_price": None,
            }
            continue
        factor = split_factor_after(splits, signal["entry_date"] or signal["signal_date"])
        last = bars[-1] if bars else None
        entry = finite(signal.get("paper_entry_price"))
        path = [row for row in bars if row["date"] >= (signal.get("entry_date") or signal["signal_date"])]
        closes = [row["close"] for row in path]
        current = last["close"] if last else None
        fwd = _return_from_entry(current, entry, factor)
        qqq_entry = qqq_by_date.get(signal.get("entry_date") or "")
        iwm_entry = iwm_by_date.get(signal.get("entry_date") or "")
        qqq_now = qqq[-1]["close"] if qqq else None
        iwm_now = iwm[-1]["close"] if iwm else None
        qqq_ret = (qqq_now / qqq_entry - 1.0) if qqq_now and qqq_entry else None
        iwm_ret = (iwm_now / iwm_entry - 1.0) if iwm_now and iwm_entry else None
        status = "tracking"
        if not last:
            status = "price_unavailable"
        mark = {
            "status": status,
            "current_price": current,
            "current_date": last["date"] if last else None,
            "split_factor": factor,
            "forward_return": fwd,
            "max_gain": max_gain(closes, (entry / factor) if entry and factor else entry) if closes else None,
            "max_drawdown": max_drawdown(closes) if closes else None,
            "qqq_return": qqq_ret,
            "iwm_return": iwm_ret,
            "vs_qqq": (fwd - qqq_ret) if fwd is not None and qqq_ret is not None else None,
            "vs_iwm": (fwd - iwm_ret) if fwd is not None and iwm_ret is not None else None,
        }
        marks["signals"][signal["id"]] = mark
        write_chart(
            signal["id"],
            {
                "id": signal["id"],
                "ticker": ticker,
                "entry_date": signal.get("entry_date"),
                "paper_entry_price": signal.get("paper_entry_price"),
                "points": [{"date": row["date"], "close": row["close"]} for row in bars[-2600:]],
                "qqq": [{"date": row["date"], "close": row["close"]} for row in qqq[-2600:]],
                "iwm": [{"date": row["date"], "close": row["close"]} for row in iwm[-2600:]],
            },
        )
    write_marks(marks)
    portfolio = build_portfolios(params, marks)
    write_json(DATA / "portfolio.json", portfolio)
    return {"marks": marks, "portfolio": portfolio}


def build_portfolios(params: dict[str, Any], marks: dict[str, Any]) -> dict[str, Any]:
    start = float(params["portfolio"]["starting_cash_usd"])
    halt = float(params["portfolio"]["drawdown_halt"])
    max_weight = float(params["portfolio"]["max_name_weight"])
    signals = sorted(all_signals(), key=lambda item: (item.get("entry_date") or item["signal_date"], item["id"]))
    buy_hold = []
    for signal in signals:
        mark = (marks.get("signals") or {}).get(signal["id"]) or {}
        buy_hold.append(
            {
                "id": signal["id"],
                "ticker": signal["ticker"],
                "forward_return": mark.get("forward_return"),
                "max_gain": mark.get("max_gain"),
                "max_drawdown": mark.get("max_drawdown"),
            }
        )

    # Restricted paper book: walk signal entries in date order using recorded marks only.
    cash = start
    equity = start
    peak = start
    halted = False
    positions: dict[str, dict[str, Any]] = {}
    history = []
    if not signals:
        return {
            "generated_at": iso_now(),
            "starting_cash_usd": start,
            "restricted": {
                "equity": start,
                "total_return": 0.0,
                "max_drawdown": 0.0,
                "halted": False,
                "positions": [],
                "note": "No qualifying buy signals have been recorded yet. The paper book remains in cash.",
            },
            "buy_and_hold": {
                "signals": buy_hold,
                "average_return": None,
                "win_rate": None,
                "best": None,
                "worst": None,
                "multiples": {"2x": 0, "5x": 0, "10x": 0, "50x": 0, "100x": 0},
            },
            "policy": params["portfolio"],
        }

    # Mark-to-market using each signal's latest forward return as a simple since-entry multiple.
    # This is a current snapshot, not a rewritten historical equity path.
    invested = 0.0
    open_positions = []
    for signal in signals:
        mark = (marks.get("signals") or {}).get(signal["id"]) or {}
        ret = finite(mark.get("forward_return"))
        allocation = start * max_weight
        value = allocation * (1.0 + ret) if ret is not None else allocation
        invested += allocation
        open_positions.append(
            {
                "id": signal["id"],
                "ticker": signal["ticker"],
                "allocation": allocation,
                "value": value,
                "forward_return": ret,
            }
        )
    cash = max(0.0, start - invested)
    equity = cash + sum(item["value"] for item in open_positions)
    # Drawdown uses each position's recorded max drawdown as a conservative snapshot.
    worst_path = 0.0
    for signal in signals:
        mark = (marks.get("signals") or {}).get(signal["id"]) or {}
        dd = finite(mark.get("max_drawdown"))
        if dd is not None:
            worst_path = min(worst_path, dd)
    halted = worst_path <= -halt or (equity / start - 1.0) <= -halt
    returns = [finite(item.get("forward_return")) for item in buy_hold]
    known = [item for item in returns if item is not None]
    multiples = {"2x": 0, "5x": 0, "10x": 0, "50x": 0, "100x": 0}
    for item in known:
        multiple = 1.0 + item
        for label, threshold in (("2x", 2), ("5x", 5), ("10x", 10), ("50x", 50), ("100x", 100)):
            if multiple >= threshold:
                multiples[label] += 1
    best = max(buy_hold, key=lambda row: row["forward_return"] if row["forward_return"] is not None else -999, default=None)
    worst = min(buy_hold, key=lambda row: row["forward_return"] if row["forward_return"] is not None else 999, default=None)
    return {
        "generated_at": iso_now(),
        "starting_cash_usd": start,
        "restricted": {
            "equity": equity,
            "cash": cash,
            "total_return": equity / start - 1.0,
            "max_drawdown": worst_path,
            "halted": halted,
            "positions": open_positions,
            "note": params["portfolio"]["rule"],
        },
        "buy_and_hold": {
            "signals": buy_hold,
            "average_return": (sum(known) / len(known)) if known else None,
            "win_rate": (sum(1 for item in known if item > 0) / len(known)) if known else None,
            "best": best,
            "worst": worst,
            "multiples": multiples,
        },
        "policy": params["portfolio"],
    }


def next_executable_entry(bars: list[dict[str, Any]], signal_date: str, fee: float, slippage: float) -> dict[str, Any] | None:
    nxt = next_bar_after(bars, signal_date)
    if not nxt:
        return None
    raw = finite(nxt.get("open")) or finite(nxt.get("close"))
    if raw is None:
        return None
    fill = raw * (1.0 + slippage)
    return {
        "entry_date": nxt["date"],
        "raw_open": raw,
        "paper_entry_price": fill,
        "fee_rate": fee,
        "slippage_rate": slippage,
        "note": "Paper entry is the next regular-session open after the signal date, plus slippage. The fee is applied in return calculations.",
    }
