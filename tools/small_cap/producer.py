#!/usr/bin/env python3
"""The single authoritative small-cap alert producer.

One canonical record per alert drives both outputs:

  * a private notification generated from the record (ntfy or Telegram, or a preview file), and
  * publication: the same record is sent to SIFT as a repository_dispatch event named
    small_cap_alert, with the alert under client_payload.alert.

A ledger entry per alert keeps delivery and publication status separately, so either step
retries on its own. Retrying never sends a second notification once one is recorded as sent
and never creates a second card, because ingestion is idempotent on the alert id.

    producer.py run --scanner-cmd "python path/to/scanner.py"   # scheduled entry point
    producer.py submit --alert alert.json                        # submit one record by hand
    producer.py retry | status | resend --id ID

Secrets come from the environment only:
    SMALL_CAP_NTFY_URL [SMALL_CAP_NTFY_TOKEN]             ntfy topic URL (keep the topic name secret)
    SMALL_CAP_TELEGRAM_BOT_TOKEN, SMALL_CAP_TELEGRAM_CHAT_ID
    SIFT_DISPATCH_TOKEN                                    token allowed to create repository_dispatch events
                                                           (falls back to GITHUB_TOKEN inside Actions)
"""
from __future__ import annotations

import argparse
import contextlib
import http.client
import json
import os
import shlex
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from small_cap import feed, gitsync, ingest, schema  # type: ignore
else:
    from . import feed, gitsync, ingest, schema

MAX_DISPATCH_BYTES = 60_000
AMBIGUOUS_AFTER_SECONDS = 15 * 60
REDISPATCH_AFTER_SECONDS = 20 * 60
HTTP_TIMEOUT = 20


class DeliveryError(Exception):
    def __init__(self, message: str, ambiguous: bool = False):
        super().__init__(message)
        self.ambiguous = ambiguous


def now_iso() -> str:
    return schema.iso(schema.now_utc())


# ---------------------------------------------------------------- notification

def build_notification(record: dict, policy: dict, base_url: str | None = None) -> dict:
    """Private notification text generated only from the canonical record."""
    base = base_url or policy["site_base_url"]
    types = {t["id"]: t["label"] for t in policy["alert_types"]}
    link = schema.permalink(record["id"], base)
    title = f"{types[record['alert_type']]}: {record['ticker']} - {record['headline']}"[:200]
    lines = [
        f"{record['company']} ({record['exchange']}: {record['ticker']})  |  {policy['timing_labels'][record['timing']]}",
        "",
        f"What changed: {record['what_changed']}",
        f"Already moved: {record['already_moved']}",
        f"Why now: {record['why_now']}",
        "",
        f"Alert ID: {record['id']}",
        f"SIFT: {link}",
        "Educational research, not financial advice.",
    ]
    return {"alert_id": record["id"], "title": title, "body": "\n".join(lines), "link": link}


def _post(url: str, data: bytes, headers: dict, method="POST") -> bytes:
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=HTTP_TIMEOUT) as resp:
            return resp.read()
    except urllib.error.HTTPError as exc:
        raise DeliveryError(f"HTTP {exc.code}", ambiguous=False) from None
    except (socket.timeout, TimeoutError, ConnectionResetError, http.client.RemoteDisconnected) as exc:
        raise DeliveryError(f"no confirmation: {type(exc).__name__}", ambiguous=True) from None
    except urllib.error.URLError as exc:
        reason = exc.reason
        if isinstance(reason, (socket.timeout, TimeoutError, ConnectionResetError)):
            raise DeliveryError(f"no confirmation: {type(reason).__name__}", ambiguous=True) from None
        raise DeliveryError(f"could not connect: {type(reason).__name__}", ambiguous=False) from None


class NtfyChannel:
    name = "ntfy"
    def __init__(self, url: str, token: str | None):
        self.url, self.token = url, token

    def send(self, note: dict) -> None:
        headers = {"Title": note["title"].encode("ascii", "replace").decode(), "Click": note["link"], "Tags": "chart_with_upwards_trend",
                   "Content-Type": "text/plain; charset=utf-8"}
        if self.token:
            headers["Authorization"] = "Bearer " + self.token
        _post(self.url, note["body"].encode("utf-8"), headers)


