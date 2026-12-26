#!/usr/bin/env python3
"""Winners hero, trade story cards, copy-bot cards, freshness badges, nav and share meta."""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
PAGES = sorted(p.name for p in HERE.glob("*.html"))
# Share-landing redirects carry share meta but no page chrome: their body only sends the browser to the app.
REDIRECT_PAGES = {"launch.html"}
CONTENT_PAGES = [p for p in PAGES if p not in REDIRECT_PAGES]


def test_redirect_pages_only_redirect():
    for page in REDIRECT_PAGES:
        html = (HERE / page).read_text(encoding="utf-8")
        assert 'location.replace("./index.html")' in html and "<main" not in html, page


def read(name: str) -> str:
    return (HERE / name).read_text(encoding="utf-8")


def run_node(script: str) -> str:
    proc = subprocess.run(["node", "-e", script, str(HERE)], cwd=str(HERE), capture_output=True, text=True)
    if proc.returncode != 0:
        raise AssertionError(proc.stdout + proc.stderr)
    return proc.stdout.strip()


PRELUDE = r"""
const fs = require('fs'), path = require('path'), vm = require('vm');
const root = process.argv[1];
const store = {};
const ctx = {
  window: {}, console, Date, Math, Number, String, Array, Object, JSON, Intl, isFinite, parseInt, parseFloat,
  encodeURIComponent, setTimeout() {}, clearTimeout() {},
  localStorage: { getItem: (k) => (k in store ? store[k] : null), setItem: (k, v) => { store[k] = String(v); } },
  document: { getElementById: () => null, querySelectorAll: () => [], querySelector: () => null },
};
ctx.window = ctx; ctx.globalThis = ctx;
vm.createContext(ctx);
function load(name) { vm.runInContext(fs.readFileSync(path.join(root, name), 'utf8'), ctx, { filename: name }); }
"""


def test_freshness_labels():
    out = run_node(PRELUDE + r"""
load('site-config.js');
const F = ctx.SiftFresh;
const now = Date.parse('2026-12-02T02:30:00Z'); // Dec 1, 9:30 PM ET
const cases = [
  ['2026-12-01T17:34:10-05:00', 'today', 'Updated today'],
  ['2026-11-30T20:45:54-05:00', 'recent', 'Updated yesterday'],
  ['2026-11-29T22:00:00-05:00', 'recent', 'Updated 2 days ago'],
  ['2026-11-29T20:45:54-05:00', 'stale', null],
  ['2026-11-27T20:45:54-05:00', 'stale', null],
  ['2026-12-01', 'today', 'Updated today'],
  ['2026-11-29', 'recent', 'Updated 2 days ago'],
  ['2026-11-28', 'stale', null],
  [null, 'unknown', null],
  ['not a date', 'unknown', null],
];
for (const [v, state, label] of cases) {
  const s = F.status(v, now);
  if (s.state !== state) { console.error('FAIL state', v, s); process.exit(1); }
  if (label && s.label !== label) { console.error('FAIL label', v, s); process.exit(1); }
  if (state === 'stale' && !/^Stale/.test(s.label)) { console.error('FAIL stale label', s); process.exit(1); }
}
if (!/fresh-stale/.test(F.badge('2026-11-20T00:00:00Z', { now }))) { console.error('FAIL badge'); process.exit(1); }
console.log('OK freshness');
""")
    assert "OK freshness" in out


def test_cards_use_data_fields_only():
    out = run_node(PRELUDE + r"""
load('site-config.js'); load('sift-cards.js');
const C = ctx.SiftCards;
const stories = JSON.parse(fs.readFileSync(path.join(root, 'data/trade_stories.json'), 'utf8'));
const bots = JSON.parse(fs.readFileSync(path.join(root, 'data/follow_money_bots.json'), 'utf8'));
const fail = (m) => { console.error('FAIL ' + m); process.exit(1); };
const top = C.heroStories(stories, 3);
if (!top.length) fail('no stories');
for (const s of top) {
  const tile = C.storyTile(s, {});
  if (!tile.includes(C.pct(s.return_from_disclosure, 1))) fail('tile copy pct ' + s.id);
  if (!tile.includes(C.pct(s.return_from_trade, 1))) fail('tile trade pct ' + s.id);
  if (!tile.includes('>' + s.initials + '<')) fail('initials');
}
for (const s of C.topStories(stories, 0)) {
  const card = C.storyCard(s, {});
  if (!card.includes(s.headline)) fail('headline');
  if (!/data-follow-id="trader:/.test(card) || !/>Follow</.test(card)) fail('follow button');
  if (!/Paper trading, not financial advice/.test(card)) fail('disclaimer');
  if (!card.includes('data-lazy-chart')) fail('lazy chart host');
  const svg = C.storyChartSvg(s.chart, s, false);
  if (!/<polyline/.test(svg) || !/chart-trade-label/.test(svg) || !/<polygon/.test(svg)) fail('arrow at trade date');
  if (!svg.includes('Trade ' + C.shortDate(s.trade_date))) fail('trade date label');
}
// stories are ordered by win_score, best first
const ws = C.topStories(stories, 0).map((s) => s.win_score);
if (ws.some((v, i) => i && v > ws[i - 1])) fail('story order');
for (const b of bots.bots) {
  const card = C.fmBotCard(b);
  if (!card.includes(b.id)) fail('bot id');
  if (!card.includes(C.pct(b.return, 2)) || !card.includes(C.pct(b.benchmark_return, 2))) fail('bot returns ' + b.id);
  const cash = (b.latest_decision.holding || []).join() === 'CASH';
  if (cash && !/100% IN CASH/.test(card)) fail('cash state not shown for ' + b.id);
  if (cash && !/>In cash</.test(card)) fail('cash pill');
}
const invested = JSON.parse(JSON.stringify(bots.bots[0]));
invested.status = 'Live'; invested.exposure = 0.4;
invested.latest_decision = { holding: ['NVDA'], cash: 6000, positions: { NVDA: { opened: '2026-12-01', source: 'Rep. A' } } };
const html = C.fmBotCard(invested);
if (!/\$NVDA/.test(html) || /100% IN CASH/.test(html)) fail('holdings render');
console.log('OK cards');
""")
    assert "OK cards" in out


