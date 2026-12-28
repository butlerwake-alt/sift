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
const s3 = by('neo-S-NEW-3');
// S-NEW-3 rebalances only on a completed month-end (Pipeline repairs, Dec 3 2026: the running month is never a month-end).
// So the recorded forward ledger can hold sells only on a month's last few days, and no sells means no closed trades.
// (Dec 1-3 "rebalances" seen on Dec 1-3 were phantom: the latest row of the running month was treated as a month-end.)
{
  const sells = s3.ledger.fills.filter((x) => x.side === 'sell');
  for (const x of sells) {
    const d = new Date(String(x.date || x.timestamp).slice(0, 10) + 'T12:00:00Z');
    const monthLen = new Date(Date.UTC(d.getUTCFullYear(), d.getUTCMonth() + 1, 0)).getUTCDate();
    if (d.getUTCDate() < monthLen - 4) fail('S-NEW-3 sell on a non month-end day ' + (x.date || x.timestamp));
  }
  if (!sells.length) eq([s3.closed.count, s3.closed.wins, s3.closed.losses], [0, 0, 0], 'S-NEW-3 closed counts without sells');
  // Matching rules on a synthetic month-end rebalance of the same book: 3 buys Nov 30, 3 sells Dec 31 = 1 win, 2 losses.
  const fx = JSON.parse(JSON.stringify(NEO.strategies.find((s) => s.id === 'S-NEW-3')));
  const fill = (side, symbol, price, qty, day) => ({ timestamp: day + 'T16:00:00-05:00', side, symbol, price, qty, fees: 2.5, pnl: null, reason: 'fixture' });
  fx.forward_fills = [fill('BUY', 'TLT', 80, 40, '2026-11-30'), fill('BUY', 'DBC', 30, 110, '2026-11-30'), fill('BUY', 'LQD', 104, 32, '2026-11-30'),
    fill('SELL', 'TLT', 79, 40, '2026-12-31'), fill('SELL', 'DBC', 31, 110, '2026-12-31'), fill('SELL', 'LQD', 103, 32, '2026-12-31')];
  fx.forward_ledger_complete = true;
  const fxs = L.normalizeNeo(fx, {});
  eq([fxs.closed.count, fxs.closed.wins, fxs.closed.losses], [3, 1, 2], 'synthetic S-NEW-3 closed counts');
}
for (const e of s3.ledger.closed) {
  const buy = e.fills.filter((x) => x.side === 'buy'), sell = e.fills.filter((x) => x.side === 'sell');
  const expect = sell.reduce((a, x) => a + x.qty * x.price, 0) - buy.reduce((a, x) => a + x.qty * x.price, 0) - e.fills.reduce((a, x) => a + x.fees, 0);
  if (Math.abs(e.pnl - expect) > 1e-6) fail('closed pnl traces to fills ' + e.symbol);
}
// The grid keeps inventory: its sells are fills, never closed trades.
const grid = by('neo-B-NEW-3');
// B-NEW-3 fills were corrected Dec 3 2026 (touch fills + monthly reset), so the book now goes flat at times. A closed trade is
// exactly a flat-to-flat episode of the recorded fills; an inventory-keeping grid (open episode) is never counted as closed.
{
  let q = 0, flats = 0;
  for (const x of grid.ledger.fills) { q += x.side === 'buy' ? x.qty : -x.qty; if (Math.abs(q) < 1e-9 && x.side === 'sell') flats++; }
  eq(grid.closed.count, flats, 'grid closed = flat-to-flat episodes');
  if (grid.ledger.open && grid.ledger.open.length === 0 && q > 1e-9) fail('grid open inventory must stay open');
}
if (!grid.events.some((e) => e.kind === 'sold' || e.kind === 'closed')) fail('grid sell events');
if (grid.ledger.fills.length !== grid.fillsRecorded) fail('grid ledger not complete');
// Feed: newest first, gains and losses in one feed, stocks and crypto both present, distinct labels.
// The real S-NEW-3 book has no closed trades until its first completed month-end, so the gain-and-loss mix is checked on a
// synthetic month-end rebalance (buy Dec 10, sell Dec 11) swapped into an otherwise real list.
const fxNeo = JSON.parse(JSON.stringify(NEO));
{
  const t = fxNeo.strategies.find((s) => s.id === 'S-NEW-3');
  const fl = (side, symbol, price, qty, day) => ({ timestamp: day + 'T16:00:00-05:00', side, symbol, price, qty, fees: 2.5, pnl: null, reason: 'fixture' });
  t.forward_fills = [fl('BUY', 'TLT', 80, 40, '2026-12-10'), fl('BUY', 'LQD', 104, 32, '2026-12-10'), fl('SELL', 'TLT', 82, 40, '2026-12-11'), fl('SELL', 'LQD', 102, 32, '2026-12-11')];
  t.forward_ledger_complete = true;
}
// A changing live ledger must not push the two fixture closes out of the test.
const mixed = L.build({ sift: SIFT, neo: fxNeo, copy: COPY });
const recent = L.activityFeed(mixed, { n: 7 });
eq(recent.length, 7, 'latest seven events');
if (!recent.some(e => e.family === 'stocks') || !recent.some(e => e.family === 'crypto')) fail('recent feed family coverage');
const feed = L.activityFeed(mixed.filter(s => s.key === 'neo-S-NEW-3' || s.key === 'neo-B-NEW-3'), { n: 7, minPerFamily: 3 });
for (let i = 1; i < feed.length; i++) if (feed[i].day > feed[i - 1].day) fail('feed order');
const labels = new Set(feed.map((e) => e.label));
if (!labels.has('Closed for a gain') || !labels.has('Closed for a loss')) fail('gain and loss in one feed ' + [...labels]);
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
// No event for a strategy without recorded fills.
// desk-9 has no recorded fills; its only events are the symbols-and-date update-log rows checked above.
if (by('neo-B-NEW-1').events.length || by('desk-9').events.some((e) => e.source !== 'update-log')) fail('events invented');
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
// A strategy with a single recorded mark explains why no chart is drawn yet (synthetic: real books keep gaining marks).
const one = Object.assign({}, by('neo-B-NEW-6'));
one.curve = one.curve.slice(0, 1);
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
// The pick is the eligible strategy with the newest recorded activity day (real data moves daily, so derive it).
const eligible = list.filter((st) => !st.planned && !st.notStarted && !st.stale && !st.viral && !st.excluded && st.events.length);
const newestDay = eligible.map((st) => st.events[0].day).sort().at(-1);
eq(pick.st.events[0].day, newestDay, 'newest recorded activity wins');
if (/return/i.test(pick.reason.replace('not by return', ''))) fail('reason must not cite return');
if (!/Chosen by activity, not by return/.test(pick.reason)) fail('reason states the basis');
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
if (!/Forward results: none yet/.test(emptyHtml) || !/Dashboard threshold/.test(emptyHtml) || /Proven/.test(emptyHtml)) fail('empty state');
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
// The QQQ benchmark moves every day (-3.17% on Dec 1, -7.43% on Dec 11), so trace it to the recorded path instead of a fixed snapshot.
{
  const pts = SIFT.strategies.find((s) => s.n === 9).benchmark.points;
  const want = pts[pts.length - 1].equity / pts[0].equity - 1;
  if (Math.abs(d9.benchRet - want) > 0.0001) fail('desk-9 bench ' + d9.benchRet + ' vs path ' + want);
}
// New-experiment forward benchmark path is the recorded forward/equity.csv column on identical dates.
const n3 = by('neo-S-NEW-3');
eq(n3.curve.map((p) => p.date), n3.benchCurve.map((p) => p.date), 'same dates');
if (Math.abs(n3.benchRet - n3.benchCurve[n3.benchCurve.length - 1].equity / 10000 + 1) > 1e-9) fail('bench return traces to path');
// Home selection keeps copy bots visible in Stocks & ETFs and never mixes families in a filter.
const stocks = L.homeSelection(list, 'stocks', 6), crypto = L.homeSelection(list, 'crypto', 6), all = L.homeSelection(list, 'all', 6);
if (!stocks.some((s) => s.source === 'copy')) fail('copy bots in stocks');
if (stocks.some((s) => s.family !== 'stocks') || crypto.some((s) => s.family !== 'crypto')) fail('family filter');
if (all.some((s) => s.viral || s.notStarted || s.source === 'copy') ) fail('all view excludes viral checks, unstarted and copy');
// Experiments stay labeled; copy bots keep their Paper Trail link.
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
  if (h.includes('Why we picked this')) fail(label + ' still shows strategy rationale');
  return h;
}
const std = ['Forward paper', 'Trade log', 'Historical backtest', 'Rules'];
for (const s of SIFT.strategies) {
  const rec = (BT.strategies || []).find((x) => x.n === s.n) || null;
  render(FS.fromDesk(s, rec, {}), 'desk-' + s.n, std);
}
for (const s of NEO.strategies) render(FS.fromNewExperiment(s), s.id, std);
for (const b of COPY.bots) render(FS.fromNewExperiment(b), b.id, std);
// Tab order is fixed.
const h = render(FS.fromNewExperiment(NEO.strategies.find((s) => s.id === 'S-NEW-3')), 'order', std);
const order = std.map((t) => h.indexOf('>' + t + '</button>'));
if (order.some((v, i) => i && v < order[i - 1])) fail('tab order');
// The forward view carries return, benchmark, difference, drawdown, exposure, closed trades, holdings and the test window.
for (const needle of ['Test window', 'Forward return', 'SPY, same dates', 'Difference', 'Max forward drawdown', 'Exposure', 'Closed trades', 'Current holdings', 'Strategy versus benchmark']) {
  if (!h.includes(needle)) fail('forward view missing ' + needle);
}
// Trade log expands supported entries with fills, fees and matched P&L; deep link opens the entry.
ctx.location.search = '?id=S-NEW-3&view=trades&trade=e1';
const deepSrc = JSON.parse(JSON.stringify(NEO.strategies.find((s) => s.id === 'S-NEW-3')));
    // Synthetic month-end rebalance so a closed trade exists to deep-link to (the real S-NEW-3 book has none yet).
    { const fl = (side, symbol, price, qty, day) => ({ timestamp: day + 'T16:00:00-05:00', side, symbol, price, qty, fees: 2.5, pnl: null, reason: 'fixture' });
      deepSrc.forward_fills = [fl('BUY', 'TLT', 80, 40, '2026-11-30'), fl('BUY', 'LQD', 100, 30, '2026-11-30'), fl('SELL', 'TLT', 82, 40, '2026-12-31'), fl('SELL', 'LQD', 104, 30, '2026-12-31')]; deepSrc.forward_ledger_complete = true; }
    const deep = FS.fromNewExperiment(deepSrc);
