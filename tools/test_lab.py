#!/usr/bin/env python3
"""Paper Strategy Lab: ledger matching, activity feed, strategy to watch, Forward results gate, number states,
factsheet tabs, and the data-side forward ledger. Everything runs against the real data files plus small synthetic cases."""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE / "paper_tests"))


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
const ctx = {
  console, Date, Math, Number, String, Array, Object, JSON, Intl, isFinite, isNaN, parseInt, parseFloat, URLSearchParams,
  encodeURIComponent, setTimeout() {}, clearTimeout() {}, Promise,
  location: { search: '', hash: '', pathname: '/sift/index.html' },
  document: { getElementById: () => null, querySelectorAll: () => [], querySelector: () => null, documentElement: { getAttribute() { return 'dark'; } }, head: { appendChild() {} }, createElement() { return { setAttribute() {}, dataset: {} }; } },
  addEventListener() {},
};
ctx.window = ctx; ctx.globalThis = ctx;
vm.createContext(ctx);
function load(name) { vm.runInContext(fs.readFileSync(path.join(root, name), 'utf8'), ctx, { filename: name }); }
function parseAssign(file, prefix) {
  const text = fs.readFileSync(path.join(root, file), 'utf8');
  let i = text.indexOf(prefix) + prefix.length;
  while (text[i] && /\s|=/.test(text[i])) i++;
  return JSON.parse(text.slice(i).replace(/;\s*$/, ''));
}
const fail = (m) => { console.error('FAIL ' + m); process.exit(1); };
const eq = (a, b, m) => { if (JSON.stringify(a) !== JSON.stringify(b)) fail(m + ' expected ' + JSON.stringify(b) + ' got ' + JSON.stringify(a)); };
load('site-config.js'); load('lab.js'); load('lab-ui.js');
const L = ctx.SiftLab, UI = ctx.SiftLabUI;
const SIFT = parseAssign('data.js', 'const SIFT');
const NEO = parseAssign('new_experiments_data.js', 'window.NEW_EXPERIMENTS');
const COPY = JSON.parse(fs.readFileSync(path.join(root, 'data/follow_money_bots.json'), 'utf8'));
const list = L.build({ sift: SIFT, neo: NEO, copy: COPY });
const by = (key) => list.find((s) => s.key === key);
"""


def test_ledger_matching_rules():
    out = run_node(PRELUDE + r"""
