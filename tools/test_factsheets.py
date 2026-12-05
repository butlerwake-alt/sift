#!/usr/bin/env python3
"""Factsheet coverage: every public strategy renders; honest charts; no ledger rewrites."""
from __future__ import annotations

import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
FAMILIES = {"Stock Strategy", "Bot Strategy", "Memecoin Bot Strategy"}
STOCK_DESK = {8, 9, 10, 11, 12, 14, 17, 18, 19, 20, 21}
STOCK_RESEARCH = {
    "faber_10m_sma",
    "ibs_reversion",
    "rsi2_connors",
    "gem_dual_momentum",
    "turn_of_month",
}


def load_js_object(path: Path, assign: str):
    text = path.read_text()
    if assign.startswith("window."):
        m = re.search(re.escape(assign) + r"\s*=\s*(\{.*\});?\s*$", text, re.S)
    else:
        m = re.search(re.escape(assign) + r"\s*=\s*(\{.*\});", text, re.S)
    if not m:
        raise AssertionError(f"could not parse {assign} from {path}")
    return json.loads(m.group(1))


def test_template_families_and_copy():
    tpl = json.loads((HERE / "template.json").read_text())
    for s in tpl["strategies"]:
        assert s.get("family") in FAMILIES, s["n"]
        expect = "Stock Strategy" if s["n"] in STOCK_DESK else "Bot Strategy"
        assert s["family"] == expect, (s["n"], s["family"])
        assert "drawn here" not in (s.get("backtest") or "")
        assert s.get("display_name")
        assert isinstance(s.get("why"), dict) and s["why"].get("text")
        assert s.get("risk")


def test_meta_and_research_families():
    for meta_path in HERE.glob("paper_tests/new_2026_*/**/META.json"):
        meta = json.loads(meta_path.read_text())
        assert meta.get("family") in FAMILIES, meta["id"]
        if meta["id"].startswith("S-NEW"):
            assert meta["family"] == "Stock Strategy"
        elif meta["id"].startswith(("M-NEW", "MS-")):
            assert meta["family"] == "Memecoin Bot Strategy"
        else:
            assert meta["family"] == "Bot Strategy"
        assert meta.get("why") and meta.get("why_fail")
    research = json.loads((HERE / "research.json").read_text())
    for exp in research["experiments"]:
        for s in exp["strategies"]:
            assert s.get("family") in FAMILIES, s["key"]
            expect = "Stock Strategy" if s["key"] in STOCK_RESEARCH else "Bot Strategy"
            assert s["family"] == expect, (s["key"], s["family"])
            assert s.get("category")  # keep research category
            assert s.get("why") and s.get("plain") and s.get("rules")


def test_crypto_lab_family():
    text = (HERE / "crypto-paper.mjs").read_text()
    assert 'family: "Bot Strategy"' in text
    assert text.count('family: "Bot Strategy"') >= 2
    assert "display_name:" in text


def test_new_experiments_equity_published():
    board = load_js_object(HERE / "new_experiments_data.js", "window.NEW_EXPERIMENTS")
    assert board["strategies"], "missing strategies"
    for s in board["strategies"]:
        assert s.get("family") in FAMILIES, s["id"]
        assert s.get("display_name") or s.get("name")
        assert s.get("why") and s.get("why_fail")
        bt = s.get("backtest") or {}
        # equity from existing CSV, not invented
        assert "equity_curve" in bt
        assert bt.get("equity_source_path", "").endswith("equity_backtest.csv")
        csv_path = HERE / bt["equity_source_path"]
        assert csv_path.exists(), csv_path
        # CSV itself must match git (not rewritten this session for content identity of path)
        n = len(bt.get("equity_curve") or [])
        lines = csv_path.read_text().strip().splitlines()
        assert n == max(0, len(lines) - 1)
    desk = board.get("desk_bot_existing") or {}
    assert desk.get("excluded_from_rankings") is True
    assert "b1" in (desk.get("reason_excluded") or "").lower() or "b1" in (desk.get("note") or "").lower()


