#!/usr/bin/env bash
# Staleness check for the memescan paper data. Safe to run on its own (the watchdog can call it).
# Compares memescan/data/latest_run.json fetched_at (a) in the local clone, (b) on the live site,
# against now. Logs LOUDLY and writes /workspace/memescan_runner/STALE when older than MAX_AGE_MIN.
# Exit codes: 0 fresh, 3 stale, 4 could not check.
ROOT="${MEMESCAN_ROOT:-/workspace/memescan_runner}"
REPO="${MEMESCAN_REPO:-$ROOT/repo}"
MAX_AGE_MIN="${MEMESCAN_MAX_AGE_MIN:-60}"
LIVE_URL="${MEMESCAN_LIVE_URL:-https://butlerwake-alt.github.io/sift/memescan/data/latest_run.json}"
now=$(date +%s)
age_of() { # stdin: JSON; prints age in minutes or empty
  python3 -c '
import sys,json,datetime
try:
    t=json.load(sys.stdin)["fetched_at"].replace("Z","+00:00")
    d=datetime.datetime.fromisoformat(t)
    print(int((datetime.datetime.now(datetime.timezone.utc)-d).total_seconds()//60))
except Exception:
    pass'
}
stamp() { date '+%Y-%m-%d %H:%M:%S %Z'; }
rc=0
local_age=$(age_of <"$REPO/memescan/data/latest_run.json" 2>/dev/null)
live_age=""
if [[ "${MEMESCAN_SKIP_LIVE_CHECK:-}" != 1 ]]; then
  live_age=$(curl -fsS --max-time 20 "$LIVE_URL?t=$now" 2>/dev/null | age_of)
fi
msg="staleness: local data ${local_age:-?} min old; live site ${live_age:-n/a} min old (limit ${MAX_AGE_MIN})"
bad=0
[[ -n "$local_age" && "$local_age" -gt "$MAX_AGE_MIN" ]] && bad=1
[[ -n "$live_age" && "$live_age" -gt "$MAX_AGE_MIN" ]] && bad=1
if [[ -z "$local_age" && -z "$live_age" ]]; then rc=4; fi
if [[ $bad -eq 1 ]]; then
  echo "$(stamp) !!!!! STALE !!!!! $msg" | tee -a "$ROOT/logs/$(date +%F).log"
  echo "STALE: $msg" >&2
  echo "$(stamp) $msg" >"$ROOT/STALE"
  rc=3
else
  echo "$(stamp) $msg"
  rm -f "$ROOT/STALE"
fi
exit $rc
