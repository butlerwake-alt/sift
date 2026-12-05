#!/usr/bin/env bash
# Paper-only memescan audit runner. Scans, audits, and (when due) grades,
# then pushes only memescan/data to butlerwake-alt/sift main.
# Never holds a wallet, key, FOMO login, or sends a transaction.
#
# Publish is self-healing (rewritten 2026-12-04 after a stuck rebase stalled the site):
#  * memescan/data is owned ONLY by this runner. Generated data is never hand-merged.
#  * Before every run: abort any half-finished rebase, fetch, fast-forward to origin/main.
#    Unpushed leftovers are saved to a backup branch, then dropped and regenerated.
#  * Publish: fetch -> rebase if the remote did not touch memescan/data, otherwise
#    reset to origin/main + regenerate (re-run the scan) + recommit. Retries with backoff.
#  * Staleness check logs loudly (and writes STALE) if the live data is old.
# Env overrides (used by tests): MEMESCAN_ROOT, MEMESCAN_REPO, MEMESCAN_REMOTE, MEMESCAN_SKIP_LIVE_CHECK.
set -uo pipefail

ROOT="${MEMESCAN_ROOT:-/workspace/memescan_runner}"
REPO="${MEMESCAN_REPO:-$ROOT/repo}"
REMOTE="${MEMESCAN_REMOTE:-origin}"
BRANCH="main"
VENV="$ROOT/venv"
LOGDIR="$ROOT/logs"
LOCK="$ROOT/run.lock"
STAMP="$ROOT/last_grade"
STATUS="$ROOT/status.json"
DATA="memescan/data"
GRADE_AFTER_S=3300      # 55 minutes
PUSH_ATTEMPTS=5
GIT_NET_TIMEOUT=180
RUN_TIMEOUT=1500        # a scan stuck for 25 min is killed, not left to block the loop
KEEP_BACKUPS=10
mkdir -p "$LOGDIR"

LOG="$LOGDIR/$(date +%F).log"
ts() { date '+%Y-%m-%d %H:%M:%S %Z'; }
log() { printf '%s %s\n' "$(ts)" "$*" >>"$LOG"; }

write_status() { # write_status ok|error "message"
  printf '{"result":"%s","message":"%s","at_utc":"%s","head":"%s"}\n' \
    "$1" "${2//\"/\'}" "$(date -u +%FT%TZ)" "$(git -C "$REPO" rev-parse --short HEAD 2>/dev/null)" >"$STATUS" 2>/dev/null || true
}

fail() {
  local msg="${1:-unknown error}"
  log "ERROR: $msg"
  echo "ERROR: memescan box runner failed: $msg" >&2
  write_status error "$msg"
  exit 1
}

# Don't overlap a still-running scan, and don't collide with ourselves.
exec 9>"$LOCK"
if ! flock -n 9; then
  log "skipped: another memescan runner is already in progress"
  exit 0
fi

git_net() { timeout "$GIT_NET_TIMEOUT" git -C "$REPO" "$@" >>"$LOG" 2>&1; }

abort_rebase() {
  if [[ -d "$REPO/.git/rebase-merge" || -d "$REPO/.git/rebase-apply" ]]; then
    log "found an in-progress rebase; aborting it"
    git -C "$REPO" rebase --abort >>"$LOG" 2>&1 || {
      rm -rf "$REPO/.git/rebase-merge" "$REPO/.git/rebase-apply"
      log "rebase --abort failed; removed rebase state by hand"
    }
  fi
  rm -f "$REPO/.git/index.lock" 2>/dev/null || true
}

clean_data_tree() {
  git -C "$REPO" reset -q --hard HEAD >/dev/null 2>&1 || true
  git -C "$REPO" clean -fdq -- "$DATA" >/dev/null 2>&1 || true
}

backup_head() { # save unpushed commits before dropping them
  local sha; sha="$(git -C "$REPO" rev-parse --short HEAD)"
  git -C "$REPO" branch -f "backup/unpushed-$sha-$(date +%m%d%H%M)" HEAD >>"$LOG" 2>&1 || true
  log "backed up unpushed work as backup/unpushed-$sha-*"
  # keep only the newest $KEEP_BACKUPS backups
  git -C "$REPO" for-each-ref --sort=-committerdate --format='%(refname:short)' 'refs/heads/backup/unpushed-*' \
    | tail -n +$((KEEP_BACKUPS + 1)) | while read -r b; do git -C "$REPO" branch -D "$b" >/dev/null 2>&1 || true; done
}

hard_reset_to_remote() {
  git -C "$REPO" checkout -q "$BRANCH" >>"$LOG" 2>&1 || true
  git -C "$REPO" reset -q --hard "$REMOTE/$BRANCH" >>"$LOG" 2>&1 || return 1
  git -C "$REPO" clean -fdq -- "$DATA" >/dev/null 2>&1 || true
}

# remote_touched_data: did the remote change memescan/data since we diverged?
remote_touched_data() {
  local base
  base="$(git -C "$REPO" merge-base HEAD "$REMOTE/$BRANCH" 2>/dev/null)" || return 0
  ! git -C "$REPO" diff --quiet "$base" "$REMOTE/$BRANCH" -- "$DATA"
}