const f = (side, symbol, price, qty, fees, day, pnl) => ({ timestamp: day, side, symbol, price, qty, fees, pnl: pnl == null ? '' : pnl, reason: '' });
// Full close: pnl = proceeds - cost - fees.
let led = L.buildLedger([f('BUY', 'AAA', 10, 10, 1, '2026-12-01'), f('SELL', 'AAA', 12, 10, 1, '2026-12-02')]);
eq(led.closed.length, 1, 'one closed');
if (Math.abs(led.closed[0].pnl - (120 - 100 - 2)) > 1e-9) fail('pnl ' + led.closed[0].pnl);
eq(led.closed[0].basis, 'fills', 'basis');
// A sell alone is never a closed trade.
led = L.buildLedger([f('SELL', 'AAA', 12, 10, 1, '2026-12-02')]);
eq(led.closed.length, 0, 'lone sell not closed'); eq(led.entries[0].status, 'unmatched', 'unmatched');
// Partial sells keep the position open: no closed trade, no P&L claimed (grid style).
led = L.buildLedger([f('BUY', 'BTC', 100, 1, 0, '2026-12-01'), f('BUY', 'BTC', 110, 1, 0, '2026-12-01'), f('SELL', 'BTC', 110, 1, 0, '2026-12-02')]);
eq(led.closed.length, 0, 'partial stays open'); eq(led.entries[0].status, 'open', 'open'); eq(led.entries[0].partialSells, 1, 'partial count');
// Sells that eventually flatten the episode close it using total cash flows.
led = L.buildLedger([f('BUY', 'BTC', 100, 2, 0, '2026-12-01'), f('SELL', 'BTC', 110, 1, 0, '2026-12-02'), f('SELL', 'BTC', 90, 1, 0, '2026-12-03')]);
eq(led.closed.length, 1, 'flat after two sells'); if (Math.abs(led.closed[0].pnl - (-0)) > 1e-9) fail('flat pnl ' + led.closed[0].pnl);
eq(L.closeLabel(0).label, 'Closed at break-even', 'break-even label');
// Oversell never produces a closed trade.
led = L.buildLedger([f('BUY', 'AAA', 10, 1, 0, '2026-12-01'), f('SELL', 'AAA', 12, 2, 0, '2026-12-02')]);
eq(led.closed.length, 0, 'oversell not closed');
// Recorded pnl on every sell wins over the computed figure; a buy's pnl of 0 is ignored.
led = L.buildLedger([f('buy', 'AAA', 10, 1, 0, '2026-12-01', 0), f('sell', 'AAA', 12, 1, 0, '2026-12-02', 5)]);
eq(led.closed[0].pnl, 5, 'recorded pnl'); eq(led.closed[0].basis, 'recorded', 'recorded basis');
// Missing fees are flagged, never invented as zero.
led = L.buildLedger([f('BUY', 'AAA', 10, 1, '', '2026-12-01'), f('SELL', 'AAA', 12, 1, '', '2026-12-02')]);
eq(led.closed[0].feesComplete, false, 'fees incomplete'); eq(led.fills[0].fees, null, 'fee null');
// Closed-trade counts are only reported for a complete ledger.
led = L.buildLedger([f('BUY', 'AAA', 10, 1, 0, '2026-12-01'), f('SELL', 'AAA', 12, 1, 0, '2026-12-02')], { complete: false });
eq(led.closedCount, null, 'incomplete ledger count');
// Other sides (a perp hedge) are listed, never matched.
led = L.buildLedger([f('BUY_SPOT', 'BTC', 100, 1, 0, '2026-12-01'), f('SHORT_PERP', 'BTC-PERP', 100, 1, 0, '2026-12-01')]);
eq(led.closed.length, 0, 'hedge not closed'); eq(led.entries.map((e) => e.status).sort(), ['open', 'other'], 'hedge entries');
console.log('OK ledger');
""")
    assert "OK ledger" in out


def test_real_ledgers_and_feed():
    out = run_node(PRELUDE + r"""
// S-NEW-1 has a matched closed trade; S-NEW-3 currently sits in open buys only.
const s1 = by('neo-S-NEW-1');
eq([s1.closed.count, s1.closed.wins, s1.closed.losses], [1, 1, 0], 'S-NEW-1 closed counts');
const s3 = by('neo-S-NEW-3');
eq(s3.closed.count, 0, 'S-NEW-3 open buys are not closed trades');
if (!s3.ledger.fills.length) fail('S-NEW-3 still records fills');
for (const e of s1.ledger.closed) {
  if (e.basis === 'recorded') {
    if (typeof e.pnl !== 'number') fail('recorded closed pnl missing ' + e.symbol);
    continue;
  }
  const buy = e.fills.filter((x) => x.side === 'buy'), sell = e.fills.filter((x) => x.side === 'sell');
  const feeSum = e.fills.reduce((a, x) => a + (typeof x.fees === 'number' ? x.fees : 0), 0);
  const expect = sell.reduce((a, x) => a + x.qty * x.price, 0) - buy.reduce((a, x) => a + x.qty * x.price, 0) - feeSum;
  if (Math.abs(e.pnl - expect) > 1e-6) fail('closed pnl traces to fills ' + e.symbol);
}
// The grid may close full episodes; when it does, closed counts come from the ledger. Partial inventory sells stay fills.
const grid = by('neo-B-NEW-3');
if (grid.ledger.fills.length !== grid.fillsRecorded) fail('grid ledger not complete');
if (grid.events.some((e) => e.kind === 'sold' && /Closed/.test(e.label))) fail('sell labeled closed');
// Feed: newest first, stocks and crypto both present, fills stay distinct from closed trades.
const feed = L.activityFeed(list, { n: 12 });
for (let i = 1; i < feed.length; i++) if (feed[i].day > feed[i - 1].day) fail('feed order');
const labels = new Set(feed.map((e) => e.label));
if (![...labels].some((l) => /Bought|Sold|Closed|Pending/.test(l))) fail('expected activity labels ' + [...labels]);
if (!feed.some((e) => e.family === 'stocks') || !feed.some((e) => e.family === 'crypto')) fail('both families');
for (const e of feed) {
  if (e.kind === 'closed' && (typeof e.pnl !== 'number' || !/trade=e\d+/.test(e.href))) fail('closed needs pnl and trade link');
  if (e.kind !== 'closed' && e.pnl != null) fail('only closed trades carry pnl');
  if (e.kind === 'sold' && /Closed/.test(e.label)) fail('sell labeled closed');
}
// Desk update-log rows: symbols and date only, never a closed trade or a P&L.
const logEvents = list.flatMap((s) => s.events).filter((e) => e.source === 'update-log');
if (!logEvents.length) fail('expected update-log events');
if (logEvents.some((e) => e.kind === 'closed' || e.pnl != null)) fail('update log must not claim P&L');
// Cash bots with no fills stay quiet; desk strategies may emit update-log rows without inventing P&L.
if (by('neo-B-NEW-1').events.length) fail('events invented for cash bot with no fills');
if (by('desk-9').events.some((e) => e.kind === 'closed' || e.pnl != null)) fail('desk update-log must not claim closed P&L');
console.log('OK feed');
""")
    assert "OK feed" in out


def test_number_states_are_distinct():
    out = run_node(PRELUDE + r"""
