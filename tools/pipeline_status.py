#!/usr/bin/env python3
"""Pipeline status for publish.sh. Paper only; local file, never published (gitignored).

  pipeline_status.py start                      reset the run record
  pipeline_status.py step NAME ok|FAILED [MSG]  record one step
  pipeline_status.py finish [EXIT_CODE]         write data/pipeline_status.json and print the summary
"""
import datetime as dt, json, os, sys
from zoneinfo import ZoneInfo

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RUN = os.path.join(HERE, "data", ".pipeline_run.json")
OUT = os.path.join(HERE, "data", "pipeline_status.json")
FRESH = os.path.join(HERE, "data", ".freshness.json")
NY = ZoneInfo("America/New_York")


def _now():
    return dt.datetime.now(NY).isoformat(timespec="seconds")


def _load():
    try:
        return json.load(open(RUN))
    except Exception:
        return {"started": _now(), "steps": []}


def _save(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    json.dump(obj, open(tmp, "w"), indent=1)
    os.replace(tmp, path)


def main(argv):
    cmd = argv[1] if len(argv) > 1 else ""
    if cmd == "start":
        for p in (RUN, FRESH):
            if os.path.exists(p):
                os.remove(p)
        _save(RUN, {"started": _now(), "steps": []})
    elif cmd == "step":
        r = _load()
        r["steps"].append({"step": argv[2], "status": argv[3], "detail": " ".join(argv[4:])[:400], "at": _now()})
        _save(RUN, r)
    elif cmd == "finish":
        r = _load()
        code = int(argv[2]) if len(argv) > 2 and argv[2].lstrip("-").isdigit() else 0
        fresh = None
        try:
            fresh = json.load(open(FRESH))
        except Exception:
            pass
        failed = [s for s in r["steps"] if s["status"] != "ok"]
        problems = [f"{s['step']}: {s['detail'] or s['status']}" for s in failed]
        if fresh and fresh.get("behind"):
            problems.append(f"freshness: {len(fresh['behind'])} behind")
        if code:
            problems.append(f"publish.sh exited {code}")
        summary = ("PIPELINE OK" if not problems else "PIPELINE FAILED: " + "; ".join(problems))
        out = {"finished": _now(), "started": r.get("started"), "ok": not problems, "summary": summary,
               "exit_code": code, "steps": r["steps"], "freshness": fresh}
        _save(OUT, out)
        try:
            os.remove(RUN)
        except OSError:
            pass
        print("=" * 72)
        if failed or (fresh and fresh.get("behind")) or code:
            print("FAILED SUMMARY")
            for s in failed:
                print(f"  FAILED  {s['step']}: {s['detail']}")
            for b in (fresh or {}).get("behind") or []:
                print(f"  BEHIND  {b}")
            if code:
                print(f"  publish.sh exited with code {code}")
        print(summary)
        print(f"(status file: data/pipeline_status.json)")
        print("=" * 72)
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
