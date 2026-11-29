#!/usr/bin/env python3
"""Every public strategy must carry a non-empty, unique display_name."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]


def collect() -> list[tuple[str, str]]:
    rows: list[tuple[str, str]] = []

    tpl = json.loads((HERE / "template.json").read_text())
    for s in tpl["strategies"]:
        rows.append((f"desk-{s['n']}", s.get("display_name") or ""))

    for meta_path in sorted(HERE.glob("paper_tests/new_2026_*/**/META.json")):
        meta = json.loads(meta_path.read_text())
        rows.append((meta["id"], meta.get("display_name") or ""))

    rows.append(("DESK-BOT-EXISTING", "Desk Vol-Target Bots"))

    research = json.loads((HERE / "research.json").read_text())
    for exp in research["experiments"]:
        for s in exp["strategies"]:
            rows.append((s["key"], s.get("display_name") or ""))

    crypto = (HERE / "crypto-paper.mjs").read_text()
    for name, dn in re.findall(
        r'name:\s*"([^"]+)"\s*,\s*display_name:\s*"([^"]+)"', crypto
    ):
        rows.append((f"crypto:{name}", dn))

    rows.append(("memescan-v2", "Memescan Audit Book"))
    return rows


def main() -> int:
    rows = collect()
    missing = [sid for sid, dn in rows if not str(dn).strip()]
    if missing:
        print("MISSING display_name:", ", ".join(missing))
        return 1
    seen: dict[str, str] = {}
    dupes = []
    for sid, dn in rows:
        if dn in seen:
            dupes.append(f"{dn!r} used by {seen[dn]} and {sid}")
        else:
            seen[dn] = sid
    if dupes:
        print("DUPLICATE display_name:\n  " + "\n  ".join(dupes))
        return 1
    print(f"OK: {len(rows)} strategies, {len(seen)} unique display_names")
    return 0


if __name__ == "__main__":
    sys.exit(main())