class TelegramChannel:
    name = "telegram"
    def __init__(self, bot_token: str, chat_id: str, api_base: str | None = None):
        self.bot_token, self.chat_id = bot_token, chat_id
        self.api_base = (api_base or "https://api.telegram.org").rstrip("/")

    def send(self, note: dict) -> None:
        payload = json.dumps({"chat_id": self.chat_id, "text": note["title"] + "\n\n" + note["body"], "disable_web_page_preview": True})
        _post(f"{self.api_base}/bot{self.bot_token}/sendMessage", payload.encode("utf-8"), {"Content-Type": "application/json"})


class PreviewChannel:
    """Writes the exact private message to a file. For previews and tests only."""
    name = "preview"
    def __init__(self, directory: Path):
        self.directory = Path(directory)

    def send(self, note: dict) -> None:
        self.directory.mkdir(parents=True, exist_ok=True)
        feed.write_atomic(self.directory / f"{note['alert_id']}.json", feed.dumps(note))


def select_channel(choice: str, preview_dir: Path | None, env=None):
    env = os.environ if env is None else env
    if choice in ("auto", "ntfy") and env.get("SMALL_CAP_NTFY_URL"):
        return NtfyChannel(env["SMALL_CAP_NTFY_URL"], env.get("SMALL_CAP_NTFY_TOKEN"))
    if choice in ("auto", "telegram") and env.get("SMALL_CAP_TELEGRAM_BOT_TOKEN") and env.get("SMALL_CAP_TELEGRAM_CHAT_ID"):
        return TelegramChannel(env["SMALL_CAP_TELEGRAM_BOT_TOKEN"], env["SMALL_CAP_TELEGRAM_CHAT_ID"], env.get("SMALL_CAP_TELEGRAM_API_BASE"))
    if choice == "preview":
        if not preview_dir:
            raise SystemExit("--preview-dir is required with --channel preview")
        return PreviewChannel(preview_dir)
    return None


# ---------------------------------------------------------------- publication

class DispatchPublisher:
    """Sends repository_dispatch event small_cap_alert through the GitHub REST API."""
    def __init__(self, repo: str, token: str, api_url: str | None = None):
        self.repo, self.token = repo, token
        self.api = (api_url or "https://api.github.com").rstrip("/")

    def send(self, event_type: str, payload: dict) -> None:
        body = json.dumps({"event_type": event_type, "client_payload": payload}).encode("utf-8")
        if len(body) > MAX_DISPATCH_BYTES:
            raise DeliveryError("record is too large for a repository_dispatch payload")
        headers = {"Authorization": "Bearer " + self.token, "Accept": "application/vnd.github+json",
                   "X-GitHub-Api-Version": "2022-11-28", "Content-Type": "application/json", "User-Agent": "sift-small-cap-producer"}
        _post(f"{self.api}/repos/{self.repo}/dispatches", body, headers)


class LocalIngestPublisher:
    """Preview only: runs the same ingestion code as the workflow against a preview data directory."""
    def __init__(self, data_dir: Path):
        self.data_dir = Path(data_dir)

    def send(self, event_type: str, payload: dict) -> None:
        result = ingest.apply_event(self.data_dir, event_type, {"action": event_type, "client_payload": payload}, preview=True)
        if result["result"] == "rejected":
            raise DeliveryError("ingestion rejected the event: " + "; ".join(result["errors"]))


def live_feed_ids(feed_url: str) -> set[str]:
    req = urllib.request.Request(f"{feed_url}?cb={int(time.time())}", headers={"Cache-Control": "no-cache", "User-Agent": "sift-small-cap-producer"})
    with urllib.request.urlopen(req, timeout=HTTP_TIMEOUT) as resp:
        doc = json.loads(resp.read().decode("utf-8"))
    return {a["id"] for a in doc.get("alerts", [])}


# ---------------------------------------------------------------- ledger

class Ledger:
    def __init__(self, directory: Path, persist=None):
        self.dir = Path(directory)
        self.dir.mkdir(parents=True, exist_ok=True)
        self.persist = persist or (lambda message: None)

    @contextlib.contextmanager
    def lock(self):
        """One producer at a time per ledger, so two overlapping runs cannot both notify for the same alert."""
        with feed.store_lock(self.dir):
            yield

    def path(self, alert_id: str) -> Path:
        if not schema.ID_RE.match(alert_id):
            raise ValueError("bad alert id")
        return self.dir / f"{alert_id}.json"

    def load(self, alert_id: str):
        p = self.path(alert_id)
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None

    def save(self, entry: dict, message: str) -> None:
        feed.write_atomic(self.path(entry["id"]), feed.dumps(entry))
        self.persist(message)

    def all(self) -> list[dict]:
        return [json.loads(p.read_text(encoding="utf-8")) for p in sorted(self.dir.glob("sca_*.json"))]


