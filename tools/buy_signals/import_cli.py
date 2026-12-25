#!/usr/bin/env python3
"""Validate and queue a ChatGPT or manual Buy Signals import. Does not publish secrets."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.buy_signals.importer import import_payload
from tools.buy_signals.paths import PARAMETERS
from tools.buy_signals.util import read_json


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--payload", required=True, help="Path to a JSON signal payload")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    payload = json.loads(Path(args.payload).read_text(encoding="utf-8"))
    params = read_json(PARAMETERS)
    result = import_payload(payload, params, persist=not args.dry_run)
    print(json.dumps(result, indent=2))
    return 0 if result.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
