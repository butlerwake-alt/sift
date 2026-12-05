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
  # The box VM is suspended when idle (e.g. 2026-12-04 23:59 -> 01:50): a single long `sleep` only
  # counts awake time, so it would resume late. Poll the WALL clock in short steps instead, so the
  # next run starts within ~20s of the box waking if its interval has already passed.
  loop_log "loop: next run due $(date -d "@$((start + INTERVAL))" '+%H:%M:%S')"
  while (( $(date +%s) < start + INTERVAL )); do sleep 20; done
  now=$(date +%s)
  if (( now - start > INTERVAL + 120 )); then
    loop_log "loop: WARNING: box was paused/suspended; $((now - start - INTERVAL))s late, running now"
  fi
done