eq(deep.defaultView, 'trades', 'view param'); eq(deep.openTrade, 'e1', 'trade param');
const dh = render(deep, 'deep', std);
if (!/id="trade-e1"><details open>/.test(dh) || !/Realized P&amp;L = sell proceeds/.test(dh) || !/Closed for a gain/.test(dh)) fail('deep link entry');
ctx.location.search = '';
// Candle replay is its own labeled view for the BTC/ETH lab, and the replay is not called a recorded ledger or "Live".
const lab = FS.fromCryptoLab({ name: '60-day momentum', display_name: 'Sixty-Day Coin Trend', family: 'Bot Strategy', plain: 'p', why: 'w', why_fail: 'f', rules: ['r'] }, 'BTC-USD',
  { return: -0.05, benchmark: 0.02, maxDrawdown: -0.12, halted: true, position: 'Cash', end: '2026-11-27', fills: [{ date: '2026-01-02', side: 'Buy', price: 100, units: 1, fee: 0.375 }, { date: '2026-01-09', side: 'Sell', price: 90, units: 1, fee: 0.34 }] }, 'historical', { status: 'Forward candles are unavailable or incomplete. Reload to retry.' });
const lh = render(lab, 'lab', ['Candle replay', 'Trade log', 'Historical backtest', 'Rules']);
if (!/not a recorded paper ledger/.test(lh) || !/Closed for a loss/.test(lh)) fail('lab replay copy and matched close');
if (lh.indexOf('>Forward paper</button>') >= 0) fail('lab should not offer a Forward paper tab');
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
const events = L.activityFeed(list.filter(s => s.source !== 'copy'), { n: 7 });
if (events.length ? !feed.includes('lab-feed') : !feed.includes('No paper trades recorded')) fail('feed html');
if (events.some(e => !feed.includes(e.day))) fail('feed dates');
if (/FM-COPY-/.test(feed)) fail('copy bots leaked into the homepage');
if (!/Forward results: none yet/.test(hosts['lab-forward'].innerHTML)) fail('forward results empty state');
if (!/Forward return/.test(hosts['lab-cards'].innerHTML) || !/Max drawdown/.test(hosts['lab-cards'].innerHTML)) fail('forward result cards');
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