const zero = UI.valueHtml(0, UI.pct, {});
const na = UI.valueHtml(null, UI.pct, {});
const ns = UI.valueHtml(null, UI.pct, { notStarted: true });
const stale = UI.valueHtml(0.012, UI.pct, { stale: true });
const loss = UI.valueHtml(-0.0591, UI.pct, {});
const gain = UI.valueHtml(0.0123, UI.pct, {});
if (!/is-zero/.test(zero) || !/0\.00%/.test(zero) || /Not reported/.test(zero)) fail('zero ' + zero);
if (!/is-na/.test(na) || !/Not reported/.test(na)) fail('na');
if (!/is-notstarted/.test(ns) || !/Not started/.test(ns)) fail('notstarted');
if (!/is-stale-val/.test(stale)) fail('stale value');
if (!/−5\.91%/.test(loss) || !/▼/.test(loss) || !/is-down/.test(loss)) fail('loss sign + glyph ' + loss);
if (!/\+1\.23%/.test(gain) || !/▲/.test(gain)) fail('gain sign + glyph');
// Real data: B-NEW-1 sits in cash at a genuine 0.00%; SEASONS never started; Scale-In is a stale mark; B-NEW-6 has 1 mark.
const cash = by('neo-B-NEW-1');
eq(cash.ret, 0, 'cash return'); eq(cash.position.kind, 'cash', 'cash position');
if (!/lab-v is-zero/.test(UI.cardHtml(cash))) fail('cash card shows a genuine zero');
const seasons = by('desk-7');
if (!seasons.notStarted || !/Not started/.test(UI.cardHtml(seasons)) || /is-zero/.test(UI.cardHtml(seasons))) fail('not started card');
const stale1 = by('desk-1');
if (!stale1.stale || !/Stale mark/.test(UI.cardHtml(stale1)) || !/is-stale/.test(UI.cardHtml(stale1))) fail('stale card');
const one = Object.assign({}, by('neo-B-NEW-6'), { curve: [{ date: '2026-11-30', equity: 10000 }], benchCurve: [{ date: '2026-11-30', equity: 10000 }], days: 1 });
if (!/Chart starts after the second mark/.test(UI.cardHtml(one))) fail('single-mark chart note');
// A losing strategy can beat a falling benchmark; absolute return and the difference both print, with units.
const z = by('desk-2');
if (!(z.ret < 0 && z.benchRet < 0 && z.diffPts > 0)) fail('desk-2 should be down but ahead of a falling benchmark');
const html = UI.cardHtml(z);
if (!/Still down, but ahead of a benchmark that fell more/.test(html) || !/percentage points vs BTC/.test(html) || !/% of the \$10,000 book/.test(html)) fail('beats-falling-benchmark copy');
console.log('OK states');
""")
    assert "OK states" in out


def test_risk_states_and_halted_only_when_recorded():
    out = run_node(PRELUDE + r"""
