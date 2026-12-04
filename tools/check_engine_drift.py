#!/usr/bin/env python3
"""Compare the box's live paper engines with their version-controlled copies in engines/. Read-only
unless --sync (copies live -> repo). Paper only. Exit 0 always; prints ENGINES: OK or ENGINES: DRIFT."""
import hashlib, os, shutil, sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAIRS = {
    "engines/regime_paper/engine.py": "/workspace/regime_paper/engine.py",
    "engines/paper_data/close_fill.py": "/workspace/paper_data/close_fill.py",
    "engines/dipbuy_sp500/engine.py": "/workspace/dipbuy_sp500/engine.py",
}


def sha(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()[:12] if os.path.exists(p) else None


def main():
    drift = []
    for rel, live in PAIRS.items():
        repo = os.path.join(HERE, rel)
        a, b = sha(repo), sha(live)
        if b is None:
            continue  # not on this machine (e.g. a CI checkout)
        if a != b:
            if "--sync" in sys.argv:
                os.makedirs(os.path.dirname(repo), exist_ok=True)
                shutil.copy2(live, repo)
                print(f"synced {rel} <- {live}")
            else:
                drift.append(f"{rel} differs from {live} (repo {a}, live {b})")
    for d in drift:
        print("  DRIFT", d)
    print("ENGINES: OK" if not drift else f"ENGINES: DRIFT ({len(drift)})")
    if drift and os.environ.get("SIFT_PIPELINE_STATUS") == "1":
        os.system(f'python3 "{HERE}/tools/pipeline_status.py" step engine_drift FAILED '
                  f'"{len(drift)} engine(s) changed outside git; run tools/check_engine_drift.py --sync and commit"')
    return 0


if __name__ == "__main__":
    sys.exit(main())