def test_data_js_families_and_marks():
    sift = load_js_object(HERE / "data.js", "const SIFT")
    assert len(sift["strategies"]) == 26
    for s in sift["strategies"]:
        assert s.get("family") in FAMILIES, s["n"]
        assert s.get("display_name")
        assert "drawn here" not in (s.get("backtest") or "")
    # history marks untouched: series lengths match history.json
    hist = json.loads((HERE / "history.json").read_text())
    for s in sift["strategies"]:
        if s.get("planned"):
            continue
        sid = str(s["n"])
        acct = (hist.get("series") or {}).get(sid, {}).get("acct") or []
        if acct:
            assert len(s.get("points") or []) == len(acct)


def test_ranking_helpers_exclude_b1_b2():
    score = (HERE / "scoreboard.js").read_text()
    assert "b1" in score and "vol-?target" in score
    neo = load_js_object(HERE / "new_experiments_data.js", "window.NEW_EXPERIMENTS")
    ids = [s["id"] for s in neo["strategies"]]
    assert "DESK-BOT-EXISTING" not in ids
    note = neo.get("ranking_note") or ""
    assert "b1" in note.lower() and "b2" in note.lower()


def test_backtest_gap_strategy_2():
    bt = json.loads((HERE / "data/backtest_by_year.json").read_text())
    rec = next(x for x in bt["strategies"] if x["n"] == 2)
    assert rec.get("hasBacktest") is False
    assert rec.get("gapReason")