// Recorded forward breach: shown beside forward numbers, "Halted" is not inferred from it.
const breach = by('desk-21');
if (!breach.breach.forward || breach.breach.halted) fail('desk-21 forward breach, no halt');
const bh = UI.cardHtml(breach);
if (!/Forward limit breached · still tracking/.test(bh)) fail('breach chip');
if (/Halted/.test(bh)) fail('halted invented');
// Historical-only breach: forward drawdown 0.00%, labeled as backtest context and not as a forward breach.
const hist = by('neo-S-NEW-5');
if (hist.breach.forward || !hist.breach.historical) fail('S-NEW-5 historical only');
const hh = UI.cardHtml(hist);
if (/Forward limit breached/.test(hh)) fail('historical shown as forward');
if (!/Historical backtest<\/span> max drawdown/.test(hh) || !/Historical breach only/.test(hh)) fail('historical context label');
if (!/Viral-prompt check · not a winner/.test(hh)) fail('viral label');
// Profitable but with a forward breach: both facts side by side.
const nas = by('desk-9');
if (!(nas.ret > 0 && nas.breach.forward)) fail('desk-9 profitable with breach');
// A recorded halt shows Halted.
const halted = JSON.parse(JSON.stringify(NEO.strategies.find((s) => s.id === 'S-NEW-3'))); halted.status = 'Halted';
const hs = L.normalizeNeo(halted, {});
if (!hs.breach.halted || !/Halted · in cash/.test(UI.cardHtml(hs))) fail('recorded halt');
console.log('OK risk');
""")
    assert "OK risk" in out


def test_strategy_to_watch_uses_activity_not_return():
    out = run_node(PRELUDE + r"""
const pick = L.pickWatch(list);
if (!pick || !pick.st) fail('watch pick missing');
if (!/Chosen by activity, not by return|Not a ranking/.test(pick.reason)) fail('reason states the basis');
if (/Best paper bot|winner/i.test(pick.reason.replace(/not a winner/gi, ''))) fail('watch reason must not use a winner label');
// Synthetic: the best return does not win; the newest recorded activity does.
const mk = (id, ret, day, extra) => Object.assign({ key: id, id, name: id, source: 'new', family: 'stocks', planned: false, notStarted: false, stale: false, viral: false, excluded: false,
  start: '2026-11-01', ret, events: day ? [{ day, kind: 'bought', fills: 1, symbols: ['X'] }] : [], ledger: {}, stage: { label: 'Early results' } }, extra || {});
const picks = L.pickWatch([mk('rich', 0.5, '2026-11-20'), mk('active', -0.02, '2026-12-01')]);
eq(picks.st.id, 'active', 'activity over return');
eq(L.pickWatch([mk('viral', 0, '2026-12-01', { viral: true }), mk('stale', 0, '2026-12-01', { stale: true }), mk('ok', 0, '2026-11-02')]).st.id, 'ok', 'viral and stale never featured');
const fallback = L.pickWatch([mk('quiet', 0.3, null, { start: '2026-11-05' }), mk('newer', -0.1, null, { start: '2026-11-30' })]);
eq([fallback.basis, fallback.st.id], ['newest', 'newer'], 'fallback is newest experiment with a stated reason');
if (!/Not a ranking/.test(fallback.reason)) fail('fallback reason');
const tile = UI.watchTileHtml(pick);
if (!/Paper strategy to watch/.test(tile) || !/tracked/.test(tile) || !/forward breach|Forward limit breached/i.test(tile)) fail('tile content ' + tile);
if (/Best paper bot|winner/i.test(tile.replace('not a winner', ''))) fail('tile must not use a winner label');
console.log('OK watch');
""")
    assert "OK watch" in out


def test_forward_results_gate():
    out = run_node(PRELUDE + r"""
