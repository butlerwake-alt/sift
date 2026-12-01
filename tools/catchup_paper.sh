#!/usr/bin/env bash
# Self-healing catch-up for the SIFT paper engines on the box. PAPER ONLY: no keys, no orders.
# Runs each live tracker's own idempotent updater so every card reaches the latest completed
# session before build_data.py. Never changes rules; each engine skips bars it already processed.
# Every step is non-fatal; a failure is printed and the freshness check (check_freshness.py) will list the card.
set -uo pipefail
W=/workspace
QPY=$W/qvenv/bin/python
DPY=$W/venv_dip/bin/python
LOG=$W/sift_site_catchup.log
hm=$(TZ=America/New_York date +%H%M); dow=$(TZ=America/New_York date +%u)
say(){ echo "[catchup $(TZ=America/New_York date '+%Y-%m-%d %H:%M ET')] $*" | tee -a "$LOG" >&2; }
run(){ local name=$1 dir=$2; shift 2
  say "run $name"
  if ( cd "$dir" && timeout 900 "$@" ) >>"$LOG" 2>&1; then say "ok  $name"; else say "FAIL $name (exit $?; see $LOG)"; fi; }

# #11-#26: regime_paper (stock bar only after 5 PM ET and only when Yahoo's row is complete; crypto = completed UTC candles)
run regime_paper $W/regime_paper $QPY engine.py
# #4 #5 #6 #9: social_paper (crypto completed UTC candles; Nasdaq drops today's bar before 4 PM ET and incomplete rows)
run social_paper $W/social_paper $DPY engine.py
# #10: 9 EMA + VWAP (idempotent catch-up over completed sessions)
run ema_vwap $W/ema_vwap_paper $DPY forward.py
# #2 #3: crypto mean-reversion fill at the live price at run time and are meant to run ~9:00/9:15 AM ET,
# so only catch up a missed day during 9:00 AM-6:59 PM ET (each engine exits "already ran" if today's run happened).
if [[ 10#$hm -ge 900 && 10#$hm -lt 1900 ]]; then
  run zscore_crypto $W/zscore_crypto $DPY engine.py
  run bollinger_crypto $W/bollinger_crypto $DPY engine.py
else say "skip zscore/bollinger outside 9:00 AM-6:59 PM ET"; fi
# #8: S&P dip-buy treats the latest Yahoo bar as the session, so only after 4:30 PM ET on weekdays.
if [[ $dow -le 5 && 10#$hm -ge 1630 ]]; then run dipbuy_sp500 $W/dipbuy_sp500 $DPY engine.py
else say "skip dipbuy before 4:30 PM ET / weekend"; fi
# #1 scale-in basket: test window ended Nov 25, 2026 (not run). S-NEW/B-NEW: updated by publish.sh itself.
exit 0