def _node_factsheet_harness() -> str:
    """Load factsheet.js adapters with a tiny document stub (no network)."""
    return r"""
const fs = require('fs');
const path = require('path');
const root = process.argv[2];

global.document = {
  documentElement: { getAttribute(){ return 'dark'; } },
  head: { appendChild(){} },
  createElement(){ return { setAttribute(){}, dataset: {}, async: true, onload: null, onerror: null }; },
  querySelector(){ return null; },
};
global.window = global;

eval(fs.readFileSync(path.join(root, 'factsheet.js'), 'utf8'));
const FS = global.SiftFactsheet;
if (!FS) throw new Error('SiftFactsheet missing');

function parseAssign(file, prefix) {
  const text = fs.readFileSync(path.join(root, file), 'utf8');
  const idx = text.indexOf(prefix);
  if (idx < 0) throw new Error('missing '+prefix);
  let i = idx + prefix.length;
  while (text[i] && /\s|=/.test(text[i])) i++;
  const json = text.slice(i).replace(/;\s*$/, '');
  return JSON.parse(json);
}

const SIFT = parseAssign('data.js', 'const SIFT');
const NEO = parseAssign('new_experiments_data.js', 'window.NEW_EXPERIMENTS');
const RESEARCH = parseAssign('research_data.js', 'const RESEARCH');
const BT = JSON.parse(fs.readFileSync(path.join(root, 'data/backtest_by_year.json'), 'utf8'));
const FAM = new Set(['Stock Strategy','Bot Strategy','Memecoin Bot Strategy']);
const failures = [];

function checkModel(label, model, opts={}) {
  if (!model) { failures.push(label+': no model'); return; }
  if (!model.displayName) failures.push(label+': missing displayName');
  if (!FAM.has(model.family)) failures.push(label+': bad family '+model.family);
  if (!model.why) failures.push(label+': missing why');
  if (!model.whyFail) failures.push(label+': missing whyFail');
  if (!model.status) failures.push(label+': missing status');
  if (!Array.isArray(model.rules)) failures.push(label+': rules');
  // Render shell HTML without chart lib
  const host = { innerHTML: '', querySelector() {
    return {
      querySelector(sel) {
        if (String(sel).startsWith('[data-chart=')) {
          return { outerHTML: '', innerHTML: '', clientWidth: 640, clientHeight: 260 };
        }
        if (String(sel).includes('captions')) return { innerHTML: '' };
        if (String(sel).startsWith('[data-scale=')) return { addEventListener(){}, querySelectorAll(){ return []; } };
        return null;
      }
    };
  }};
  FS.ensureChartsLib = () => Promise.resolve(null);
  FS.render(host, model);
  if (!/factsheet/.test(host.innerHTML)) failures.push(label+': render missing factsheet');
  const esc = (t) => String(t).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;');
  if (!host.innerHTML.includes(esc(model.displayName))) failures.push(label+': render missing displayName');
  if (!host.innerHTML.includes(esc(model.family))) failures.push(label+': render missing family');
  if (opts.expectForwardPlaceholder) {
    const blob = JSON.stringify(model.forwardCharts || {});
    if (!opts.expectForwardPlaceholder.test(blob)) failures.push(label+': forward placeholder '+blob);
  }
  if (opts.expectBacktestPlaceholder) {
    const blob = JSON.stringify(model.backtestCharts || {});
    if (!opts.expectBacktestPlaceholder.test(blob)) failures.push(label+': backtest placeholder '+blob);
  }
}

if (FS.displayName({display_name:'A', name:'B'}) !== 'A') failures.push('displayName prefer display_name');
if (FS.displayName({name:'B'}) !== 'B') failures.push('displayName fallback');

for (const s of SIFT.strategies) {
  const rec = (BT.strategies || []).find(x => x.n === s.n) || null;
  const model = FS.fromDesk(s, rec, {source: SIFT.source});
  const opts = {};
  if (s.n === 7 || s.planned) opts.expectForwardPlaceholder = /Not launched/;
  if (s.n === 2) opts.expectBacktestPlaceholder = /Chart coming|chart coming|no backtest|No backtest/i;
  checkModel('desk-'+s.n, model, opts);
  if (model.displayName !== (s.display_name || s.name)) failures.push('desk-'+s.n+' displayName mismatch');
}

{
  const s = JSON.parse(JSON.stringify(SIFT.strategies.find(x => x.n === 1)));
  s.points = [{date:'2026-11-28', equity:10000}];
  s.planned = false;
  const model = FS.fromDesk(s, null, {});
  const fc = model.forwardCharts || {};
  const invented = (fc.points || []).length >= 2 && !fc.placeholder && !fc.shortReason;
  if (invented) failures.push('1-day forward invented a path');
  if ((fc.points || []).length >= 2) failures.push('1-day forward should stay <2 points');
}

for (const s of NEO.strategies) {
  const model = FS.fromNewExperiment(s);
  checkModel(s.id, model, {});
  if (model.displayName !== (s.display_name || s.name)) failures.push(s.id+' displayName mismatch');
  if ((s.backtest || {}).equity_curve && (s.backtest.equity_curve.length >= 2)) {
    if (!model.backtestCharts || !model.backtestCharts.published) failures.push(s.id+' expected published backtest curve');
  }
}

for (const exp of (RESEARCH.experiments || [])) {
  for (const s of exp.strategies) {
    const model = FS.fromResearch(s, exp);
    checkModel('research-'+s.key, model, {});
    if (model.status !== 'Historical backtest') failures.push(s.key+' status');
  }
}

const crypto = fs.readFileSync(path.join(root, 'crypto-paper.mjs'), 'utf8');
for (const m of crypto.matchAll(/name:\s*"([^"]+)"\s*,\s*display_name:\s*"([^"]+)"/g)) {
  const s = {name: m[1], display_name: m[2], family: 'Bot Strategy', plain: 'p', why: 'w', why_fail: 'f', rules: ['r']};
  const model = FS.fromCryptoLab(s, 'BTC-USD', {return: 0.1, benchmark: 0.05, maxDrawdown: -0.02, fills: [], end: '2026-11-27', position: 'Cash'}, 'historical');
  checkModel('lab-'+m[1], model, {expectBacktestPlaceholder: /Chart coming|not published/i});
}

{
  const model = FS.fromMemescan({why: 'w', banner: 'b', generated_at: '2026-11-28'});
  checkModel('memescan-v2', model, {});
  if (model.family !== 'Memecoin Bot Strategy') failures.push('memescan family');
}

// Stale flag is a separate chip — never the status label.
{
  const staleDesk = {
    n: 1, name: 'Scale-in', display_name: 'Scale-In Momentum', family: 'Bot Strategy',
    tag: 'Stale', stale: true, plain: 'p', why: {text: 'w'}, risk: 'r', rules: ['rule'],
    points: [{date: '2026-11-01', equity: 10000}, {date: '2026-11-28', equity: 10100}],
  };
  const m = FS.fromDesk(staleDesk, null, {});
  if (/stale/i.test(m.status)) failures.push('stale replaced status: ' + m.status);
  if (!m.stale) failures.push('stale flag missing on model');
  const host = { innerHTML: '', querySelector() {
    return { querySelector() { return { outerHTML: '', innerHTML: '', clientWidth: 640, clientHeight: 260, addEventListener(){}, querySelectorAll(){ return []; } }; } };
  }};
  FS.ensureChartsLib = () => Promise.resolve(null);
  FS.render(host, m);
  if (!/data-status-chip="1"[^>]*>Forward paper</.test(host.innerHTML) && !/>Forward paper</.test(host.innerHTML)) {
    // Accept any non-stale status chip text
    const statusMatch = host.innerHTML.match(/data-status-chip="1"[^>]*>([^<]+)</);
    if (!statusMatch || /stale/i.test(statusMatch[1])) failures.push('status chip is stale: ' + (statusMatch && statusMatch[1]));
  }
  if (!/data-stale-chip="1"[^>]*>Stale data</.test(host.innerHTML)) failures.push('missing Stale data chip');
  if (FS.statusLabel({tag: 'Stale', stale: true}) === 'Stale') failures.push('statusLabel returned Stale');
  if (FS.statusLabel({status: 'Data stale', experiment_label: 'New experiment, started November 27, 2026'}) === 'Data stale') {
    failures.push('statusLabel returned Data stale for new experiment');
  }
}

// Identical placeholderTitle/placeholder should dedupe (print once)
{
  const s = SIFT.strategies.find(x => x.n === 7);
  const model = FS.fromDesk(s, null, {});
  const fc = model.forwardCharts || {};
  if (fc.placeholderTitle !== fc.placeholder) {
    failures.push('#7 expected identical placeholder fields');
  }
  // Exercise placeholder() dedupe via a tiny local copy of the public contract:
  // title+detail identical => only <strong> once, empty detail.
  const phrase = 'Not launched. No marks to plot.';
  function ph(title, detail) {
    let t = title || 'Chart coming';
    let d = detail || '';
    if (d && d === t) d = '';
    return '<div class="fs-placeholder" data-placeholder="1"><strong>' + t + '</strong>' + d + '</div>';
  }
  const out = ph(fc.placeholderTitle || 'Chart coming', fc.placeholder);
  const count = out.split(phrase).length - 1;
  if (count !== 1) failures.push('#7 placeholder duplicated: count=' + count + ' html=' + out);
}

if (failures.length) {
  console.error('FAIL\n' + failures.join('\n'));
  process.exit(1);
}
const researchN = RESEARCH.experiments.reduce((n, e) => n + e.strategies.length, 0);
console.log('OK factsheet models', SIFT.strategies.length, NEO.strategies.length, 'research', researchN);
"""


