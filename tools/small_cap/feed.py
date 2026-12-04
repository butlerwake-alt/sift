"""Alert store and public feed.

Layout (all under the GitHub Pages publish directory, which is the repository root):

    data/small_cap_alerts/alerts/<id>.json   one immutable canonical record per alert (history)
    data/small_cap_alerts/feed.json          derived index, newest first, rebuilt from the records
    data/small_cap_alerts/last_check.json    written only from a real scanner run report

The feed is always rebuilt from the record files, so two ingestions that touch different
alerts can never overwrite each other, and replaying an alert cannot create a second card.
"""
from __future__ import annotations

import contextlib
import fcntl
import hashlib
import json
import os
import re
import tempfile
from pathlib import Path

from . import schema

FEED_NAME = "feed.json"
CHECK_NAME = "last_check.json"
NO_CHECK = {"schema_version": 1, "checked_at": None, "scanner_id": None}
SCANNER_ID_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{2,39}$")


class StoreError(Exception):
    pass


@contextlib.contextmanager
def store_lock(data_dir: Path):
    """Serialise writers on one data directory so a feed rebuild can never miss a record written a moment earlier."""
    key = hashlib.sha256(str(Path(data_dir).resolve()).encode()).hexdigest()[:16]
    with open(Path(tempfile.gettempdir()) / f"small-cap-store-{key}.lock", "w") as fh:
        fcntl.flock(fh, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(fh, fcntl.LOCK_UN)


def alerts_dir(data_dir: Path) -> Path:
    return Path(data_dir) / "alerts"


def write_atomic(path: Path, text: str) -> bool:
    """Write text to path via rename. Returns True when the file content changed."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and path.read_text(encoding="utf-8") == text:
        return False
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=path.name + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise
    return True


def dumps(doc) -> str:
    return json.dumps(doc, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def load_records(data_dir: Path) -> list[dict]:
    out = []
    folder = alerts_dir(data_dir)
    if not folder.is_dir():
        return out
    for path in sorted(folder.glob("*.json")):
        try:
            record = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise StoreError(f"{path.name}: unreadable ({exc})") from exc
        if not isinstance(record, dict) or record.get("id") != path.stem or not schema.ID_RE.match(path.stem):
            raise StoreError(f"{path.name}: file name and id disagree")
        if record.get("schema_version") != schema.SCHEMA_VERSION:
            raise StoreError(f"{path.name}: unsupported schema_version")
        missing = schema.REQUIRED_KEYS - set(record)
        if missing:
            raise StoreError(f"{path.name}: missing {sorted(missing)}")
        out.append(record)
    return out


def sort_newest_first(records: list[dict]) -> list[dict]:
    return sorted(records, key=lambda r: (r["published_at"], r["id"]), reverse=True)


def build_feed_doc(records: list[dict]) -> dict:
    ordered = sort_newest_first(records)
    return {
        "schema_version": schema.SCHEMA_VERSION,
        "alert_count": len(ordered),
        "last_alert_published_at": ordered[0]["published_at"] if ordered else None,
        "alerts": ordered,
    }


def rebuild_feed(data_dir: Path) -> bool:
    """Rebuild feed.json from the record files. Returns True if the file changed.

    Raises before touching the existing feed when any record is unreadable, so the last
    good feed stays in place.
    """
    with store_lock(data_dir):
        return _rebuild_locked(data_dir)


def _rebuild_locked(data_dir: Path) -> bool:
    records = load_records(data_dir)
    text = dumps(build_feed_doc(records))
    parsed = json.loads(text)
    if [a["id"] for a in parsed["alerts"]] != [r["id"] for r in sort_newest_first(records)]:
        raise StoreError("feed self-check failed")
    return write_atomic(Path(data_dir) / FEED_NAME, text)


def ingest_alert(data_dir: Path, alert, *, policy: dict | None = None, preview: bool = False, now=None) -> dict:
    with store_lock(data_dir):
        return _ingest_alert_locked(data_dir, alert, policy, preview, now)


def _ingest_alert_locked(data_dir: Path, alert, policy, preview, now) -> dict:
    """Validate and store one alert. Returns {result, id, errors, changed}.

    result is "added", "duplicate" or "rejected". A rejected record writes nothing.
    """
    policy = policy or schema.load_policy()
    data_dir = Path(data_dir)
    errors = schema.validate_alert(alert, policy, preview=preview, now=now)
    alert_id = alert.get("id") if isinstance(alert, dict) else None
    if errors:
        return {"result": "rejected", "id": alert_id if isinstance(alert_id, str) else None, "errors": errors, "changed": False}
    path = alerts_dir(data_dir) / f"{alert_id}.json"
    changed = False
    if path.exists():
        existing = json.loads(path.read_text(encoding="utf-8"))
        if schema.canonical_json(existing) != schema.canonical_json(alert):
            return {"result": "rejected", "id": alert_id, "changed": False,
                    "errors": ["id: an alert with this id already exists with different content; send a Follow-up or Risk Update with a new id instead"]}
        result = "duplicate"
    else:
        write_atomic(path, dumps(alert))
        changed = True
        result = "added"
    try:
        changed = _rebuild_locked(data_dir) or changed
    except StoreError as exc:
        if result == "added":
            path.unlink()
        return {"result": "rejected", "id": alert_id, "errors": [f"store: {exc}"], "changed": False}
    return {"result": result, "id": alert_id, "errors": [], "changed": changed}


def validate_check_report(report, policy: dict, *, preview: bool = False, now=None) -> list[str]:
    now = now or schema.now_utc()
    errors = []
    allowed = {"schema_version", "scanner_id", "checked_at", "run_id", "candidates_reviewed", "alerts_submitted", "policy_version"}
    if not isinstance(report, dict):
        return ["report: must be an object"]
    for key in sorted(set(report) - allowed):
        errors.append(f"{key}: is not a recognised field")
    for key in sorted(allowed - set(report) - {"run_id"}):
        errors.append(f"{key}: is required")
    if errors:
        return errors
    if report["schema_version"] != schema.SCHEMA_VERSION:
        errors.append("schema_version: unsupported")
    sid = report["scanner_id"]
    if not isinstance(sid, str) or not SCANNER_ID_RE.match(sid):
        errors.append("scanner_id: must be 3-40 characters of a-z, 0-9, dot, dash or underscore")
    elif not preview and sid.startswith(("preview", "test", "fixture")):
        errors.append("scanner_id: preview and test scanners cannot report a production check")
    if not isinstance(report["checked_at"], str) or not schema.TS_RE.match(report["checked_at"]):
        errors.append("checked_at: must be a UTC timestamp")
    else:
        when = schema.parse_ts(report["checked_at"])
        if (when - now).total_seconds() > policy["thresholds"]["max_future_skew_minutes"] * 60:
            errors.append("checked_at: is in the future")
    for key in ("candidates_reviewed", "alerts_submitted"):
        if not isinstance(report[key], int) or isinstance(report[key], bool) or report[key] < 0:
            errors.append(f"{key}: must be a non-negative integer")
    if "run_id" in report and not (isinstance(report["run_id"], str) and re.fullmatch(r"[A-Za-z0-9._:/-]{1,80}", report["run_id"])):
        errors.append("run_id: must be 1-80 URL-safe characters")
    return errors


def ingest_check(data_dir: Path, report, *, policy: dict | None = None, preview: bool = False, now=None) -> dict:
    with store_lock(data_dir):
        return _ingest_check_locked(data_dir, report, policy, preview, now)


def _ingest_check_locked(data_dir: Path, report, policy, preview, now) -> dict:
    policy = policy or schema.load_policy()
    now = now or schema.now_utc()
    path = Path(data_dir) / CHECK_NAME
    errors = validate_check_report(report, policy, preview=preview, now=now)
    if errors:
        return {"result": "rejected", "errors": errors, "changed": False}
    previous = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    if previous.get("checked_at"):
        old = schema.parse_ts(previous["checked_at"])
        new = schema.parse_ts(report["checked_at"])
        if new <= old:
            return {"result": "stale", "errors": [], "changed": False}
        gap = (new - old).total_seconds() / 60
        if gap < policy["thresholds"]["min_check_commit_interval_minutes"]:
            return {"result": "throttled", "errors": [], "changed": False}
    changed = write_atomic(path, dumps(report))
    return {"result": "recorded", "errors": [], "changed": changed}


def reset_check(data_dir: Path) -> None:
    write_atomic(Path(data_dir) / CHECK_NAME, dumps(NO_CHECK))


def verify_store(data_dir: Path) -> list[str]:
    """Production integrity check used by the nightly publish and CI."""
    problems = []
    check_path = Path(data_dir) / CHECK_NAME
    if check_path.exists():
        try:
            doc = json.loads(check_path.read_text(encoding="utf-8"))
            if doc.get("checked_at") is not None:
                problems += [f"last_check.json: {e}" for e in validate_check_report(doc, schema.load_policy(), preview=False)]
        except ValueError as exc:
            problems.append(f"last_check.json is unreadable: {exc}")
    policy = schema.load_policy()
    try:
        records = load_records(data_dir)
    except StoreError as exc:
        return [str(exc)]
    for record in records:
        if "preview_fixture" in record:
            problems.append(f"{record['id']}: preview fixture in production data")
        urls = [e["url"] for e in record.get("evidence", [])]
        for block in ("market_cap", "price_at_alert", "price_move", "volume_liquidity", "financing"):
            src = (record.get(block) or {}).get("source")
            if src and src.get("url"):
                urls.append(src["url"])
        for url in urls:
            problem = schema.url_problem(url, policy, False)
            if problem:
                problems.append(f"{record['id']}: unsafe url {url!r} {problem}")
    feed_path = Path(data_dir) / FEED_NAME
    if not feed_path.exists():
        problems.append("feed.json is missing")
    else:
        try:
            feed = json.loads(feed_path.read_text(encoding="utf-8"))
            if [a["id"] for a in feed["alerts"]] != [r["id"] for r in sort_newest_first(records)]:
                problems.append("feed.json does not match the alert records")
        except (ValueError, KeyError, TypeError) as exc:
            problems.append(f"feed.json is unreadable: {exc}")
    return problems