const none = L.forwardResults(list);
eq(none.qualifiers.length, 0, 'nothing qualifies in today\'s data');
eq(none.minClosed, 15, 'default closed-trade setting');
const emptyHtml = UI.forwardResultsHtml(none);
if (!/Forward results: none yet/.test(emptyHtml) || !/FORWARD_RESULTS_MIN_CLOSED_TRADES/.test(emptyHtml) || /Proven/.test(emptyHtml)) fail('empty state');
const base = () => ({ key: 'k', id: 'K-1', name: 'Mature', source: 'new', family: 'stocks', href: 'bots.html?id=K-1', planned: false, notStarted: false, stale: false, viral: false, excluded: false,
  days: 400, ret: 0.08, benchRet: 0.05, benchMatches: true, benchName: 'SPY', maxDd: -0.06, closed: { count: 20, wins: 12, losses: 8 }, breach: { forward: false, halted: false, historical: false }, events: [] });
eq(L.forwardResults([base()]).qualifiers.length, 1, 'fully qualified');
const cases = {
  young: { days: 364 }, fewTrades: { closed: { count: 14 } }, unknownTrades: { closed: { count: null } }, losing: { ret: -0.01 }, behind: { benchRet: 0.09 }, noBench: { benchRet: null },
  breach: { maxDd: -0.12, breach: { forward: true, halted: false, historical: false } }, halted: { breach: { forward: false, halted: true, historical: false } },
  unknownDd: { maxDd: null }, stale: { stale: true }, viral: { viral: true }, excluded: { excluded: true }, planned: { planned: true }, mismatch: { benchMatches: false }
};
for (const [name, patch] of Object.entries(cases)) {
  if (L.forwardResults([Object.assign(base(), patch)]).qualifiers.length) fail('should not qualify: ' + name);
}
// Display setting is honored and a historical breach alone does not disqualify a forward record.
ctx.SIFT_CONFIG.FORWARD_RESULTS_MIN_CLOSED_TRADES = 25;
eq(L.forwardResults([base()]).qualifiers.length, 0, 'setting raises the bar');
ctx.SIFT_CONFIG.FORWARD_RESULTS_MIN_CLOSED_TRADES = 15;
const histOnly = Object.assign(base(), { breach: { forward: false, halted: false, historical: true } });
eq(L.forwardResults([histOnly]).qualifiers.length, 1, 'historical breach is not a forward breach');
const shown = UI.forwardResultsHtml(L.forwardResults([base()]));
if (!/Forward results/.test(shown) || !/has-results/.test(shown) || /Proven/.test(shown)) fail('highlight html');
console.log('OK forward-results');
""")
    assert "OK forward-results" in out


def test_benchmark_matching_and_selection():
    out = run_node(PRELUDE + r"""
// A desk strategy whose benchmark path ends on another date gets no benchmark return and no difference.
const mism = JSON.parse(JSON.stringify(SIFT.strategies.find((s) => s.n === 9)));
mism.benchmark.points = mism.benchmark.points.slice(0, -1);
const m = L.normalizeDesk(mism, {});
eq([m.benchRet, m.diffPts, m.benchMatches], [null, null, false], 'mismatched dates');
if (!/No matching benchmark on the same dates/.test(UI.contextLine(m))) fail('mismatch copy');
// Desk benchmark return matches the recorded forward note.
const d9 = by('desk-9');
if (!isFinite(d9.benchRet) || !d9.benchCurve || !d9.benchCurve.length) fail('desk-9 bench missing');
const d9Expect = d9.benchCurve[d9.benchCurve.length - 1].equity / 10000 - 1;
if (Math.abs(d9.benchRet - d9Expect) > 1e-9) fail('desk-9 bench ' + d9.benchRet);
// New-experiment forward benchmark path is the recorded forward/equity.csv column on identical dates.
const n3 = by('neo-S-NEW-3');
eq(n3.curve.map((p) => p.date), n3.benchCurve.map((p) => p.date), 'same dates');
if (Math.abs(n3.benchRet - n3.benchCurve[n3.benchCurve.length - 1].equity / 10000 + 1) > 1e-9) fail('bench return traces to path');
// Home selection keeps copy bots visible in Stocks & ETFs and never mixes families in a filter.
const stocks = L.homeSelection(list, 'stocks', 6), crypto = L.homeSelection(list, 'crypto', 6), all = L.homeSelection(list, 'all', 6);
if (!stocks.some((s) => s.source === 'copy')) fail('copy bots in stocks');
if (stocks.some((s) => s.family !== 'stocks') || crypto.some((s) => s.family !== 'crypto')) fail('family filter');
if (all.some((s) => s.viral || s.notStarted || s.source === 'copy')) fail('all view excludes viral checks, unstarted and copy');
if (all.length && all[0].ret != null && all[all.length - 1].ret != null && all[0].ret < all[all.length - 1].ret) fail('all ordered by return high to low');
// Experiments stay labeled; copy bots keep their Follow the Money link.
if (!by('neo-S-NEW-1').experiment) fail('New experiment label');
const copyHtml = UI.cardHtml(by('copy-FM-COPY-1'));
if (!/follow_money\.html/.test(copyHtml) || !/bots\.html\?id=FM-COPY-1/.test(copyHtml)) fail('copy bot links');
console.log('OK selection');
""")
    assert "OK selection" in out


def test_factsheet_tabs_render_for_every_kind():
    out = run_node(PRELUDE + r"""
