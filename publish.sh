#!/usr/bin/env bash
# Rebuild SIFT data.js from the paper-test records, check it, and push to GitHub Pages if it changed.
set -euo pipefail
cd "$(dirname "$0")"
# One publish at a time in this checkout (cron, routines and agents all call this script).
exec 8>"${SIFT_PUBLISH_LOCK:-/tmp/sift_site_publish.lock}"
if ! flock -w 900 8; then echo "publish: another publish held the lock for 15 min; giving up." >&2; exit 1; fi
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
# Bitcoin conditions board only: refresh data/btc_conditions.json and push just that file (for the 10:15 AM / 5:15 PM ET schedule).
# Never fails the site: if every feed is down the tool keeps the previous JSON and nothing is committed.
if [[ "${1:-}" == "--btc-conditions-only" ]]; then
  if [[ "$(git branch --show-current)" != main ]]; then echo "Bitcoin conditions publishing requires the main branch." >&2; exit 1; fi
  git pull -q --rebase --autostash origin main || { echo "btc-conditions: could not sync with origin/main" >&2; exit 1; }
  timeout 300 python3 tools/btc_conditions.py || echo "btc-conditions: refresh failed (non-fatal); keeping the previous file" >&2
  git add -- data/btc_conditions.json
  if git diff --cached --quiet -I 'builtAt' -- data/btc_conditions.json; then
    git reset -q -- data/btc_conditions.json; git checkout -q -- data/btc_conditions.json 2>/dev/null || true
    echo "btc-conditions: no change; nothing pushed."
    exit 0
  fi
  git commit -q -m "Bitcoin conditions: refresh $(date '+%Y-%m-%d %H:%M %Z')" -- data/btc_conditions.json
  for n in 1 2 3 4; do
    git pull -q --rebase --autostash origin main && git push -q origin main && { echo "Pushed $(git rev-parse --short HEAD)"; exit 0; }
    echo "btc-conditions: push attempt $n failed; retrying" >&2; sleep $((n*10))
  done
  exit 1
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
# Momentum Shield V1: refresh the frozen paper book and merge it back into the Paper Bot list.
if [[ -f paper_tests/momentum_shield/update_daily.py ]]; then
  step momentum_shield python3 paper_tests/momentum_shield/update_daily.py || true
fi
# History guard: a rebuilt forward ledger must never silently lose a recorded fill (paper only, read-only; FAILED shows in pipeline_status).
step ledger_continuity python3 tools/check_ledger_continuity.py || true
# Keep the last snapshot when the market data providers are unavailable.
step refresh_markets python3 tools/refresh_markets.py || true
# Bitcoin conditions board: non-fatal, bounded, keeps the previous data/btc_conditions.json if every feed fails.
step btc_conditions timeout 300 python3 tools/btc_conditions.py || true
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
step home_desk node tools/build_home_desk.js
# Desk view page (desk.html): writes data/desk_view.js from data.js, data/markets.json and the paper-test ledgers.
# Non-fatal: if it fails the previous data/desk_view.js stays in place and the step shows as FAILED in pipeline_status.
step desk_view node tools/build_desk_view.mjs
# Leverage Lab (leverage.html): forward paper tracking of the walled-off, Research-only leveraged experiments.
# Writes data/leverage_lab.js only (never data.js, rankings or desk data). Non-fatal and bounded: on failure the previous file stays.
step leverage_lab timeout 600 python3 leverage_lab/build.py
# Homepage category tiles (index.html home-tiles markers): one tile per section, sparkline only where real series exist. Non-fatal.
step home_tiles node tools/build_home_tiles.mjs
# Print any card still behind the latest expected date (read-only; never blocks the publish).
python3 tools/check_freshness.py || true
# Box engines must match their version-controlled copies in engines/ (read-only; never blocks).
python3 tools/check_engine_drift.py || true
node -e "const fs=require('fs');eval(fs.readFileSync('data.js','utf8')+';if(!SIFT||!Array.isArray(SIFT.strategies)||SIFT.strategies.length<1)throw new Error(\"bad SIFT\");for(const s of SIFT.strategies){if(!s.planned&&!(s.points&&s.points.length))throw new Error(\"no points for \"+s.n);if(!s.why||!s.why.text)throw new Error(\"no why for \"+s.n)}console.log(\"data.js OK:\",SIFT.strategies.length,\"strategies, asOf\",SIFT.asOf)')"
node -e "const fs=require('fs');eval(fs.readFileSync('research_data.js','utf8')+';if(!RESEARCH||!Array.isArray(RESEARCH.strategies)||RESEARCH.strategies.length<1)throw new Error(\"bad RESEARCH\");for(const s of RESEARCH.strategies){for(const k of [\"name\",\"plain\",\"why\",\"verdict\"])if(!s[k])throw new Error(\"research \"+s.key+\" missing \"+k);if(!s.sources||!s.sources.length||!s.rules||!s.rules.length)throw new Error(\"research \"+s.key+\" missing sources/rules\")}console.log(\"research_data.js OK:\",RESEARCH.strategies.length,\"strategies\")')"
# Leverage Lab wall: leveraged Research-only variants (LL-n-NNx) must never leak into rankings, desk scoring, home leaders or Live View.
if grep -lE 'LL-[0-9]+-[0-9]+x|LEVERAGE_LAB' data.js ranks.json history.json data/desk_view.js data/home_experiments.json new_experiments_data.js research_data.js 2>/dev/null; then echo "publish: Leverage Lab strategies leaked into ranked/desk data; refusing to publish." >&2; exit 1; fi
node -e "global.window=global;const fs=require('fs');eval(fs.readFileSync('data/leverage_lab.js','utf8'));const L=window.LEVERAGE_LAB;if(!L||L.status!=='Research-only'||!Array.isArray(L.variants)||!L.variants.length)throw new Error('bad LEVERAGE_LAB');for(const v of L.variants){if(!/^LL-/.test(v.id))throw new Error('bad id '+v.id)}for(const k in L.specs){if(!L.specs[k].why||!L.specs[k].category||!L.specs[k].sha256)throw new Error('spec '+k+' missing why/category/hash')}console.log('leverage_lab.js OK:',L.variants.length,'Research-only variants')"
# Small-cap alerts are written only by the small-cap-ingest workflow. The nightly build must leave the archive alone; refuse to publish if it is inconsistent.
python3 tools/small_cap/ingest.py verify || { echo "small-cap alert store failed verification; not publishing." >&2; exit 1; }
python3 -c "from tools.buy_signals.registry import verify_store; e=verify_store();
import sys
if e:
    print('buy signals store failed verification:', '; '.join(e), file=sys.stderr); sys.exit(1)