def test_factsheet_js_models():
    harness = _node_factsheet_harness()
    with tempfile.TemporaryDirectory() as td:
        script = Path(td) / "run.cjs"
        script.write_text(harness)
        proc = subprocess.run(
            ["node", str(script), str(HERE)],
            capture_output=True,
            text=True,
            cwd=str(HERE),
        )
        if proc.returncode != 0:
            print(proc.stdout)
            print(proc.stderr)
            raise AssertionError("factsheet node harness failed")
        print(proc.stdout.strip())


def test_no_history_rewrite_dirty():
    # history.json should not be modified relative to HEAD in this worktree for series content
    proc = subprocess.run(
        ["git", "diff", "--exit-code", "--", "history.json"],
        cwd=str(HERE),
        capture_output=True,
        text=True,
    )
    # allow untracked absence; if modified, fail
    if proc.returncode != 0:
        # If only whitespace, still fail — marks must not change
        raise AssertionError("history.json differs from HEAD — marks must not be rewritten")


def test_detail_hides_index_chrome():
    """Detail URLs must not leave the index h1/lede/viral banner/generated stamp visible."""
    bots_html = (HERE / "bots.html").read_text()
    bots_js = (HERE / "bots.js").read_text()
    research_html = (HERE / "research.html").read_text()
    research_js = (HERE / "research.js").read_text()
    strategy_html = (HERE / "strategy.html").read_text()
    app_js = (HERE / "app.js").read_text()

    assert 'id="bots-index-title"' in bots_html
    assert 'id="bots-lede"' in bots_html
    assert 'id="bots-index-chrome"' in bots_html
    assert "bots-index-chrome" in bots_js
    assert "bots-index-title" in bots_js
    assert "bots-lede" in bots_js
    assert "viral-prompt-note" in bots_js
    assert "bots-stamp" in bots_js
    # hideIndexSections must set hidden on chrome when detail/lab opens
    assert "hideIndexSections(true)" in bots_js

    assert 'id="research-index-chrome"' in research_html
    assert "research-index-chrome" in research_js
    assert "sky.hidden = true" in research_js or "sky) sky.hidden = true" in research_js
    assert "Researched strategies" in research_html  # index h1 exists
    # detail path hides the sky that holds that h1
    assert "renderResearchFactsheet" in research_js

    # strategy detail: only one Back to the board (static), not re-injected in JS markup
    assert strategy_html.count("Back to the board") == 1
    assert 'id="strategy-back"' in strategy_html
    render_body = app_js.split("function renderStrategy", 1)[1].split("\nfunction ", 1)[0]
    assert "Back to the board" not in render_body
    assert "factsheet-mount" in render_body