load('factsheet.js');
const FS = ctx.SiftFactsheet;
FS.ensureChartsLib = () => Promise.resolve(null);
const BT = JSON.parse(fs.readFileSync(path.join(root, 'data/backtest_by_year.json'), 'utf8'));
ctx.SIFT = SIFT;
function stubHost() {
  const node = { outerHTML: '', innerHTML: '', clientWidth: 640, clientHeight: 260, addEventListener() {}, querySelectorAll() { return []; }, setAttribute() {}, querySelector() { return node; } };
  return { innerHTML: '', querySelector() { return node; } };
}
function render(model, label, expect) {
  const host = stubHost();
  FS.render(host, model);
  const h = host.innerHTML;
  for (const tab of expect) if (!h.includes('>' + tab + '</button>')) fail(label + ' missing tab ' + tab);
  if (h.includes('>Live<') || /\bLive\b/.test(h.replace(/<[^>]+>/g, ' '))) fail(label + ' must say Forward paper, not Live');
  if (!h.includes('Why we picked this')) fail(label + ' why');
  return h;
}
const std = ['Forward Test', 'Trade log', 'Historical Backtest', 'Rules', 'Methodology'];
for (const s of SIFT.strategies) {
  const rec = (BT.strategies || []).find((x) => x.n === s.n) || null;
  render(FS.fromDesk(s, rec, {}), 'desk-' + s.n, std);
}
for (const s of NEO.strategies) render(FS.fromNewExperiment(s), s.id, std);
for (const b of COPY.bots) render(FS.fromNewExperiment(b), b.id, std);
// Order: result/metrics/chart lead first; Why lives under Methodology.
const h = render(FS.fromNewExperiment(NEO.strategies.find((s) => s.id === 'S-NEW-3')), 'order', std);
if (!(h.indexOf('data-fs="lead"') < h.indexOf('role="tablist"'))) fail('lead before tabs');
if (!(h.indexOf('>Methodology</button>') > h.indexOf('>Rules</button>'))) fail('methodology after rules');
const order = std.map((t) => h.indexOf('>' + t + '</button>'));
if (order.some((v, i) => i && v < order[i - 1])) fail('tab order');
// Lead carries result, date range, benchmark, drawdown, then chart and trade log.
for (const needle of ['Forward return', 'Date range', 'Max drawdown', 'Equity chart', 'Trade log', 'Current positions or cash', 'Why we picked this']) {
  if (!h.includes(needle)) fail('lead/detail missing ' + needle);
}
// Trade log expands supported entries with fills, fees and matched P&L; deep link opens the entry.
ctx.location.search = '?id=S-NEW-3&view=trades&trade=e1';
const deep = FS.fromNewExperiment(NEO.strategies.find((s) => s.id === 'S-NEW-3'));
eq(deep.defaultView, 'trades', 'view param'); eq(deep.openTrade, 'e1', 'trade param');
const dh = render(deep, 'deep', std);
if (!/id="trade-e1"><details open>/.test(dh)) fail('deep link entry');
if (!/Realized P&amp;L = sell proceeds|Realized P&amp;L: none until the position is flat|fills/.test(dh)) fail('deep link fill detail');
ctx.location.search = '';
// Candle replay is its own labeled view for the BTC/ETH lab, and the replay is not called a recorded ledger or "Live".
const lab = FS.fromCryptoLab({ name: '60-day momentum', display_name: 'Sixty-Day Coin Trend', family: 'Bot Strategy', plain: 'p', why: 'w', why_fail: 'f', rules: ['r'] }, 'BTC-USD',
  { return: -0.05, benchmark: 0.02, maxDrawdown: -0.12, halted: true, position: 'Cash', end: '2026-11-27', fills: [{ date: '2026-01-02', side: 'Buy', price: 100, units: 1, fee: 0.375 }, { date: '2026-01-09', side: 'Sell', price: 90, units: 1, fee: 0.34 }] }, 'historical', { status: 'Forward candles are unavailable or incomplete. Reload to retry.' });
