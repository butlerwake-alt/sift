#!/usr/bin/env python3
"""Homepage research-desk structure, leaderboard rules, methodology/disclaimer."""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]


def read(name: str) -> str:
    return (HERE / name).read_text(encoding="utf-8")


def test_homepage_structure():
    html = read("index.html")
    assert 'id="home-hero"' in html or "desk-hero" in html
    # Hero: headline kept, two prominent buttons directly under it, one compact update line, no stat cards
    assert "What is working, what isn’t, and why." in html
    h1 = html.index("What is working, what isn’t, and why.")
    b1 = html.index(">Watch the Paper Bots<")
    b2 = html.index('href="follow_money.html">Follow the Money</a>', b1)
    assert h1 < b1 < b2 < html.index('class="lede"')
    assert re.search(r'<a class="btn-cta btn-cta-lg" href="#paper-bots">Watch the Paper Bots</a>', html)
    assert re.search(r'<a class="btn-cta btn-cta-lg" href="follow_money.html">Follow the Money</a>', html)
    assert 'id="hero-facts"' not in html and 'id="score-line"' not in html
    assert html.count('id="updated-stamp"') == 1 and 'id="stamp-when"' in html
    # What changed today? sits directly under the hero; Market Watch and the full list sit lower
    assert 'id="what-changed"' in html and 'id="what-changed-mount"' in html and "home_changes.js" in html
    assert html.index('id="home-hero"') < html.index('id="what-changed"') < html.index('id="paper-bots"')
    assert html.index('id="leaderboard"') < html.index('id="research-trail"') < html.index('id="markets"')
    assert html.index('id="markets"') < html.index('id="board"')
    assert "Paper only" in html or "paper only" in html.lower()
    assert "$10,000" in html
    assert 'id="paper-bots"' in html
    assert "Paper Bots Now" in html
    assert 'id="leaderboard"' in html
    assert 'id="lb-tabs"' in html
    assert 'id="leaderboard-mount"' in html
    assert 'data-lb-preview=' in html
    assert 'id="markets"' in html
    assert 'id="board"' in html
    assert 'id="home-risk-mount"' in html
    assert 'id="home-updates-mount"' in html
    # Paper bots immediately after hero; leaderboard preview before markets
    assert html.index('id="home-hero"') < html.index('id="paper-bots"')
    assert html.index('id="paper-bots"') < html.index('id="leaderboard"')
    assert html.index('id="leaderboard"') < html.index('id="markets"')
    assert "bots.html#crypto-paper-lab" in html or "BTC and ETH Paper Lab" in html
    assert "scoreboard.html" in html
    assert "methodology.html" in html
    assert "disclaimer.html" in html
    assert "renderBoard()" in html
    assert "factsheet.js" in html
    # Coming Soon tiles removed from homepage; more desk modules remain
    assert 'id="coming"' not in html
    assert "Coming soon" not in html and "coming soon" not in html.lower()
    assert 'id="more-desk"' in html
    assert "More desk modules" in html
    assert 'id="method-links"' in html
    assert html.index('id="markets"') < html.index('id="more-desk"')
    assert html.index('id="method-links"') < html.index('id="more-desk"')
    assert "Latest Changes" in html or "updates.html" in html
    css = read("styles.css")
    assert "overflow-x: visible" in css
    assert ".btn-cta.btn-cta-lg" in css and ".wc-card" in css and ".risk-group" in css
    assert re.search(r"\.lb-table \.col-spark\s*\{[^}]*min-width", css, re.S)
    assert "home-desk-strip" in css
    assert "dd-hist" in css


def test_methodology_and_disclaimer():
    method = read("methodology.html")
    disc = read("disclaimer.html")
    for text in (method, disc):
        assert "paper" in text.lower()
        assert "$10,000" in text or "10,000" in text
        assert "not financial advice" in text.lower() or "Not financial advice" in text
        assert "site-chrome.js" in text
        assert 'class="tabbar"' in text
    assert "Backtest" in method or "backtest" in method
    assert "too early" in method.lower()
    assert "10%" in method
    assert "glossary" in method.lower()
    assert "Viral-claim" in disc or "viral-claim" in disc.lower()
    assert "recommendation" in disc.lower() or "recommendations" in disc.lower()


