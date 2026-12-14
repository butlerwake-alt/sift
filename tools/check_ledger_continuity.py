#!/usr/bin/env python3
"""Forward-ledger continuity guard (paper only, read-only).

The experiment engines rebuild every forward/trades.csv from market data on each publish. This check
compares the rebuilt ledgers in the working tree with the last committed ones (git HEAD, or
LEDGER_BASE_REV) and flags any previously recorded fill (date, side, symbol) that has disappeared,
so a rebuild can never silently erase paper-trading history.

A removal is accepted only when it is listed in paper_tests/ledger_corrections.json (file, date, side,
symbol, reason, commit). Exit 1 when unexplained history is missing; publish.sh records that as a FAILED
step in data/pipeline_status.json. Nothing is modified.
"""
from __future__ import annotations

import csv
import io
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = os.environ.get("LEDGER_BASE_REV", "HEAD")


def keys(text: str) -> set[tuple[str, str, str]]:
    out = set()
    for r in csv.DictReader(io.StringIO(text)):
        out.add(((r.get("timestamp") or r.get("date") or "")[:10], (r.get("side") or "").upper(), (r.get("symbol") or "")))
    return out


def main() -> int:
    allowed = set()
    cp = ROOT / "paper_tests" / "ledger_corrections.json"
    if cp.exists():
        for c in json.loads(cp.read_text()).get("corrections", []):
            for f in c.get("removed", []):
                allowed.add((c["file"], f["date"], f["side"].upper(), f["symbol"]))
    files = subprocess.run(["git", "ls-tree", "-r", "--name-only", BASE, "paper_tests"], cwd=ROOT, capture_output=True, text=True).stdout.split()
    files = [f for f in files if f.endswith("/forward/trades.csv")]
    missing = []
    for f in files:
        old = subprocess.run(["git", "show", f"{BASE}:{f}"], cwd=ROOT, capture_output=True, text=True).stdout
        p = ROOT / f
        if not p.exists():
            if old.strip():
                missing.append((f, "(whole file)", "", ""))
            continue
        new = keys(p.read_text())
        for k in sorted(keys(old) - new):
            if (f, *k) not in allowed:
                missing.append((f, *k))
    if missing:
        print(f"LEDGER CONTINUITY: {len(missing)} recorded fill(s) vanished without a documented correction:", file=sys.stderr)
        for m in missing[:20]:
            print("  ", *m, file=sys.stderr)
        print("Restore them (git checkout <rev> -- <file>) or document the correction in paper_tests/ledger_corrections.json.", file=sys.stderr)
        return 1
    print(f"LEDGER CONTINUITY: OK ({len(files)} forward ledgers, nothing missing vs {BASE})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