def new_entry(record: dict) -> dict:
    return {
        "id": record["id"], "record": record, "created_at": now_iso(),
        "delivery": {"status": "pending", "channel": None, "attempts": 0, "last_attempt_at": None, "sent_at": None, "last_error": None},
        "publication": {"status": "pending", "attempts": 0, "dispatched_at": None, "confirmed_at": None, "last_error": None},
    }


def seconds_since(ts: str | None) -> float:
    if not ts:
        return float("inf")
    return (schema.now_utc() - schema.parse_ts(ts)).total_seconds()


class Producer:
    def __init__(self, ledger: Ledger, policy: dict, channel, publisher, *, preview: bool, feed_url: str | None, base_url: str | None = None):
        self.ledger, self.policy, self.channel, self.publisher = ledger, policy, channel, publisher
        self.preview, self.feed_url = preview, feed_url
        self.base_url = base_url
        self.log: list[str] = []

    def say(self, msg: str) -> None:
        self.log.append(msg)
        print(msg, file=sys.stderr)

    def finalize(self, candidate: dict) -> dict:
        """Fill producer-owned fields when absent; timing is always recomputed from the price move."""
        rec = json.loads(json.dumps(candidate))
        rec.setdefault("schema_version", schema.SCHEMA_VERSION)
        rec.setdefault("policy_version", self.policy["policy_version"])
        try:
            rec["timing"] = schema.compute_timing(rec, self.policy)
            rec.setdefault("published_at", now_iso())
            if "id" not in rec:
                primary = next(e for e in rec["evidence"] if e["kind"] != "other_public")
                rec["id"] = schema.make_id(rec["ticker"], rec["alert_type"], rec["evidence_public_at"], primary["url"])
        except (KeyError, TypeError, StopIteration, AttributeError):
            pass
        return rec

    def submit(self, candidate: dict) -> dict:
        with self.ledger.lock():
            return self._submit_locked(candidate)

    def _submit_locked(self, candidate: dict) -> dict:
        record = self.finalize(candidate) if isinstance(candidate, dict) else candidate
        errors = schema.validate_alert(record, self.policy, preview=self.preview)
        if errors:
            return {"result": "rejected", "id": record.get("id") if isinstance(record, dict) else None, "errors": errors}
        existing = self.ledger.load(record["id"])
        if existing:
            if schema.canonical_json(existing["record"]) != schema.canonical_json(record):
                return {"result": "rejected", "id": record["id"], "errors": ["id already queued with different content"]}
            return {"result": "duplicate", "id": record["id"], "errors": []}
        self.ledger.save(new_entry(record), f"Queue {record['id']}")
        return {"result": "queued", "id": record["id"], "errors": []}

    # -- steps ---------------------------------------------------------
    def deliver(self, entry: dict, *, force: bool = False) -> None:
        d = entry["delivery"]
        if d["status"] == "sent":
            return
        if d["status"] in ("attempting", "unknown") and not force:
            if d["status"] == "attempting" and seconds_since(d["last_attempt_at"]) > AMBIGUOUS_AFTER_SECONDS:
                d["status"], d["last_error"] = "unknown", "previous attempt never recorded an outcome; resend manually to avoid a duplicate"
                self.ledger.save(entry, f"Delivery needs review {entry['id']}")
            return
        if self.channel is None:
            d["last_error"] = "no private delivery channel is configured yet"
            return
        note = build_notification(entry["record"], self.policy, self.base_url)
        d.update(status="attempting", channel=self.channel.name, last_attempt_at=now_iso(), attempts=d["attempts"] + 1, last_error=None)
        self.ledger.save(entry, f"Delivering {entry['id']}")
        try:
            self.channel.send(note)
        except DeliveryError as exc:
            d["last_error"] = str(exc)
            d["status"] = "unknown" if exc.ambiguous else "failed"
            self.say(f"delivery {d['status']} for {entry['id']}: {exc}")
        else:
            d.update(status="sent", sent_at=now_iso(), last_error=None)
            self.say(f"delivered {entry['id']} via {self.channel.name}")
        self.ledger.save(entry, f"Delivery {d['status']} {entry['id']}")

    def publish(self, entry: dict) -> None:
        p = entry["publication"]
        if p["status"] == "published":
            return
        if p["status"] == "dispatched":
            self.confirm(entry)
            if p["status"] != "failed":
                return
        if self.publisher is None:
            p["last_error"] = "no publisher configured (set SIFT_DISPATCH_TOKEN or run inside Actions)"
            return
        p["attempts"] += 1
        try:
            self.publisher.send(ingest.ALERT_EVENT, {"alert": entry["record"]})
        except DeliveryError as exc:
            p.update(status="failed", last_error=str(exc))
            self.say(f"publication failed for {entry['id']}: {exc}")
        else:
            p.update(status="dispatched", dispatched_at=now_iso(), last_error=None)
            self.say(f"dispatched {entry['id']}")
            if self.preview and isinstance(self.publisher, LocalIngestPublisher):
                p.update(status="published", confirmed_at=now_iso())
        self.ledger.save(entry, f"Publication {p['status']} {entry['id']}")
        if p["status"] == "dispatched":
            self.confirm(entry)

    def confirm(self, entry: dict) -> None:
        p = entry["publication"]
        if p["status"] != "dispatched" or not self.feed_url:
            return
        try:
            live = entry["id"] in live_feed_ids(self.feed_url)
        except (OSError, ValueError):
            live = False
        if live:
            p.update(status="published", confirmed_at=now_iso(), last_error=None)
            self.ledger.save(entry, f"Confirmed live {entry['id']}")
        elif seconds_since(p["dispatched_at"]) > REDISPATCH_AFTER_SECONDS:
            p.update(status="failed", last_error="dispatched but not live after 20 minutes; will dispatch again")
            self.ledger.save(entry, f"Publication stalled {entry['id']}")

    def process_all(self, *, resend: str | None = None) -> None:
        with self.ledger.lock():
            self._process_locked(resend)

    def _process_locked(self, resend) -> None:
        for entry in self.ledger.all():
            force = resend == entry["id"]
            try:
                self.deliver(entry, force=force)
            except Exception as exc:  # one failing step never blocks the other
                self.say(f"delivery step error for {entry['id']}: {type(exc).__name__}")
            try:
                self.publish(entry)
            except Exception as exc:
                self.say(f"publication step error for {entry['id']}: {type(exc).__name__}")

    def status(self) -> list[dict]:
        return [{"id": e["id"], "delivery": e["delivery"]["status"], "publication": e["publication"]["status"],
                 "delivery_error": e["delivery"]["last_error"], "publication_error": e["publication"]["last_error"]} for e in self.ledger.all()]


