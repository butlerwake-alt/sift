#!/usr/bin/env python3
"""Server-side ingestion for repository_dispatch events small_cap_alert and small_cap_check.

    ingest.py alert --event "$GITHUB_EVENT_PATH" --push
    ingest.py check --event "$GITHUB_EVENT_PATH" --push
    ingest.py rebuild | verify

The event file is read from disk and never interpolated into a shell command. A rejected
record writes nothing, so the last good feed stays in place. Exit codes: 0 accepted or
duplicate, 2 rejected, 3 push failed.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from small_cap import feed, gitsync, schema  # type: ignore
else:
    from . import feed, gitsync, schema

MAX_EVENT_BYTES = 256 * 1024
ALERT_EVENT = "small_cap_alert"
CHECK_EVENT = "small_cap_check"


def unwrap_event(doc, expected_action: str, key: str):
    if not isinstance(doc, dict) or doc.get("action") != expected_action:
        raise ValueError(f"event type must be {expected_action}")
    payload = doc.get("client_payload")
    if not isinstance(payload, dict) or set(payload) != {key}:
        raise ValueError(f"client_payload must contain only '{key}'")
    return payload[key]


def read_event(path: str, expected_action: str, bare: bool, key: str):
    size = os.path.getsize(path)
    if size > MAX_EVENT_BYTES:
        raise ValueError(f"event is larger than {MAX_EVENT_BYTES} bytes")
    doc = json.loads(Path(path).read_text(encoding="utf-8"))
    return doc if bare else unwrap_event(doc, expected_action, key)


def apply_event(data_dir: Path, event_type: str, doc, *, preview: bool, policy: dict | None = None) -> dict:
    """The same validation and storage the workflow runs, for an already-parsed event. Prints nothing."""
    policy = policy or schema.load_policy()
    try:
        if event_type == ALERT_EVENT:
            return feed.ingest_alert(data_dir, unwrap_event(doc, ALERT_EVENT, "alert"), policy=policy, preview=preview)
        return feed.ingest_check(data_dir, unwrap_event(doc, CHECK_EVENT, "report"), policy=policy, preview=preview)
    except ValueError as exc:
        return {"result": "rejected", "id": None, "errors": [f"event: {exc}"], "changed": False}


def emit(result: dict) -> None:
    print(json.dumps(result, sort_keys=True))
    out = os.environ.get("GITHUB_OUTPUT")
    if out:
        with open(out, "a", encoding="utf-8") as fh:
            fh.write(f"result={result.get('result', '')}\n")
            fh.write(f"alert_id={result.get('id') or ''}\n")
            fh.write(f"changed={'true' if result.get('changed') else 'false'}\n")
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        lines = [f"### Small-cap ingestion: {result.get('result')}"]
        if result.get("id"):
            lines.append(f"- Alert ID: `{result['id']}`")
        for err in result.get("errors", []):
            lines.append(f"- Rejected: {err}")
        with open(summary, "a", encoding="utf-8") as fh:
            fh.write("\n".join(lines) + "\n")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["alert", "check", "rebuild", "verify"])
    ap.add_argument("--event", help="path to the repository_dispatch event JSON")
    ap.add_argument("--bare", action="store_true", help="the file holds the bare record, not a dispatch event (tests)")
    ap.add_argument("--data-dir", default=str(schema.DATA_DIR))
    ap.add_argument("--mode", choices=["production", "preview"], default="production")
    ap.add_argument("--push", action="store_true", help="commit and push with retry on a lost race")
    ap.add_argument("--repo", default=str(schema.ROOT))
    ap.add_argument("--remote", default="origin")
    ap.add_argument("--branch", default="main")
    args = ap.parse_args(argv)

    data_dir = Path(args.data_dir).resolve()
    preview = args.mode == "preview"
    if preview and data_dir == schema.DATA_DIR.resolve():
        print("preview mode cannot write the production data directory", file=sys.stderr)
        return 2
    policy = schema.load_policy()

    if args.command == "rebuild":
        print(json.dumps({"changed": feed.rebuild_feed(data_dir)}))
        return 0
    if args.command == "verify":
        problems = feed.verify_store(data_dir)
        for p in problems:
            print("PROBLEM:", p, file=sys.stderr)
        print(json.dumps({"ok": not problems, "problems": problems}))
        return 0 if not problems else 2

    if not args.event:
        ap.error("--event is required")
    key = "alert" if args.command == "alert" else "report"
    action = ALERT_EVENT if args.command == "alert" else CHECK_EVENT
    try:
        record = read_event(args.event, action, args.bare, key)
    except (OSError, ValueError) as exc:
        emit({"result": "rejected", "id": None, "errors": [f"event: {exc}"], "changed": False})
        return 2

    def apply():
        if args.command == "alert":
            res = feed.ingest_alert(data_dir, record, policy=policy, preview=preview)
        else:
            res = feed.ingest_check(data_dir, record, policy=policy, preview=preview)
        apply.result = res
        return res, res["changed"] and res["result"] in ("added", "duplicate", "recorded")

    apply.result = None
    if args.push:
        rel = os.path.relpath(data_dir, Path(args.repo).resolve())
        label = (record.get("id") if isinstance(record, dict) else None) or "check"
        message = f"Small-cap alerts: add {label}" if args.command == "alert" else "Small-cap alerts: record scanner check"
        try:
            _, sha = gitsync.sync_apply_push(Path(args.repo), args.remote, args.branch, apply, message, [rel])
        except gitsync.PushFailed as exc:
            print(str(exc), file=sys.stderr)
            return 3
        result = dict(apply.result)
        result["commit"] = sha
        if result["result"] == "duplicate" and sha is None:
            result["changed"] = False
    else:
        apply()
        result = apply.result
    emit(result)
    return 2 if result["result"] == "rejected" else 0


if __name__ == "__main__":
    sys.exit(main())
