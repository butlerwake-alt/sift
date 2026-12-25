from __future__ import annotations

from typing import Any

from .paths import CHARTS, DATA, REGISTRY
from .util import read_json, write_json

INDEX = DATA / "registry_index.json"
WATCHLIST = DATA / "watchlist.json"


def load_index() -> dict[str, Any]:
    return read_json(INDEX, {"schema_version": 1, "signals": []})


def load_signal(signal_id: str) -> dict[str, Any] | None:
    return read_json(REGISTRY / f"{signal_id}.json")


def all_signals() -> list[dict[str, Any]]:
    rows = []
    if not REGISTRY.exists():
        return rows
    for path in sorted(REGISTRY.glob("sbs_*.json")):
        item = read_json(path)
        if item:
            rows.append(item)
    return rows


def ticker_has_signal(ticker: str) -> bool:
    ticker = ticker.upper()
    return any(item.get("ticker") == ticker for item in all_signals())


def append_signal(record: dict[str, Any]) -> dict[str, Any]:
    """Write a new immutable signal. Existing ids and original entry prices are never rewritten."""
    REGISTRY.mkdir(parents=True, exist_ok=True)
    path = REGISTRY / f"{record['id']}.json"
    if path.exists():
        existing = read_json(path)
        if existing != record:
            raise ValueError(f"refusing to rewrite stored signal {record['id']}")
        return existing
    write_json(path, record)
    index = load_index()
    ids = {item["id"] for item in index.get("signals") or []}
    if record["id"] not in ids:
        index.setdefault("signals", []).append(
            {
                "id": record["id"],
                "ticker": record["ticker"],
                "signal_date": record["signal_date"],
                "model_version": record["model_version"],
            }
        )
        index["signals"].sort(key=lambda item: (item["signal_date"], item["id"]), reverse=True)
        write_json(INDEX, index)
    return record


def write_marks(marks: dict[str, Any]) -> None:
    write_json(DATA / "marks.json", marks)


def write_chart(signal_id: str, chart: dict[str, Any]) -> None:
    write_json(CHARTS / f"{signal_id}.json", chart)


def write_watchlist(payload: dict[str, Any]) -> None:
    write_json(WATCHLIST, payload)


def verify_store() -> list[str]:
    errors = []
    index = load_index()
    seen = set()
    for item in all_signals():
        sid = item.get("id")
        if not sid:
            errors.append("signal missing id")
            continue
        if sid in seen:
            errors.append(f"duplicate signal id {sid}")
        seen.add(sid)
        for field in (
            "company",
            "ticker",
            "industry",
            "signal_datetime",
            "signal_price",
            "opportunity_score",
            "model_version",
            "reason",
            "sources",
        ):
            if item.get(field) in (None, "", []):
                errors.append(f"{sid} missing {field}")
        if item.get("entry_pending"):
            if item.get("paper_entry_price") is not None:
                errors.append(f"{sid} pending entry already has a fill")
        elif item.get("paper_entry_price") is None:
            errors.append(f"{sid} missing paper_entry_price")
        elif item.get("original_paper_entry_price") not in (None, item.get("paper_entry_price")):
            errors.append(f"{sid} original entry price mismatch")
    indexed = {item["id"] for item in index.get("signals") or []}
    if indexed != seen:
        errors.append("registry index does not match stored signal files")
    return errors


def fill_pending_entry(signal_id: str, fill: dict) -> dict:
    """Record the first executable paper entry. Later updates cannot change it."""
    path = REGISTRY / f"{signal_id}.json"
    record = read_json(path)
    if not record:
        raise ValueError(f"unknown signal {signal_id}")
    if record.get("paper_entry_price") is not None:
        return record
    record["paper_entry_price"] = fill["paper_entry_price"]
    record["original_paper_entry_price"] = fill["paper_entry_price"]
    record["entry_date"] = fill["entry_date"]
    record["entry_pending"] = False
    record["status"] = "tracking"
    write_json(path, record)
    return record