def test_story_numbers_trace_to_data():
    """Every % shown in a tile or card must be one of the story's own return fields."""
    out = run_node(PRELUDE + r"""
load('site-config.js'); load('sift-cards.js');
const C = ctx.SiftCards;
const stories = JSON.parse(fs.readFileSync(path.join(root, 'data/trade_stories.json'), 'utf8'));
for (const s of stories.stories) {
  const allowed = new Set([C.pct(s.return_from_trade, 1), C.pct(s.return_from_disclosure, 1)]);
  const html = C.storyTile(s, {}) + C.storyCard(s, {});
  const text = html.replace(/<svg[\s\S]*?<\/svg>/g, '').replace(/<p class="story-meta">[\s\S]*?<\/p>/g, '').replace(/<[^>]+>/g, ' ');
  const shown = text.match(/[+−]?\d+(?:\.\d+)?%/g) || [];
  for (const p of shown) {
    if (!allowed.has(p) && !allowed.has('+' + p)) { console.error('FAIL untraced figure', p, s.id); process.exit(1); }
  }
}
console.log('OK traced');
""")
    assert "OK traced" in out


def test_homepage_structure_and_lazy_loading():
    html = read("index.html")
    assert html.index('id="home-hero"') < html.index('id="home-changes-title"') < html.index('id="winners"')
    assert 'id="winners-row"' not in html and "is-skeleton" not in html
    assert "Forward return since each test began" in html and "Share-price change since disclosure" in html
    assert 'id="copy-bots-mount"' not in html and 'id="winners-mount"' not in html
    assert 'id="winners" href="follow_money.html"' in html
    assert 'id="markets-fresh"' in html
    # The paper-bot data file and markets.js load asynchronously.
    assert not re.search(r'<script[^>]+src="new_experiments_data\.js', html)
    assert not re.search(r'<script[^>]+src="markets\.js', html)
    assert "paper trading, not financial advice" in html.lower()
    assert "fonts.googleapis.com" not in read("styles.css")
    assert "@import" not in read("styles.css")


def test_nav_labels_everywhere():
    chrome = read("site-chrome.js")
    primary = ("Dashboard", "Paper Bots", "Scoreboard", "Backtests", "Paper Trail")
    order = [chrome.index(f'label: "{label}"') for label in primary]
    assert order == sorted(order)
    for label in ("Paper Trail", "Paper Bots", "Meme Coins", "XRP News"):
        assert label in chrome
        for page in CONTENT_PAGES:
            assert f">{label}</a>" in read(page), (page, label)


def test_every_page_has_share_meta():
    titles = {}
    for page in PAGES:
        html = read(page)
        title = re.search(r"<title>(.*?)</title>", html).group(1)
        titles.setdefault(title, []).append(page)
        assert re.search(r'<meta name="description" content="[^"]{40,}"', html), page
        canonical = {"index.html": "", "launch.html": "launch/"}.get(page, page)  # launch.html mirrors the launch/ share landing
        assert f'<link rel="canonical" href="https://butlerwake-alt.github.io/sift/{canonical}"' in html, page
        for prop in ("og:title", "og:description", "og:image", "og:image:alt", "og:url"):
            assert f'property="{prop}"' in html, (page, prop)
        for name in ("twitter:card", "twitter:title", "twitter:description", "twitter:image", "twitter:image:alt"):
            assert f'name="{name}"' in html, (page, name)
        if page in ("index.html", "launch.html"):
            # The homepage and share landing use the square app icon (sift-share-logo.jpg) with a "summary" card on purpose.
            assert 'name="twitter:card" content="summary"' in html and "sift-share-logo.jpg" in html, page
        else:
            assert 'content="summary_large_image"' in html, page
        for img in re.findall(r'content="https://butlerwake-alt\.github\.io/sift/([^"]+\.png)"', html):
            assert (HERE / img).exists(), (page, img)
        if page in CONTENT_PAGES:
            assert 'rel="stylesheet" href="factsheet.css' in html, page
    assert all(len(v) == 1 for v in titles.values()), titles


def test_paper_trail_page_has_explainer_and_fresh_buys():
    html = read("follow_money.html")
    js = read("follow_money.js")
    assert "<title>Paper Trail:" in html
    assert "<h1>Paper Trail</h1>" in html
    assert "Paper Trail tracks public stock buys filed by members of Congress and corporate insiders" in html
    assert 'id="fm-fresh-buys"' in html
    assert "Freshly Disclosed Buys" in html
    assert 'data-fresh-filter="fast"' in html
    assert 'data-fresh-filter="cluster"' in html
    assert "renderFreshBuys" in js
    assert "Bought " in js and "Disclosed " in js
    assert "Show all " in js
    assert "Follow the Money" not in html
    assert "Follow the Money" not in js


def test_stories_file_shape_the_ui_depends_on():
    doc = json.loads(read("data/trade_stories.json"))
    assert doc["as_of"]
    for s in doc["stories"]:
        for key in ("id", "headline", "initials", "ticker", "trade_date", "public_date", "return_from_trade",
                    "return_from_disclosure", "win_score", "trader_id"):
            assert key in s, key
        assert len(s["chart"]["points"]) >= 2