def test_nav_chrome_primary_and_more():
    chrome = read("site-chrome.js")
    assert "normalizeSiteNav" in chrome
    assert "Paper Bots" in chrome
    assert "Scoreboard" in chrome
    assert "Meme Coins" in chrome
    assert "Follow the Money" in chrome
    # Follow the Money is promoted (CTA styling) in the primary row; Meme Coins is a plain link
    assert re.search(r'label: "Follow the Money"[^}]*cta: true', chrome)
    assert not re.search(r'label: "Meme Coins"[^}]*cta: true', chrome)
    for page in ("index.html", "bots.html", "follow_money.html", "research.html"):
        text = read(page)
        assert '<a class="nav-cta" href="follow_money.html"' in text
        assert re.search(r'<a href="memescan.html"[^>]*>Meme Coins</a>', text)
        assert 'class="nav-cta" href="memescan.html"' not in text
    assert "methodology.html" in chrome
    assert "disclaimer.html" in chrome
    assert "normalizeTabbar" in chrome
    assert "Home" in chrome and "Strategies" in chrome and "Bots" in chrome and "Score" in chrome and "More" in chrome


def test_leaderboard_js_rules():
    app = read("app.js")
    assert "isExcludedB1B2" in app
    assert 'LB_SORT = { key: "pct", dir: -1 }' in app
    assert "awaiting marks" in app
    assert "Too early to tell" in app
    assert "familyBadge" in app
    assert "Stock Strategy" in app and "Bot Strategy" in app and "Memecoin Bot Strategy" in app
    assert "loadMemescanLeaderboardRow" in app
    assert "Paper marks through" in app
    assert "Page rebuilt" not in app and "Market data through" not in app
    assert "Historical Backtest" in app
    assert "data-lb-tab" in read("index.html")
    fs = read("factsheet.js")
    assert "Forward breach · still tracking" in fs
    assert '"Halted"' in fs
    assert "Historical backtest breach" in fs
    assert "drawdownState" in fs
    bots_home = read("paper_bots_home.js")
    assert "Paper Bots Now" in read("index.html") or "paper-bots-title" in read("index.html")
    assert "pickLatest" in bots_home or "markKey" in bots_home
    assert "Not reported" in bots_home


