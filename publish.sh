#!/usr/bin/env bash
# Rebuild SIFT data.js from the paper-test records, check it, and push to GitHub Pages if it changed.
set -euo pipefail
cd "$(dirname "$0")"
# The XRP job uses a separate checkout so scheduled paper publishes can run independently.
if [[ "${1:-}" == "--xrp-alerts-only" ]]; then
  if [[ -n "$(git status --porcelain)" || "$(git branch --show-current)" != main ]]; then
    echo "XRP publishing requires a clean main checkout." >&2
    exit 1
  fi
  git pull --rebase origin main
  python3 tools/xrp_alerts.py
  git add -- data/xrp_alerts.json data/xrp_alert_history.json
  if ! git diff --cached --quiet; then
    git commit -m "XRP News: refresh accumulation alerts"
  fi
  git pull --rebase origin main
  git push origin main
  exit 0
fi
# Pipeline status: every step is recorded in data/pipeline_status.json (local, gitignored) and a
# FAILED summary is printed at the end. Non-fatal steps never abort the publish.
PS="python3 tools/pipeline_status.py"
$PS start || true
export SIFT_PIPELINE_STATUS=1
trap 'rc=$?; $PS finish $rc || true' EXIT
# step NAME CMD...: run a non-fatal step and record ok / FAILED (exit code + last error line).
step(){ local name=$1; shift; local errf; errf=$(mktemp)
  if "$@" 2> >(tee "$errf" >&2); then $PS step "$name" ok || true
  else local rc=$?; sleep 0.2; $PS step "$name" FAILED "exit $rc: $(grep -v '^\s*$' "$errf" | tail -n 1 | cut -c1-300)" || true; fi
  rm -f "$errf"; }
# Self-healing: run every live tracker's own idempotent updater so cards reach the latest completed session (box only; non-fatal).
# catchup_paper.sh records one pipeline step per engine.
if [[ -x tools/catchup_paper.sh && "${SIFT_SKIP_CATCHUP:-}" != 1 ]]; then tools/catchup_paper.sh || echo "catch-up skipped (non-fatal)" >&2; fi
# Refresh Nov 2026 new experiments (does not touch existing desk / memescan data).
if [[ -f paper_tests/new_2026_11/update_daily.py ]]; then
  step new_2026_11 python3 paper_tests/new_2026_11/update_daily.py || true
fi
# Refresh Dec 2026 viral-prompt trackers and merge into new_experiments_data.js.
if [[ -f paper_tests/new_2026_12/update_daily.py ]]; then
  step new_2026_12 python3 paper_tests/new_2026_12/update_daily.py || true
fi
# Keep the last snapshot when the market data providers are unavailable.
step refresh_markets python3 tools/refresh_markets.py || true
# Follow the Money: refresh disclosures when possible; always ensure returns/stories/bots are current.
if [[ -f tools/follow_money.py ]]; then
  fm_log=$(mktemp)
  if python3 tools/follow_money.py 2> >(tee "$fm_log" >&2); then
    sleep 0.2
    # a section that failed even after retries is kept stale by follow_money.py; surface it
    if grep -q " FAILED" "$fm_log"; then $PS step follow_money FAILED "$(grep ' FAILED' "$fm_log" | tr '\n' ' ' | cut -c1-300)" || true
    else $PS step follow_money ok || true; fi
  else
    echo 'follow_money fetch skipped (non-fatal); enriching existing feed' >&2
    $PS step follow_money FAILED "fetch failed; enriched existing feed instead" || true
    step follow_money_enrich python3 tools/follow_money.py --enrich || true
  fi
  rm -f "$fm_log"
fi
if ! python3 build_data.py; then $PS step build_data FAILED "build_data.py failed; nothing published" || true; exit 1; fi
$PS step build_data ok || true
# Print any card still behind the latest expected date (read-only; never blocks the publish).
python3 tools/check_freshness.py || true
# Box engines must match their version-controlled copies in engines/ (read-only; never blocks).
python3 tools/check_engine_drift.py || true
node -e "const fs=require('fs');eval(fs.readFileSync('data.js','utf8')+';if(!SIFT||!Array.isArray(SIFT.strategies)||SIFT.strategies.length<1)throw new Error(\"bad SIFT\");for(const s of SIFT.strategies){if(!s.planned&&!(s.points&&s.points.length))throw new Error(\"no points for \"+s.n);if(!s.why||!s.why.text)throw new Error(\"no why for \"+s.n)}console.log(\"data.js OK:\",SIFT.strategies.length,\"strategies, asOf\",SIFT.asOf)')"
node -e "const fs=require('fs');eval(fs.readFileSync('research_data.js','utf8')+';if(!RESEARCH||!Array.isArray(RESEARCH.strategies)||RESEARCH.strategies.length<1)throw new Error(\"bad RESEARCH\");for(const s of RESEARCH.strategies){for(const k of [\"name\",\"plain\",\"why\",\"verdict\"])if(!s[k])throw new Error(\"research \"+s.key+\" missing \"+k);if(!s.sources||!s.sources.length||!s.rules||!s.rules.length)throw new Error(\"research \"+s.key+\" missing sources/rules\")}console.log(\"research_data.js OK:\",RESEARCH.strategies.length,\"strategies\")')"
# Small-cap alerts are written only by the small-cap-ingest workflow. The nightly build must leave the archive alone; refuse to publish if it is inconsistent.
python3 tools/small_cap/ingest.py verify || { echo "small-cap alert store failed verification; not publishing." >&2; exit 1; }
# The Paper Strategy Lab needs the full forward ledger and forward benchmark path (paper_tests/forward_ledger.py). Warn, never block.
node -e "global.window=global;const fs=require('fs');eval(fs.readFileSync('new_experiments_data.js','utf8'));const N=window.NEW_EXPERIMENTS;if(!N||!Array.isArray(N.strategies)||N.strategies.length<1)throw new Error('bad NEW_EXPERIMENTS');for(const s of N.strategies){if(!Array.isArray(s.forward_fills)||typeof s.forward_ledger_complete!=='boolean')throw new Error('no forward ledger for '+s.id)}console.log('new_experiments_data.js OK:',N.strategies.length,'strategies with forward ledgers')" || echo 'WARNING: new_experiments_data.js lacks forward ledgers; the lab will show "Not reported" for closed trades' >&2
if [[ "${PUBLISH_DRY_RUN:-}" == 1 ]]; then
  echo "PUBLISH_DRY_RUN=1: data rebuilt and validated; not committing or pushing."
  exit 0
fi
git add -A
if git diff --cached --quiet -I 'builtAt|Generated by build_data|, built ' --; then
  git reset -q --hard HEAD   # drop timestamp-only changes
  echo "No data changes; nothing pushed."
  exit 0
fi
v="$(date +%Y%m%d%H%M)"
sed -i -E "s/\?v=[0-9a-z]+/?v=${v}/g" index.html strategy.html research.html updates.html bots.html scoreboard.html follow_money.html small-cap-alerts.html
git add -A
git commit -q -m "Paper results update $(date '+%Y-%m-%d %H:%M %Z')"
# Bring in commits pushed by other runners (memescan) first, so the push isn't rejected.
if ! git pull --rebase -q origin main; then
  git rebase --abort 2>/dev/null || true
  echo "Pull before push failed (conflict?); nothing pushed." >&2
  exit 1
fi
git push -q origin main
echo "Pushed $(git rev-parse --short HEAD)"
