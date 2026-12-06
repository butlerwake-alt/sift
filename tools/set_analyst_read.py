#!/usr/bin/env python3
"""Update the INTERNAL analyst read used by tools/btc_conditions.py. Never pushes.

The file lives outside the public repo (GitHub Pages serves the repo), default
/workspace/btc_stress_research/live/analyst_read.json, override with $SIFT_ANALYST_FILE.
Only stress_score, stress_post_date, lean and lean_date feed the public board; note/url are internal audit only.

  python3 tools/set_analyst_read.py --score 85 --lean bearish --date 2026-12-06
  python3 tools/set_analyst_read.py --lean neutral --date 2026-12-08            # lean only
  python3 tools/set_analyst_read.py --score 78 --date 2026-12-09 --recompute    # also rebuild data/btc_conditions.json

--date sets both dates; --score-date / --lean-date override one. Dates are YYYY-MM-DD (read as noon ET) or full ISO.
Fields you do not pass are left unchanged. The next publish (or `bash publish.sh --btc-conditions-only`) picks it up.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ET = ZoneInfo("America/New_York")
HERE = Path(__file__).resolve().parents[1]
LIVE = Path(os.environ.get("SIFT_LIVE_DIR", "/workspace/btc_stress_research/live"))
FILE = Path(os.environ.get("SIFT_ANALYST_FILE", LIVE / "analyst_read.json"))


def parse_when(text: str) -> str:
    t = text.strip()
    if len(t) == 10:
        return datetime.fromisoformat(t).replace(hour=12, tzinfo=ET).isoformat(timespec="seconds")
    dt = datetime.fromisoformat(t.replace("Z", "+00:00"))
    return (dt if dt.tzinfo else dt.replace(tzinfo=ET)).isoformat(timespec="seconds")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--score", type=float, help="analyst stress read, 0-100")
    ap.add_argument("--lean", choices=["bullish", "neutral", "bearish"])
    ap.add_argument("--date", help="date of the reading, sets both dates")
    ap.add_argument("--score-date")
    ap.add_argument("--lean-date")
    ap.add_argument("--note", help="internal audit note (never published)")
    ap.add_argument("--url", help="internal audit link (never published)")
    ap.add_argument("--recompute", action="store_true", help="run tools/btc_conditions.py afterwards (still no push)")
    a = ap.parse_args()
    if a.score is None and a.lean is None:
        ap.error("pass --score and/or --lean")
    if a.score is not None and not 0 <= a.score <= 100:
        ap.error("--score must be 0-100")
    if (a.score is not None and not (a.score_date or a.date)) or (a.lean is not None and not (a.lean_date or a.date)):
        ap.error("pass --date (or --score-date / --lean-date) with the value you set")

    try:
        raw = json.loads(FILE.read_text())
    except FileNotFoundError:
        raw = {"_format": "Internal analyst read. Keep OUTSIDE the public repo."}
    now = datetime.now(ET).isoformat(timespec="seconds")
    entry = {"set_at": now}
    if a.score is not None:
        raw["stress_score"] = int(a.score) if a.score == int(a.score) else a.score
        raw["stress_post_date"] = parse_when(a.score_date or a.date)
        entry.update(stress_score=raw["stress_score"], stress_post_date=raw["stress_post_date"])
    if a.lean is not None:
        raw["lean"] = a.lean
        raw["lean_date"] = parse_when(a.lean_date or a.date)
        entry.update(lean=a.lean, lean_date=raw["lean_date"])
    if a.url:
        raw["stress_post_url"] = a.url
        entry["url"] = a.url
    if a.note:
        entry["note"] = a.note
    raw["as_of"] = now
    raw.setdefault("history", []).append(entry)
    FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(raw, indent=1) + "\n")
    tmp.replace(FILE)
    print(f"updated {FILE}: score={raw.get('stress_score')} ({raw.get('stress_post_date')}), lean={raw.get('lean')} ({raw.get('lean_date')})")
    if a.recompute:
        return subprocess.call([sys.executable, str(HERE / "tools" / "btc_conditions.py")], cwd=str(HERE))
    return 0


if __name__ == "__main__":
    sys.exit(main())