# ---------------------------------------------------------------- scanner

def run_scanner(cmd: str) -> dict:
    proc = subprocess.run(shlex.split(cmd), capture_output=True, text=True, timeout=600)
    if proc.returncode != 0:
        raise RuntimeError(f"scanner exited {proc.returncode}")
    doc = json.loads(proc.stdout)
    if not isinstance(doc, dict) or not isinstance(doc.get("candidates"), list):
        raise RuntimeError("scanner output must be an object with a candidates list")
    return doc


def report_check(producer: Producer, scan: dict, submitted: int) -> None:
    report = {"schema_version": schema.SCHEMA_VERSION, "policy_version": producer.policy["policy_version"],
              "scanner_id": scan.get("scanner_id"), "checked_at": scan.get("checked_at"),
              "candidates_reviewed": scan.get("candidates_reviewed", len(scan["candidates"])), "alerts_submitted": submitted}
    if scan.get("run_id"):
        report["run_id"] = scan["run_id"]
    errors = feed.validate_check_report(report, producer.policy, preview=producer.preview)
    if errors:
        producer.say("scanner check report not sent: " + "; ".join(errors))
        return
    if producer.publisher is None:
        producer.say("scanner check report not sent: no publisher configured")
        return
    try:
        producer.publisher.send(ingest.CHECK_EVENT, {"report": report})
        producer.say("scanner check reported")
    except DeliveryError as exc:
        producer.say(f"scanner check report failed: {exc}")