# sync_with_remote: leave HEAD == origin/main (unpushed work is either pushed later or regenerated).
sync_with_remote() {
  abort_rebase
  clean_data_tree
  git_net fetch -q "$REMOTE" "$BRANCH" || return 1
  local ahead behind
  read -r behind ahead < <(git -C "$REPO" rev-list --left-right --count "$REMOTE/$BRANCH...HEAD")
  if [[ "$ahead" -eq 0 ]]; then
    [[ "$behind" -eq 0 ]] || log "fast-forwarding $behind commit(s) from $REMOTE/$BRANCH"
    hard_reset_to_remote || return 1
    return 0
  fi
  # We hold unpushed commits.
  if remote_touched_data; then
    log "remote changed $DATA while we had $ahead unpushed commit(s): regenerate instead of merge"
    backup_head
    hard_reset_to_remote || return 1
  elif ! git -C "$REPO" rebase "$REMOTE/$BRANCH" >>"$LOG" 2>&1; then
    log "rebase of unpushed commits failed; regenerate instead"
    abort_rebase
    backup_head
    hard_reset_to_remote || return 1
  fi
  return 0
}

GRADE_ARGS=()
decide_grade() {
  GRADE_ARGS=()
  if [[ ! -f "$STAMP" ]] || [[ "$(( $(date +%s) - $(stat -c %Y "$STAMP") ))" -ge "$GRADE_AFTER_S" ]]; then
    GRADE_ARGS=(--grade)
  fi
}

# generate: run the scan/audit(/grade) on top of the CURRENT checkout. Returns non-zero on failure.
generate() {
  decide_grade
  if ((${#GRADE_ARGS[@]})); then log "grading is due; passing --grade"; else log "grading not due yet"; fi
  ( cd "$REPO" && timeout "$RUN_TIMEOUT" "$VENV/bin/python" memescan/run.py "${GRADE_ARGS[@]}" ) >>"$LOG" 2>&1
  local rc=$?
  if [[ $rc -ne 0 ]]; then
    clean_data_tree
    log "memescan/run.py exited $rc"
    return 1
  fi
  if ((${#GRADE_ARGS[@]})); then touch "$STAMP"; fi
  return 0
}

# commit_data: 0 = committed, 2 = nothing to commit, 1 = error
commit_data() {
  git -C "$REPO" add "$DATA" >>"$LOG" 2>&1
  if git -C "$REPO" diff --cached --quiet; then
    git -C "$REPO" reset -q HEAD -- "$DATA" >/dev/null 2>&1 || true
    return 2
  fi
  git -C "$REPO" commit -q -m "memescan: record paper audit data (box runner)" >>"$LOG" 2>&1 || return 1
  return 0
}

staleness_check() { # $1 = skip-live (Pages lags a fresh push by a few minutes)
  if [[ -x "$ROOT/staleness_check.sh" ]]; then
    MEMESCAN_SKIP_LIVE_CHECK="${1:+1}" bash "$ROOT/staleness_check.sh" >/dev/null 2>&1 || true
  fi
}
trap 'staleness_check skip-live' EXIT

if [[ ! -x "$VENV/bin/python" ]]; then
  python3 -m venv "$VENV" || fail "could not create venv at $VENV"
fi
[[ -d "$REPO/.git" ]] || fail "repo clone missing at $REPO"

log "start"
staleness_check   # full check at the start of every run: local clone AND the live site (last push has had ~15 min to deploy)
sync_ok=0
for i in 1 2 3; do
  if sync_with_remote; then sync_ok=1; break; fi
  log "sync attempt $i failed; retrying in $((i * 20))s"
  sleep $((i * 20))
done
[[ $sync_ok -eq 1 ]] || fail "could not sync with $REMOTE/$BRANCH after 3 attempts"

generate || fail "memescan/run.py failed"
commit_data; crc=$?
if [[ $crc -eq 2 ]]; then
  log "no paper data changes"
  log "ok (no commit)"
  write_status ok "no changes"
  exit 0
elif [[ $crc -ne 0 ]]; then
  clean_data_tree
  fail "git commit failed"
fi

pushed=0
for attempt in $(seq 1 "$PUSH_ATTEMPTS"); do
  if git_net push "$REMOTE" "$BRANCH"; then pushed=1; break; fi
  log "push attempt $attempt/$PUSH_ATTEMPTS failed; healing (fetch, rebase or regenerate)"
  sleep $((attempt * 10))
  abort_rebase
  if ! git_net fetch -q "$REMOTE" "$BRANCH"; then
    log "fetch failed during heal; will retry"
    continue
  fi
  if remote_touched_data; then
    log "remote changed $DATA; reset to $REMOTE/$BRANCH, regenerate, recommit"
    backup_head
    hard_reset_to_remote || { log "reset failed"; continue; }
    generate || { log "regenerate failed"; continue; }
    commit_data; crc=$?
    if [[ $crc -eq 2 ]]; then log "regenerated data identical to remote; nothing to push"; pushed=1; break; fi
    [[ $crc -eq 0 ]] || { log "recommit failed"; continue; }
  elif ! git -C "$REPO" rebase "$REMOTE/$BRANCH" >>"$LOG" 2>&1; then
    log "rebase failed unexpectedly; aborting and regenerating on next attempt"
    abort_rebase
    backup_head
    hard_reset_to_remote || continue
    generate || continue
    commit_data >/dev/null; [[ $? -le 2 ]] || continue
  fi
done
if [[ $pushed -ne 1 ]]; then
  abort_rebase
  fail "git push $REMOTE $BRANCH failed after $PUSH_ATTEMPTS self-heal attempts"
fi

log "ok $(git -C "$REPO" rev-parse --short HEAD)"
write_status ok "pushed"
exit 0