print('buy signals store OK')" || { echo "buy signals store failed verification; not publishing." >&2; exit 1; }
# The Paper Strategy Lab needs the full forward ledger and forward benchmark path (paper_tests/forward_ledger.py). Warn, never block.
node -e "global.window=global;const fs=require('fs');eval(fs.readFileSync('new_experiments_data.js','utf8'));const N=window.NEW_EXPERIMENTS;if(!N||!Array.isArray(N.strategies)||N.strategies.length<1)throw new Error('bad NEW_EXPERIMENTS');for(const s of N.strategies){if(!Array.isArray(s.forward_fills)||typeof s.forward_ledger_complete!=='boolean')throw new Error('no forward ledger for '+s.id)}console.log('new_experiments_data.js OK:',N.strategies.length,'strategies with forward ledgers')" || echo 'WARNING: new_experiments_data.js lacks forward ledgers; the lab will show "Not reported" for closed trades' >&2
if [[ "${PUBLISH_DRY_RUN:-}" == 1 ]]; then
  echo "PUBLISH_DRY_RUN=1: data rebuilt and validated; not committing or pushing."
  exit 0
fi
# Brand / sharing assets must survive every daily publish. Refuse to push if missing.
# Canonical logo: white S + gold edging + black ground + gold border + SIFT wordmark; NO colored bars.
BRAND_FILES=(
  .nojekyll launch.html launch/index.html site.webmanifest site-chrome.js
  icon-512.png icon-192.png icon-512-maskable.png icon-192-maskable.png
  apple-touch-icon.png favicon.svg favicon.ico favicon-16.png favicon-32.png
  brand-mark.svg sift_icon.png SIFT_email_icon.png assets/sift-icon-source.png
  assets/ICON_SOURCE.md og-image.png sift-share-logo.jpg
)
for f in "${BRAND_FILES[@]}"; do
  if [[ ! -e "$f" ]]; then
    echo "publish: required sharing/brand file missing: $f" >&2
    exit 1
  fi
done
# Refuse if SVG still contains the retired four-color indicator pills.
if grep -qE 'fill="#2f6dff"|fill="#2fba62"|fill="#e0b53a"|fill="#e24632"' favicon.svg brand-mark.svg 2>/dev/null; then
  echo "publish: brand SVG still contains retired colored indicator bars; refusing to publish." >&2
  exit 1
fi
git add -A
# Never stage deletions of the sharing entry points or brand icons.
git checkout HEAD -- .nojekyll launch.html launch/index.html icon-512.png icon-192.png icon-512-maskable.png icon-192-maskable.png apple-touch-icon.png favicon.svg favicon.ico favicon-16.png favicon-32.png brand-mark.svg sift_icon.png SIFT_email_icon.png sift.ico assets/sift-icon-source.png assets/ICON_SOURCE.md og-image.png og-home.png og-bots.png og-follow-money.png og-memes.png og-xrp.png sift-share-logo.jpg 2>/dev/null || true
if git diff --cached --quiet -I 'builtAt|Generated by build_data|, built ' --; then
  git reset -q --hard HEAD   # drop timestamp-only changes
  echo "No data changes; nothing pushed."
  exit 0
