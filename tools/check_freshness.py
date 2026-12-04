#!/usr/bin/env python3
"""List SIFT cards whose as-of date is behind the latest expected date. Read-only; paper only.
Stock cards: last completed NYSE session (today counts from 5:00 PM ET). Crypto cards: yesterday or today (ET).
Prints one line per behind card, then "FRESHNESS: OK" or "FRESHNESS: N BEHIND". Exit code 0 always
(use --strict for exit 1 when anything is behind)."""
import datetime as dt, json, os, re, subprocess, sys
from zoneinfo import ZoneInfo
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NY = ZoneInfo("America/New_York"); now = dt.datetime.now(NY); today = now.date()
STOCK_N = {8, 9, 10, 11, 12, 14, 17, 18, 19, 20, 21}
ENDED = {1: "test window ended Nov 25, 2026 (final report done); not expected to update"}
# NYSE full-day closures 2026-2027 (fallback only; primary source is SPY's Yahoo calendar)
HOL = {"2026-01-01","2026-01-19","2026-02-16","2026-04-03","2026-05-25","2026-06-19","2026-07-03","2026-09-07","2026-11-26","2026-12-25",
       "2027-01-01","2027-01-18","2027-02-15","2027-03-26","2027-05-31","2027-06-18","2027-07-05","2027-09-06","2027-11-25","2027-12-24"}

def expected_stock():
    after_close = (now.hour, now.minute) >= (17, 0)
    d = today if after_close else today - dt.timedelta(days=1)
    while d.weekday() >= 5 or d.isoformat() in HOL: d -= dt.timedelta(days=1)
    return d

def load_js(path, var):
    js = ("const fs=require('fs');const window={};const src=fs.readFileSync(process.argv[1],'utf8');"
          f"const v=new Function('window',src+';return typeof {var}!==\\'undefined\\'?{var}:window.{var}')(window);"
          "process.stdout.write(JSON.stringify(v))")
    return json.loads(subprocess.run(["node", "-e", js, path], capture_output=True, text=True, check=True).stdout)

def main():
    es = expected_stock(); ec = today - dt.timedelta(days=1)
    rows, behind = [], []
    S = load_js(f"{HERE}/data.js", "SIFT")
    for s in S["strategies"]:
        if s.get("planned"): continue
        n = s["n"]; a = s.get("asOf") or ""; kind = "stock" if n in STOCK_N else "crypto"
        exp = es if kind == "stock" else ec
        tag = f"#{n} {s.get('name')}"
        if n in ENDED: rows.append(f"  ended   {tag}: as of {a} — {ENDED[n]}"); continue
        if s.get("stale"): behind.append(f"  BEHIND  {tag} ({kind}): as of {a}, tagged stale (records unreadable?)"); continue
        if not a or dt.date.fromisoformat(a[:10]) < exp: behind.append(f"  BEHIND  {tag} ({kind}): as of {a}, expected {exp}")
    try:
        N = load_js(f"{HERE}/new_experiments_data.js", "NEW_EXPERIMENTS")
        for s in N.get("strategies", []):
            kind = "stock" if "Stock" in (s.get("category") or "") else "crypto"
            exp = es if kind == "stock" else ec; a = s.get("as_of") or ""
            if not a or dt.date.fromisoformat(a[:10]) < exp:
                behind.append(f"  BEHIND  {s.get('id')} {s.get('display_name') or s.get('name')} ({kind}): as of {a}, expected {exp}")
    except Exception as e:
        behind.append(f"  BEHIND  new_experiments_data.js unreadable: {e}")
    print(f"Freshness check {now:%Y-%m-%d %H:%M} ET. Expected: stock >= {es}, crypto >= {ec}.")
    for r in rows + behind: print(r)
    line = "FRESHNESS: OK" if not behind else f"FRESHNESS: {len(behind)} BEHIND"
    print(line)
    # machine-readable copy for publish.sh's pipeline status (data/pipeline_status.json)
    try:
        p = os.path.join(HERE, "data", ".freshness.json")
        json.dump({"checked": now.isoformat(timespec="seconds"), "expected_stock": es.isoformat(),
                   "expected_crypto": ec.isoformat(), "summary": line,
                   "behind": [b.strip().removeprefix("BEHIND").strip() for b in behind],
                   "ended": [r.strip() for r in rows]}, open(p + ".tmp", "w"), indent=1)
        os.replace(p + ".tmp", p)
    except Exception as e:  # never block
        print("freshness status file not written:", e)
    return 1 if (behind and "--strict" in sys.argv) else 0

if __name__ == "__main__": sys.exit(main())