def git_persist(repo: Path, remote: str, branch: str):
    def persist(message: str) -> None:
        git = gitsync.git
        git(repo, "add", "-A")
        if git(repo, "diff", "--cached", "--quiet", check=False).returncode == 0:
            return
        git(repo, *gitsync._identity_args(), "commit", "--quiet", "-m", message)
        for attempt in range(6):
            if git(repo, "push", "--quiet", remote, f"HEAD:refs/heads/{branch}", check=False).returncode == 0:
                return
            git(repo, "fetch", "--quiet", remote, branch)
            git(repo, *gitsync._identity_args(), "rebase", "--quiet", "FETCH_HEAD")
            time.sleep(0.3 * (attempt + 1))
        raise gitsync.PushFailed("ledger push failed")
    return persist


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["run", "submit", "retry", "status", "resend"])
    ap.add_argument("--alert", help="record file for submit")
    ap.add_argument("--id", help="alert id for resend")
    ap.add_argument("--scanner-cmd", default=os.environ.get("SMALL_CAP_SCANNER_CMD"))
    ap.add_argument("--ledger-dir", default=os.environ.get("SMALL_CAP_LEDGER_DIR", "small_cap_ledger"))
    ap.add_argument("--mode", choices=["production", "preview"], default="production")
    ap.add_argument("--channel", choices=["auto", "ntfy", "telegram", "preview"], default="auto")
    ap.add_argument("--preview-dir", help="where the preview channel writes private messages")
    ap.add_argument("--preview-data-dir", help="preview mode: data directory for local ingestion")
    ap.add_argument("--persist-git", action="store_true", help="commit the ledger directory to --state-branch after each change")
    ap.add_argument("--state-repo", help="git work tree that contains the ledger directory")
    ap.add_argument("--remote", default="origin")
    ap.add_argument("--state-branch", default="small-cap-state")
    ap.add_argument("--feed-url", default=os.environ.get("SMALL_CAP_FEED_URL"))
    ap.add_argument("--base-url", default=os.environ.get("SMALL_CAP_BASE_URL"))
    args = ap.parse_args(argv)

    policy = schema.load_policy()
    preview = args.mode == "preview"
    persist = git_persist(Path(args.state_repo), args.remote, args.state_branch) if args.persist_git else None
    ledger = Ledger(Path(args.ledger_dir), persist)
    channel = select_channel(args.channel, Path(args.preview_dir) if args.preview_dir else None)

    if preview:
        if not args.preview_data_dir:
            ap.error("--preview-data-dir is required in preview mode")
        publisher = LocalIngestPublisher(Path(args.preview_data_dir))
    else:
        token = os.environ.get("SIFT_DISPATCH_TOKEN") or os.environ.get("GITHUB_TOKEN")
        repo = os.environ.get("GITHUB_REPOSITORY")
        publisher = DispatchPublisher(repo, token, os.environ.get("GITHUB_API_URL")) if token and repo else None
    feed_url = args.feed_url or (None if preview else policy["site_base_url"].rstrip("/") + "/data/small_cap_alerts/feed.json")
    producer = Producer(ledger, policy, channel, publisher, preview=preview, feed_url=feed_url, base_url=args.base_url)

    out: dict = {}
    if args.command == "status":
        print(json.dumps(producer.status(), indent=2))
        return 0
    if args.command == "submit":
        if not args.alert:
            ap.error("--alert is required")
        out["submitted"] = [producer.submit(json.loads(Path(args.alert).read_text(encoding="utf-8")))]
    elif args.command == "run":
        if args.scanner_cmd:
            try:
                scan = run_scanner(args.scanner_cmd)
            except Exception as exc:
                producer.say(f"scanner failed: {exc}; no check time will be reported")
                scan = None
            if scan is not None:
                results = [producer.submit(c) for c in scan["candidates"]]
                out["submitted"] = results
                queued = sum(1 for r in results if r["result"] in ("queued", "duplicate"))
                report_check(producer, scan, queued)
        else:
            producer.say("no scanner configured (SMALL_CAP_SCANNER_CMD); retrying and reconciling queued alerts only")
    producer.process_all(resend=args.id if args.command == "resend" else None)
    out["status"] = producer.status()
    print(json.dumps(out, indent=2, sort_keys=True))
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as fh:
            fh.write("### Small-cap producer\n")
            for row in out["status"]:
                fh.write(f"- `{row['id']}`: delivery **{row['delivery']}**, publication **{row['publication']}**\n")
            for line in producer.log:
                fh.write(f"- {line}\n")
    rejected = [r for r in out.get("submitted", []) if r["result"] == "rejected"]
    return 2 if rejected and args.command == "submit" else 0


if __name__ == "__main__":
    sys.exit(main())