fi
v="$(date +%Y%m%d%H%M)"
# Bump cache tokens on data pages only. Do not rewrite launch.html icon query (?v=appshare*).
sed -i -E "s/\?v=[0-9]+[a-z]*/?v=${v}/g" index.html strategy.html research.html updates.html bots.html scoreboard.html follow_money.html small-cap-alerts.html buy-signals.html buy-signal.html conditions.html desk.html leverage.html memescan.html rejected.html news.html methodology.html disclaimer.html prompts.html qqqi.html bear-lab.html paper-10k.html videos.html momentum-shield.html
# Keep the homepage share preview pinned to the square app icon after cache-busting.
python3 - <<'PY'
from pathlib import Path
import re
path = Path("index.html")
text = path.read_text()
text = re.sub(
    r'(property="og:image" content="https://butlerwake-alt\.github\.io/sift/)[^"]+"',
    r'\1sift-share-logo.jpg?v=appshare3"',
    text,
    count=1,
)
text = re.sub(
    r'(name="twitter:image" content="https://butlerwake-alt\.github\.io/sift/)[^"]+"',
    r'\1sift-share-logo.jpg?v=appshare3"',
    text,
    count=1,
)
text = text.replace('property="og:image:type" content="image/png"', 'property="og:image:type" content="image/jpeg"')
text = re.sub(r'(property="og:image:width" content=")[^"]*"', r'\g<1>256"', text, count=1)
text = re.sub(r'(property="og:image:height" content=")[^"]*"', r'\g<1>256"', text, count=1)
path.write_text(text)
PY
git add -A
git checkout HEAD -- .nojekyll launch.html launch/index.html icon-512.png icon-192.png icon-512-maskable.png icon-192-maskable.png apple-touch-icon.png favicon.svg favicon.ico favicon-16.png favicon-32.png brand-mark.svg sift_icon.png SIFT_email_icon.png sift.ico assets/sift-icon-source.png assets/ICON_SOURCE.md og-image.png og-home.png og-bots.png og-follow-money.png og-memes.png og-xrp.png sift-share-logo.jpg 2>/dev/null || true
git add -- .nojekyll launch.html launch/index.html icon-512.png icon-192.png icon-512-maskable.png icon-192-maskable.png apple-touch-icon.png favicon.svg favicon.ico favicon-16.png favicon-32.png brand-mark.svg sift_icon.png SIFT_email_icon.png sift.ico assets/sift-icon-source.png assets/ICON_SOURCE.md og-image.png og-home.png og-bots.png og-follow-money.png og-memes.png og-xrp.png sift-share-logo.jpg
git commit -q -m "Paper results update $(date '+%Y-%m-%d %H:%M %Z')"
# Bring in commits pushed by other writers (memescan box runner, small-cap workflows) and push.
# Self-healing: memescan/data belongs to the memescan runner, everything else to this script.
#  1) fetch + rebase; on conflict prefer OUR commit's (freshly generated) files (-X theirs = the commit being replayed)
#     but always take the remote's memescan/data;  2) retry with backoff;
#  3) last resort: back up the commit, reset to origin/main and re-run this publish once (regenerates everything).
sync_and_push() {
  local n
  for n in 1 2 3 4; do
    [[ -d .git/rebase-merge || -d .git/rebase-apply ]] && git rebase --abort 2>/dev/null || true
    if git fetch -q origin main && git rebase -q -X theirs origin/main 2>/dev/null; then
      # memescan/data is never ours: make sure it equals the remote's even if a rebase picked ours
      git checkout -q origin/main -- memescan/data 2>/dev/null || true
      git diff --cached --quiet || git commit -q -m "publish: keep remote memescan/data" || true
      if git push -q origin main; then return 0; fi
    else
      git rebase --abort 2>/dev/null || true
    fi
    echo "publish: push attempt $n failed; retrying in $((n*15))s" >&2
    sleep $((n*15))
  done
  return 1
}
if ! sync_and_push; then
  if [[ "${PUBLISH_RESET_RETRY:-}" == 1 ]]; then
    echo "publish: still cannot push after reset+regenerate; giving up (commit saved on branch backup-publish-*)." >&2
    exit 1
  fi
  b="backup-publish-$(git rev-parse --short HEAD)-$(date +%m%d%H%M)"
  git branch -f "$b" HEAD
  echo "publish: self-heal fallback: saved $b, resetting to origin/main and regenerating once." >&2
  git rebase --abort 2>/dev/null || true
  git fetch -q origin main && git reset -q --hard origin/main
  PUBLISH_RESET_RETRY=1 exec bash "$0" "$@"
fi
echo "Pushed $(git rev-parse --short HEAD)"
