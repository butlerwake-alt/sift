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
    assert "Paper only" in html or "paper only" in html.lower()
    assert "$10,000" in html
    assert 'id="leaderboard"' in html
    assert 'id="lb-tabs"' in html
    assert 'id="leaderboard-mount"' in html
    assert 'id="markets"' in html
    # Leaderboard appears before markets in source order
    assert html.index('id="leaderboard"') < html.index('id="markets"')
    assert "methodology.html" in html
    assert "disclaimer.html" in html
    assert "renderBoard()" in html
    assert "factsheet.js" in html
    # Coming soon slots still present, collapsed in a fold
    assert "Coming soon" in html or "coming soon" in html.lower()
    assert 'id="coming"' in html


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
    assert "data-lb-tab" in read("index.html")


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