const lh = render(lab, 'lab', ['Candle replay', 'Trade log', 'Historical Backtest', 'Rules', 'Methodology']);
if (!/not a recorded paper ledger/.test(lh) || !/Closed for a loss/.test(lh)) fail('lab replay copy and matched close');
if (lh.indexOf('>Forward Test</button>') >= 0 || lh.indexOf('>Forward paper</button>') >= 0) fail('lab should not offer a Forward Test tab');
console.log('OK factsheet tabs');
""")
    assert "OK factsheet tabs" in out


def test_homepage_runtime_mount():
    """Drive mountHome with a recording DOM stub: feed, forward-results empty state, tab and filter wiring."""
    out = run_node(PRELUDE + r"""
const hosts = {};
const mk = (id) => (hosts[id] = hosts[id] || { id, innerHTML: '', textContent: '', dataset: {}, hidden: false, listeners: {}, attrs: {}, addEventListener(t, fn) { this.listeners[t] = fn; }, setAttribute(k, v) { this.attrs[k] = v; }, getAttribute(k) { return this.attrs[k]; }, querySelectorAll() { return []; }, querySelector() { return null; } });
const mount = { dataset: {}, querySelector(sel) { return sel.startsWith('#') ? mk(sel.slice(1)) : null; }, querySelectorAll(sel) { return []; } };
ctx.addEventListener = () => {};
UI.mountHome(mount, list);
const feed = hosts['lab-feed'].innerHTML;
if (!/lab-feed|dash-act-list/.test(feed)) fail('feed html');
if (!/Sold|Bought|Closed|Pending|fill|Waiting/i.test(feed)) fail('feed activity rows');
if (!/Forward results: none yet/.test(hosts['lab-forward'].innerHTML)) fail('forward results empty state');
if (!/Early results/.test(hosts['lab-notice'].textContent) || !/fewer than 90 days/.test(hosts['lab-notice'].textContent)) fail('under-90-day notice');
console.log('OK home mount');
""")
    assert "OK home mount" in out


def test_forward_ledger_publishes_full_recorded_data():
    import forward_ledger as fl

    text = read("new_experiments_data.js")
    board = json.loads(text[text.index("window.NEW_EXPERIMENTS = ") + len("window.NEW_EXPERIMENTS = "):].rstrip().rstrip(";"))
    assert board["strategies"]
    for s in board["strategies"]:
        assert "forward_fills" in s and "forward_ledger_complete" in s, s["id"]
        assert s["forward_ledger_complete"] is True, s["id"]
        assert len(s["forward_fills"]) == s["forward_trades"], s["id"]
        for fill in s["forward_fills"]:
            for key in ("timestamp", "side", "symbol", "price", "qty", "fees", "pnl"):
                assert key in fill, (s["id"], key)
        curve = s.get("forward_benchmark_curve")
        assert curve and [p["date"] for p in curve] == [p["date"] for p in s["equity_curve"]], s["id"]
        # the published benchmark path is the recorded column, so its last mark equals the recorded benchmark equity
        assert abs(curve[-1]["equity"] - s["benchmark_equity"]) < 1e-6, s["id"]
        folder = fl.find_folder(s["id"])
        assert folder is not None and (folder / "forward" / "trades.csv").exists()
    # B-NEW-3 has more than the 12 fills the old capped field carried.
    grid = next(s for s in board["strategies"] if s["id"] == "B-NEW-3")
    assert len(grid["fills"]) <= 12 < len(grid["forward_fills"])


def test_forward_ledger_helpers(tmp_path):
    import forward_ledger as fl

    folder = tmp_path / "X-1"
    (folder / "forward").mkdir(parents=True)
    (folder / "forward" / "trades.csv").write_text(
        "timestamp,side,symbol,price,qty,fees,pnl,reason\n"
        "2026-12-01,BUY,AAA,10,2,0.5,,open\n"
        "2026-12-02,SELL,AAA,12,2,,3.5,close\n"
    )
    (folder / "forward" / "equity.csv").write_text("date,equity,benchmark_spy\n2026-12-01,10000,10000\n2026-12-02,10010,10020\n")
    s = {"id": "X-1", "forward_trades": 2, "benchmark_key": "benchmark_spy"}
    fl.enrich_strategy(s, folder)
    assert s["forward_ledger_complete"] is True
    assert s["forward_fills"][1]["fees"] is None and s["forward_fills"][1]["pnl"] == 3.5
    assert s["forward_fills"][0]["pnl"] is None
    assert s["forward_benchmark_curve"] == [{"date": "2026-12-01", "equity": 10000.0}, {"date": "2026-12-02", "equity": 10020.0}]
    s2 = {"id": "X-1", "forward_trades": 5, "benchmark_key": "benchmark_missing"}
    fl.enrich_strategy(s2, folder)
    assert s2["forward_ledger_complete"] is False and s2["forward_benchmark_curve"] is None


def test_updaters_keep_enriching_the_published_file():
    for rel in ("paper_tests/new_2026_11/update_daily.py", "paper_tests/new_2026_12/update_daily.py"):
        src = read(rel)
        assert "from forward_ledger import enrich_all" in src and "enrich_all(" in src, rel
    dec = read("paper_tests/new_2026_12/update_daily.py")
    assert dec.index("enrich_all(merged_strategies)") < dec.index('(ROOT / "new_experiments_data.js").write_text(js)')


def test_display_setting_is_documented_and_paths_are_relative():
    cfg = read("site-config.js")
    assert "FORWARD_RESULTS_MIN_CLOSED_TRADES: 15" in cfg
    assert "FORWARD_RESULTS_MIN_CLOSED_TRADES" in read("methodology.html")
    assert "FORWARD_RESULTS_MIN_CLOSED_TRADES" in read("README.md")
    # GitHub Pages serves the site under /sift/, so no new surface may use root-absolute URLs.
    for name in ("lab.js", "lab-ui.js", "lab.css", "home.js", "bots.js", "factsheet.js"):
        src = read(name)
        assert not re.search(r"""(?:href|src)=["']/(?!/)""", src), name
        assert not re.search(r"""fetch\(\s*["']/""", src), name
        assert not re.search(r"""url\(\s*["']?/""", src), name
    for page in ("index.html", "bots.html", "strategy.html"):
        html = read(page)
        assert not re.search(r"""(?:href|src)=["']/(?!/)""", html), page
        assert "lab.css" in html and "lab.js" in html and "lab-ui.js" in html, page
    # "Live" is not used on the new surfaces.
    for name in ("lab.js", "lab-ui.js"):
        assert not re.search(r"""["'][^"']*\bLive\b[^"']*["']""", read(name)), name


def test_directory_and_existing_urls_survive():
    bots = read("bots.html")
    for needle in ('id="strategy-directory"', 'id="dir-controls"', 'id="dir-mount"', 'id="crypto-paper-lab"', 'id="fm-copy-bots"', 'id="bots-mount"', 'href="follow_money.html"'):
        assert needle in bots, needle
    js = read("bots.js")
    for needle in ('param("id")', 'param("lab")', "FM-COPY-", "memescan-v2", "crypto-paper-lab", "fm-copy-bots", "mountDirectory"):
        assert needle in js, needle
    assert 'params.get("n")' in read("app.js") and 'params.get("new")' in read("app.js")
    # Old home anchors still resolve: #paper-bots is the lab and #leaderboard is an anchor inside it.
    idx = read("index.html")
    assert 'id="paper-bots"' in idx and 'id="leaderboard"' in idx
    chrome = read("site-chrome.js")
    assert "index.html#leaderboard" in chrome and "scoreboard.html" in chrome and "follow_money.html" in chrome