def test_leaderboard_runtime_excludes_b1_b2_and_tabs():
    script = r"""
const fs = require('fs');
const path = require('path');
const vm = require('vm');
const root = process.argv[1];
function load(name) {
  const code = fs.readFileSync(path.join(root, name), 'utf8');
  vm.runInContext(code, ctx, { filename: name });
}
const ctx = {
  window: {},
  document: {
    getElementById: () => null,
    querySelector: () => null,
    querySelectorAll: () => [],
    addEventListener: () => {},
    readyState: 'complete',
    createElement: () => ({ style: {}, append() {}, setAttribute() {}, addEventListener() {} }),
  },
  location: { pathname: '/index.html', hash: '', search: '', href: 'index.html' },
  fetch: () => Promise.reject(new Error('offline')),
  console,
  Date, Math, Number, String, Array, Object, JSON, Intl, parseInt, parseFloat, isFinite,
  URLSearchParams, encodeURIComponent, setInterval() {}, clearTimeout() {}, setTimeout() {},
  AbortController: function () { this.abort = () => {}; this.signal = {}; },
};
ctx.window = ctx;
ctx.globalThis = ctx;
vm.createContext(ctx);
load('data.js');
load('new_experiments_data.js');
load('factsheet.js');
// Stub chart helpers used at parse time lightly — app.js defines functions on load
load('app.js');
const rows = ctx.leaderboardRows();
const ids = rows.map((r) => String(r.id));
if (ids.some((id) => /b1|b2/i.test(id) && /vol/i.test(id))) {
  console.error('FAIL: b1/b2 vol row present', ids.filter((id) => /b1|b2/i.test(id)));
  process.exit(1);
}
if (rows.some((r) => r.excluded)) {
  console.error('FAIL: excluded row leaked');
  process.exit(1);
}
const desk = ctx.NEW_EXPERIMENTS && ctx.NEW_EXPERIMENTS.desk_bot_existing;
if (desk && ids.includes(desk.id)) {
  console.error('FAIL: desk_bot_existing in leaderboard');
  process.exit(1);
}
for (const r of rows) {
  if (!r.href) { console.error('FAIL: missing href', r.id); process.exit(1); }
  if (!r.family || !/Strategy/.test(r.family)) { console.error('FAIL: bad family', r.id, r.family); process.exit(1); }
  const dn = (r.s.display_name || r.s.name);
  if (r.name !== dn) { console.error('FAIL: displayName', r.id, r.name, dn); process.exit(1); }
}
const stock = rows.filter((r) => r.tab === 'stock');
const bot = rows.filter((r) => r.tab === 'bot');
const meme = rows.filter((r) => r.tab === 'meme');
if (!stock.length || !bot.length) {
  console.error('FAIL: expected stock and bot rows', stock.length, bot.length);
  process.exit(1);
}
// Sparklines: <2 points => awaiting marks
const spark = ctx.pathSpark([], 'flat');
if (!/awaiting marks/.test(spark)) {
  console.error('FAIL: spark placeholder', spark);
  process.exit(1);
}
const spark2 = ctx.pathSpark([{equity:1},{equity:2}], 'up');
if (!/<svg/.test(spark2)) {
  console.error('FAIL: spark svg', spark2);
  process.exit(1);
}
console.log('OK rows=' + rows.length + ' stock=' + stock.length + ' bot=' + bot.length + ' meme=' + meme.length);
"""
    proc = subprocess.run(
        ["node", "-e", script, str(HERE)],
        cwd=str(HERE),
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0:
        print(proc.stdout)
        print(proc.stderr)
        raise AssertionError("leaderboard runtime test failed")
    print(proc.stdout.strip())


def test_no_raw_iso_in_visible_stamps():
    """No visible homepage/bots stamp may match /\\d{4}-\\d{2}-\\d{2}T\\d{2}:/."""
    script = r"""
const fs = require('fs');
const path = require('path');
const vm = require('vm');
const root = process.argv[1];
const ISO = /\d{4}-\d{2}-\d{2}T\d{2}:/;
function load(name) {
  vm.runInContext(fs.readFileSync(path.join(root, name), 'utf8'), ctx, { filename: name });
}
const stamps = {};
function el(id) {
  if (!stamps[id]) {
    stamps[id] = {
      id,
      textContent: '',
      innerHTML: '',
      hidden: false,
      className: '',
      classList: { add() {}, remove() {}, toggle() {} },
      setAttribute() {},
      querySelector() { return null; },
      querySelectorAll() { return []; },
      append() {},
    };
  }
  return stamps[id];
}
const ctx = {
  window: {},
  document: {
    readyState: 'complete',
    getElementById(id) { return el(id); },
    querySelector: () => null,
    querySelectorAll: () => [],
    addEventListener: () => {},
    createElement: () => ({ style: {}, append() {}, setAttribute() {}, addEventListener() {}, classList: { add() {}, toggle() {} } }),
  },
  location: { pathname: '/index.html', hash: '', search: '', href: 'index.html' },
  fetch: () => Promise.reject(new Error('offline')),
  console, Date, Math, Number, String, Array, Object, JSON, Intl,
  parseInt, parseFloat, isFinite, isNaN, encodeURIComponent, URLSearchParams,
  setInterval() {}, clearTimeout() {}, setTimeout() {},
  AbortController: function () { this.abort = () => {}; this.signal = {}; },
};
ctx.window = ctx;
ctx.globalThis = ctx;
vm.createContext(ctx);
load('site-config.js');
load('data.js');
load('new_experiments_data.js');
load('factsheet.js');
load('app.js');
load('paper_bots_home.js');
load('bots.js');
// Drive stamp writers
if (typeof ctx.renderStamp === 'function') ctx.renderStamp();
if (typeof ctx.renderHero === 'function') ctx.renderHero();
// paper_bots_home and bots auto-render on load via readyState complete
const ids = ['paper-bots-stamp', 'bots-stamp', 'updated-stamp', 'stamp-when', 'board-stamp'];
const failures = [];
for (const id of ids) {
  const node = stamps[id];
  if (!node) continue;
  const text = String(node.textContent || '') + ' ' + String(node.innerHTML || '');
  if (ISO.test(text)) failures.push(id + ' => ' + text);
}
if (!(stamps['paper-bots-stamp'] && stamps['paper-bots-stamp'].textContent)) {
  failures.push('paper-bots-stamp empty');
}
if (!(stamps['bots-stamp'] && stamps['bots-stamp'].textContent)) {
  failures.push('bots-stamp empty');
}
const sample = ctx.prettyEtStamp('2026-11-29T09:25:43.131686-05:00');
if (ISO.test(sample)) failures.push('prettyEtStamp left ISO: ' + sample);
if (!/ET/.test(sample)) failures.push('prettyEtStamp missing ET: ' + sample);
// Factsheet last-updated path (model field + pretty helper used in render template)
const FS = ctx.SiftFactsheet;
if (FS && FS.fromMemescan) {
  const model = FS.fromMemescan({ generated_at: '2026-11-29T09:25:43.131686-05:00', graded: [] });
  const shown = ctx.prettyEtStamp(model.lastUpdated);
  if (ISO.test(String(model.lastUpdated)) && ISO.test(shown)) {
    failures.push('factsheet lastUpdated still ISO after pretty: ' + shown);
  }
  if (ISO.test(shown)) failures.push('factsheet pretty lastUpdated ISO: ' + shown);
}
if (failures.length) {
  console.error('FAIL\n' + failures.join('\n'));
  process.exit(1);
}
console.log('OK stamps pretty; sample=' + sample);
"""
    proc = subprocess.run(
        ["node", "-e", script, str(HERE)],
        cwd=str(HERE),
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0:
        print(proc.stdout)
        print(proc.stderr)
        raise AssertionError("ISO stamp test failed")
    print(proc.stdout.strip())


def test_drawdown_label_runtime():
    script = r"""
const fs = require('fs');
const path = require('path');
const vm = require('vm');
const root = process.argv[1];
function load(name) {
  vm.runInContext(fs.readFileSync(path.join(root, name), 'utf8'), ctx, { filename: name });
}
const ctx = {
  window: {},
  document: {
    readyState: 'complete',
    getElementById: () => null,
    querySelector: () => null,
    querySelectorAll: () => [],
    addEventListener: () => {},
    createElement: () => ({ style: {}, append() {}, setAttribute() {}, addEventListener() {}, classList: { add() {}, toggle() {} } }),
  },
  location: { pathname: '/index.html', hash: '', search: '', href: 'index.html' },
  fetch: () => Promise.reject(new Error('offline')),
  console, Date, Math, Number, String, Array, Object, JSON, Intl,
  parseInt, parseFloat, isFinite, isNaN, encodeURIComponent, URLSearchParams,
  setInterval() {}, clearTimeout() {}, setTimeout() {},
  AbortController: function () { this.abort = () => {}; this.signal = {}; },
  Number: Number,
};
ctx.window = ctx;
ctx.globalThis = ctx;
ctx.Number.isFinite = Number.isFinite;
vm.createContext(ctx);
load('site-config.js');
load('factsheet.js');
const FS = ctx.SiftFactsheet;
const hist = FS.drawdownState({
  forwardMaxDd: 0,
  backtestMaxDd: -0.18,
  backtest: { over_10pct_dd: true, max_drawdown: -0.18 },
  status: 'In cash'
});
if (!hist.historicalBreach || hist.forwardBreach || hist.halted) {
  console.error('FAIL hist-only', hist); process.exit(1);
}
if (hist.labels.indexOf('Historical backtest breach') < 0) {
  console.error('FAIL hist label', hist.labels); process.exit(1);
}
const fwd = FS.drawdownState({
  forwardMaxDd: -0.12,
  backtestMaxDd: -0.05,
  status: 'Invested'
});
if (!fwd.forwardBreach || fwd.halted || fwd.labels.indexOf('Forward breach · still tracking') < 0) {
  console.error('FAIL fwd', fwd); process.exit(1);
}
const halt = FS.drawdownState({
  forwardMaxDd: -0.15,
  status: 'Halted',
  halted: true
});
if (!halt.halted || halt.labels.indexOf('Halted') < 0) {
  console.error('FAIL halt', halt); process.exit(1);
}
const badge = FS.ddBadgeFromStrategy({
  max_drawdown: 0,
  over_10pct_dd: true,
  status: 'In cash',
  backtest: { max_drawdown: -0.5, over_10pct_dd: true }
});
if (!/Historical backtest breach/.test(badge)) {
  console.error('FAIL viral hist badge', badge); process.exit(1);
}
console.log('OK drawdown labels');
"""
    proc = subprocess.run(
        ["node", "-e", script, str(HERE)],
        cwd=str(HERE),
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0:
        print(proc.stdout)
        print(proc.stderr)
        raise AssertionError("drawdown label runtime test failed")
    print(proc.stdout.strip())


def test_existing_factsheet_suite():
    proc = subprocess.run(
        [sys.executable, str(HERE / "tools" / "test_factsheets.py")],
        cwd=str(HERE),
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0:
        print(proc.stdout)
        print(proc.stderr)
        raise AssertionError("test_factsheets failed")


def main():
    tests = [
        test_homepage_structure,
        test_methodology_and_disclaimer,
        test_nav_chrome_primary_and_more,
        test_leaderboard_js_rules,
        test_leaderboard_runtime_excludes_b1_b2_and_tabs,
        test_no_raw_iso_in_visible_stamps,
        test_drawdown_label_runtime,
        test_existing_factsheet_suite,
    ]
    failed = 0
    for fn in tests:
        try:
            fn()
            print("PASS", fn.__name__)
        except Exception as exc:
            failed += 1
            print("FAIL", fn.__name__, exc)
    if failed:
        sys.exit(1)
    print("All homepage tests passed.")


if __name__ == "__main__":
    main()
