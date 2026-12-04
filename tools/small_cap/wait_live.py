#!/usr/bin/env python3
"""Confirm a stored alert is live on GitHub Pages, and repair a failed deployment once or twice.

The alert is live when the published feed.json lists its id. While waiting, if the latest Pages build
errored, request a new build (safe: it deploys the same commit again). Exit codes: 0 live, 4 Pages build
kept failing, 5 timed out, 6 the alert is not in the repository feed at all.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from small_cap import schema  # type: ignore
else:
    from . import schema


def http_json(url: str, token: str | None = None, method: str = "GET"):
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "sift-small-cap-wait", "Cache-Control": "no-cache"}
    if token:
        headers["Authorization"] = "Bearer " + token
    req = urllib.request.Request(url, headers=headers, method=method, data=b"" if method == "POST" else None)
    with urllib.request.urlopen(req, timeout=20) as resp:
        body = resp.read()
    return json.loads(body) if body else {}


def summary(lines: list[str]) -> None:
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    if path:
        with open(path, "a", encoding="utf-8") as fh:
            fh.write("\n".join(lines) + "\n")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--alert-id", required=True)
    ap.add_argument("--feed-url")
    ap.add_argument("--data-dir", default=str(schema.DATA_DIR))
    ap.add_argument("--repo", default=os.environ.get("GITHUB_REPOSITORY"))
    ap.add_argument("--api-url", default=os.environ.get("GITHUB_API_URL", "https://api.github.com"))
    ap.add_argument("--timeout", type=int, default=900)
    ap.add_argument("--poll", type=int, default=15)
    ap.add_argument("--max-rebuilds", type=int, default=2)
    args = ap.parse_args(argv)

    if not schema.ID_RE.match(args.alert_id):
        print("not a valid alert id", file=sys.stderr)
        return 6
    local = json.loads((Path(args.data_dir) / "feed.json").read_text(encoding="utf-8"))
    if args.alert_id not in {a["id"] for a in local["alerts"]}:
        print(f"{args.alert_id} is not in the repository feed; nothing to deploy", file=sys.stderr)
        summary([f"### Deployment check", f"- `{args.alert_id}` is **not in the repository feed**."])
        return 6
    policy = schema.load_policy()
    feed_url = args.feed_url or policy["site_base_url"].rstrip("/") + "/data/small_cap_alerts/feed.json"
    token = os.environ.get("GITHUB_TOKEN")
    deadline = time.time() + args.timeout
    rebuilds = 0
    seen_errored = set()
    notes = []
    while True:
        try:
            live = http_json(f"{feed_url}?cb={int(time.time())}")
            if args.alert_id in {a["id"] for a in live.get("alerts", [])}:
                summary(["### Deployment check", f"- `{args.alert_id}` is **live**: {feed_url}"] + notes)
                print("live")
                return 0
        except (OSError, ValueError):
            pass
        if args.repo and token:
            try:
                build = http_json(f"{args.api_url}/repos/{args.repo}/pages/builds/latest", token)
                if build.get("status") == "errored":
                    key = (build.get("commit"), build.get("created_at"))
                    if key not in seen_errored:
                        seen_errored.add(key)
                        notes.append(f"- Pages build for `{str(build.get('commit'))[:7]}` errored: {build.get('error', {}).get('message', 'no message')}")
                        if rebuilds >= args.max_rebuilds:
                            summary(["### Deployment check", f"- `{args.alert_id}` is stored but **not deployed**: Pages kept failing."] + notes
                                    + ["- Fix the cause, then re-run this workflow or send the same alert again. Neither creates a duplicate."])
                            print("pages build kept failing", file=sys.stderr)
                            return 4
                        http_json(f"{args.api_url}/repos/{args.repo}/pages/builds", token, "POST")
                        rebuilds += 1
                        notes.append(f"- Requested Pages rebuild {rebuilds} of {args.max_rebuilds}.")
            except (OSError, ValueError) as exc:
                notes.append(f"- Could not read or request a Pages build: {type(exc).__name__}")
        if time.time() >= deadline:
            summary(["### Deployment check", f"- `{args.alert_id}` is stored in the repository but **not yet live** after {args.timeout}s."] + notes
                    + ["- Re-run this workflow, or send the same alert again, to check or retry safely."])
            print("timed out waiting for the deployment", file=sys.stderr)
            return 5
        time.sleep(args.poll)


if __name__ == "__main__":
    sys.exit(main())
