#!/usr/bin/env bash
# Runs the paper-only memescan audit every 15 minutes (no model usage).
# An outer timeout keeps a hung run from stalling the loop
# (on 2026-12-04 the loop sat inside run.sh for about two hours with no new publishes).
ROOT=/workspace/memescan_runner
LOGDIR="$ROOT/logs"
INTERVAL=900
RUN_LIMIT=1600   # 25-min scan timeout plus a little slack; then the loop continues
mkdir -p "$LOGDIR"
echo $$ > "$ROOT/loop.pid"

loop_log() {
  printf '%s %s\n' "$(date '+%Y-%m-%d %H:%M:%S %Z')" "$*" | tee -a "$LOGDIR/$(date +%F).log" >> "$LOGDIR/loop.out"
}

while true; do
  start=$(date +%s)
  loop_log "loop: starting run"
  timeout "$RUN_LIMIT" bash "$ROOT/run.sh" >> "$LOGDIR/loop.out" 2>&1
  rc=$?
  if [[ $rc -eq 124 ]]; then
    loop_log "loop: ERROR: run.sh timed out after ${RUN_LIMIT}s"
  else
    loop_log "loop: run exited $rc"
  fi
  now=$(date +%s)
  slept=$(( INTERVAL - (now - start) ))
  if (( slept < 30 )); then slept=30; fi
  loop_log "loop: sleeping ${slept}s"
  sleep "$slept"
done
