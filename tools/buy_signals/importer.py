from __future__ import annotations

import json
from typing import Any

from .paths import DATA
from .registry import all_signals, append_signal, ticker_has_signal
from .util import TICKER_RE, https_url_ok, iso_now, read_json, write_json

REQUIRED = [
    "schema_version",
    "source",
    "ticker",
    "company",
    "industry",
    "signal_type",
    "opportunity_score",
    "reason",
    "sources",
    "risks",
]


def validate_payload(payload: dict[str, Any], params: dict[str, Any]) -> list[str]:
    errors = []
    if not isinstance(payload, dict):
        return ["payload must be a JSON object"]
    extra = set(payload) - set(REQUIRED) - {
        "model_version",
        "as_of",
        "exchange",
        "imported_score",
        "alert_id",
    }
    if extra:
        errors.append("unknown fields: " + ", ".join(sorted(extra)))
    for field in REQUIRED:
        if payload.get(field) in (None, "", []):
            errors.append(f"missing {field}")
    if payload.get("schema_version") != 1:
        errors.append("schema_version must be 1")
    ticker = str(payload.get("ticker") or "").upper()
    if not TICKER_RE.match(ticker):
        errors.append("ticker format is invalid")
    if payload.get("signal_type") not in {"buy", "watchlist"}:
        errors.append("signal_type must be buy or watchlist")
    try:
        score = float(payload.get("opportunity_score"))
        if score < 0 or score > 100:
            errors.append("opportunity_score must be between 0 and 100")
    except (TypeError, ValueError):
        errors.append("opportunity_score must be numeric")
    sources = payload.get("sources") or []
    if not isinstance(sources, list) or not sources:
        errors.append("at least one source is required")
    else:
        blocked = params.get("blocked_source_hosts") or []
        usable = 0
        for source in sources:
            url = (source or {}).get("url") if isinstance(source, dict) else None
            if not url or not https_url_ok(url, blocked):
                errors.append("every source must be an https URL from a non-social host")
            else:
                usable += 1
        if usable == 0:
            errors.append("social or promotional sources alone cannot support a signal")
    if payload.get("source") not in {"chatgpt_early_ai_stock_alerts", "sift_scanner", "manual_review"}:
        errors.append("source is not an accepted importer source")
    text = json.dumps(payload).lower()
    for banned in ("guaranteed", "risk-free", "get rich", "100x"):
        if banned in text:
            errors.append("promotional language is not accepted")
    return errors


def import_payload(payload: dict[str, Any], params: dict[str, Any], persist: bool = True) -> dict[str, Any]:
    errors = validate_payload(payload, params)
    log = read_json(DATA / "import_log.json", {"schema_version": 1, "events": []})
    event = {
        "at": iso_now(),
        "ticker": str(payload.get("ticker") or "").upper(),
        "source": payload.get("source"),
        "errors": errors,
        "result": "rejected" if errors else "accepted_for_review",
    }
    if errors:
        log["events"].append(event)
        if persist:
            write_json(DATA / "import_log.json", log)
        return {"ok": False, "errors": errors, "event": event}

    ticker = payload["ticker"].upper()
    duplicate = ticker_has_signal(ticker)
    event["duplicate_ticker"] = duplicate
    # Imported alerts never become permanent buy signals by themselves.
    # The SIFT scanner must rescore the name and apply the buy gates.
    event["result"] = "duplicate" if duplicate else "queued_for_sift_rescore"
    event["note"] = (
        "The imported alert is stored for review. A permanent buy signal is recorded only after the SIFT scanner "
        "verifies price, filings, liquidity, financial health, and the active scoring model."
    )
    log["events"].append(event)
    queue = read_json(DATA / "import_queue.json", {"schema_version": 1, "items": []})
    queue["items"].append({"received_at": event["at"], "payload": payload, "duplicate": duplicate})
    if persist:
        write_json(DATA / "import_log.json", log)
        write_json(DATA / "import_queue.json", queue)
    return {"ok": True, "errors": [], "event": event, "queued": True}


def existing_ids() -> set[str]:
    return {item["id"] for item in all_signals()}