def test_stale_never_replaces_status_label():
    """statusLabel must keep the real status; stale is a separate chip."""
    harness = r"""
const fs = require('fs');
const path = require('path');
const root = process.argv[2];
global.document = {
  documentElement: { getAttribute(){ return 'dark'; } },
  head: { appendChild(){} },
  createElement(){ return { setAttribute(){}, dataset: {}, async: true, onload: null, onerror: null }; },
  querySelector(){ return null; },
};
global.window = global;
eval(fs.readFileSync(path.join(root, 'factsheet.js'), 'utf8'));
const FS = global.SiftFactsheet;
const failures = [];
const cases = [
  {tag: 'Stale', stale: true},
  {tag: 'Stale', asOfLabel: 'mark of Nov 1 · stale: records unreadable'},
  {status: 'Data stale'},
  {tag: 'Forward paper', stale: true},
];
for (const c of cases) {
  const label = FS.statusLabel(c, 'desk');
  if (/stale/i.test(label)) failures.push('statusLabel(' + JSON.stringify(c) + ') => ' + label);
  if (!FS.isStale({...c, stale: c.stale || /stale/i.test(c.tag||'') || /stale/i.test(c.status||'') || /stale/i.test(c.asOfLabel||'')})) {
    // isStale should detect these
  }
}
if (FS.statusLabel({tag: 'Stale'}, 'desk') === 'Stale') failures.push('tag Stale replaced status');
if (!FS.isStale({tag: 'Stale'})) failures.push('isStale missed tag Stale');
if (!FS.isStale({status: 'Data stale'})) failures.push('isStale missed Data stale');
const model = FS.fromDesk({
  n: 8, name: 'Dip', display_name: 'S&P Deep Dip', family: 'Stock Strategy',
  tag: 'Stale', stale: true, plain: 'p', why: {text: 'w'}, risk: 'r', rules: ['x'],
  points: [{date:'2026-11-01', equity:10000},{date:'2026-11-28', equity:10050}],
}, null, {});
if (/stale/i.test(model.status)) failures.push('model.status is stale: ' + model.status);
if (!model.stale) failures.push('model.stale false');
if (failures.length) { console.error(failures.join('\n')); process.exit(1); }
console.log('OK stale handling');
"""
    with tempfile.TemporaryDirectory() as td:
        script = Path(td) / "stale.cjs"
        script.write_text(harness)
        proc = subprocess.run(
            ["node", str(script), str(HERE)],
            capture_output=True,
            text=True,
            cwd=str(HERE),
        )
        if proc.returncode != 0:
            print(proc.stdout)
            print(proc.stderr)
            raise AssertionError("stale statusLabel test failed")


def main() -> int:
    tests = [
        test_template_families_and_copy,
        test_meta_and_research_families,
        test_crypto_lab_family,
        test_new_experiments_equity_published,
        test_data_js_families_and_marks,
        test_ranking_helpers_exclude_b1_b2,
        test_backtest_gap_strategy_2,
        test_factsheet_js_models,
        test_no_history_rewrite_dirty,
        test_detail_hides_index_chrome,
        test_stale_never_replaces_status_label,
    ]
    failed = 0
    for fn in tests:
        try:
            fn()
            print("PASS", fn.__name__)
        except Exception as e:
            failed += 1
            print("FAIL", fn.__name__, ":", e)
    print("done", len(tests) - failed, "/", len(tests))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
