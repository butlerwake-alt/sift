// Builds data/desk_view.js (window.DESK_VIEW) for desk.html from SIFT's real paper-test records.
// Called by publish.sh as the non-fatal step "desk_view". Reads data.js, data/markets.json and the same
// ledger files build_data.py reads; never trades, never invents numbers. Paper only.
// A missing or unreadable ledger only drops that strategy's fills/positions (the page shows "not tracked").
// If data.js itself cannot be read the script exits non-zero and the previous data/desk_view.js is kept.
// Usage: node tools/build_desk_view.mjs
import fs from "node:fs";
import path from "node:path";
const SITE = path.resolve(path.dirname(new URL(import.meta.url).pathname), "..");
const W = process.env.SIFT_BOX_ROOT || "/workspace"; // same ledger root build_data.py uses
const OUT = path.join(SITE, "data", "desk_view.js");

// ---- load data.js (const SIFT = {...}) and markets.json ----
const SIFT = new Function(fs.readFileSync(SITE + "/data.js", "utf8") + "; return SIFT;")();
const MK = JSON.parse(fs.readFileSync(SITE + "/data/markets.json", "utf8")).assets;

const r2 = (v, n = 2) => (v == null || !isFinite(v) ? null : Math.round(v * 10 ** n) / 10 ** n);
const csv = (p) => {
  if (!fs.existsSync(p)) return null;
  const lines = fs.readFileSync(p, "utf8").trim().split(/\r?\n/);
  const split = (l) => { const o = []; let c = "", q = false; for (const ch of l) { if (ch === '"') q = !q; else if (ch === "," && !q) { o.push(c); c = ""; } else c += ch; } o.push(c); return o; };
  const h = split(lines[0]);
  return lines.slice(1).map((l) => { const v = split(l); return Object.fromEntries(h.map((k, i) => [k, v[i]])); });
};
const d10 = (s) => String(s).slice(0, 10);

// ---- ledger sources: strategy number -> where its fills live ----
const SOC = W + "/social_paper", REG = W + "/regime_paper";
const UNIFIED = { 4: [SOC, "ema_1d"], 5: [SOC, "botwars_1d"], 6: [SOC, "halving_500"], 9: [SOC, "nasdaq_top5"],
  11: [REG, "s11_breakout"], 12: [REG, "s12_squeeze"], 13: [REG, "s13_btc200"], 14: [REG, "s14_leader_pb"], 15: [REG, "s15_crypto_brk"],
  16: [REG, "s16_crypto_mom3"], 17: [REG, "s17_rotator"], 18: [REG, "s18_tqqq_trend"], 19: [REG, "s19_soxl_trend"], 20: [REG, "s20_resid_mom"],
  21: [REG, "s21_ibs_tqqq"], 22: [REG, "s22_crypto_vt"], 23: [REG, "s23_crypto_burst"], 24: [REG, "s24_crypto_hi365"],
  25: [REG, "s25_crypto_squeeze"], 26: [REG, "s26_crypto_weekly"] };

function whyShort(reason) {
  const m = /target(?: weight)? ([0-9.]+)/i.exec(reason || "");
  if (m) { const t = parseFloat(m[1]); return t === 0 ? "to 0% target" : "to " + r2(t * 100, 0) + "% target"; }
  return (reason || "").replace(/^[^:]*: /, "").slice(0, 70);
}

// Replay fills with average cost. Each fill: {d, s, side, px, qty, usd, fee, pnl?}
function replay(fills) {
  const pos = {}; const trips = []; let realized = 0;
  for (const f of fills) {
    const p = (pos[f.s] ||= { qty: 0, cost: 0, tripPnl: 0, open: null });
    if (f.side === "BUY") {
      const wasFlat = p.qty < 1e-9;
      p.cost += f.usd + f.fee; p.qty += f.qty;
      f.act = wasFlat ? "open" : "add";
      if (wasFlat) { p.tripPnl = 0; p.open = f.d; }
    } else {
      const avg = p.qty > 0 ? p.cost / p.qty : f.px;
      const q = Math.min(f.qty, p.qty > 0 ? p.qty : f.qty);
      const pnl = f.givenPnl != null ? f.givenPnl : f.usd - f.fee - avg * q;
      f.pnl = r2(pnl); realized += pnl; p.tripPnl += pnl;
      p.cost -= avg * q; p.qty -= q;
      if (p.qty < 1e-9 * Math.max(1, f.qty) || p.qty / Math.max(f.qty + p.qty, 1e-12) < 1e-6) { p.qty = 0; p.cost = 0; f.act = "close"; trips.push({ s: f.s, pnl: p.tripPnl, open: p.open, close: f.d }); p.tripPnl = 0; }
      else f.act = "trim";
    }
  }
  return { pos, trips, realized };
}

function readLedger(n) {
  if (UNIFIED[n]) {
    const [base, tag] = UNIFIED[n];
    const rows = csv(base + "/runs/" + tag + "/trades.csv");
    if (!rows) return null;
    const eq = csv(base + "/runs/" + tag + "/equity.csv");
    let st = null; try { st = JSON.parse(fs.readFileSync(base + "/state/" + tag + ".json", "utf8")); } catch (e) {}
    const fills = rows.map((r) => ({ d: d10(r.date), s: r.asset.replace("-USD", ""), side: r.side, px: +r.price, qty: +r.units, usd: +r.dollars, fee: +r.fee, why: whyShort(r.reason) }));
    const targets = st && st.pending_target ? Object.fromEntries(Object.entries(st.pending_target).filter(([, w]) => w > 0).map(([k, w]) => [k.replace("-USD", ""), w])) : null;
    return { kind: "unified", fills, eq, targets, source: tag };
  }
  if (n === 8) { // S&P dip-buy
    const rows = csv(W + "/dipbuy_sp500/trades.csv"); const eq = csv(W + "/dipbuy_sp500/equity.csv");
    const fills = rows.filter((r) => r.event === "ENTRY" || r.event === "EXIT").map((r) => ({ d: d10(r.date), s: r.ticker, side: r.event === "ENTRY" ? "BUY" : "SELL", px: +r.price, qty: +r.shares, usd: +r.price * +r.shares, fee: 0, givenPnl: r.event === "EXIT" ? +r.pnl : null, why: r.event === "ENTRY" ? "dip entry at open" : "exit at open" }));
    const signals = rows.filter((r) => r.event === "SIGNAL").length;
    const pr = csv(W + "/dipbuy_sp500/positions.csv") || [];
    return { kind: "events", fills, eq, targets: null, source: "dipbuy_sp500", extra: { signals }, openRows: pr.map((x) => ({ s: x.ticker, qty: +x.shares, avg: +x.entry_price, cost: +x.entry_price * +x.shares + +x.entry_fee })) };
  }
  if (n === 2 || n === 3) {
    const folder = n === 2 ? "zscore_crypto" : "bollinger_crypto";
    const rows = csv(W + "/" + folder + "/trades.csv"); const eq = csv(W + "/" + folder + "/equity.csv");
    const fills = rows.filter((r) => ["ENTRY", "EXIT", "STOP"].includes(r.event)).map((r) => ({ d: d10(r.date), s: r.coin, side: r.event === "ENTRY" ? "BUY" : "SELL", px: +r.price, qty: +r.units, usd: +r.price * +r.units, fee: 0, givenPnl: r.event === "ENTRY" ? null : +r.pnl, why: r.event === "ENTRY" ? "entry" : r.event === "STOP" ? "stop-loss exit" : "band/mean exit" }));
    const pr = csv(W + "/" + folder + "/positions.csv") || [];
    return { kind: "events", fills, eq, targets: null, source: folder, openRows: pr.map((x) => ({ s: x.coin, qty: +x.units, avg: +x.entry_price, cost: +x.entry_price * +x.units + +x.entry_fee })) };
  }
  return null;
}

// ---- helpers over series ----
function maxDD(vals) { let pk = -Infinity, dd = 0; for (const v of vals) { pk = Math.max(pk, v); dd = Math.min(dd, v / pk - 1); } return dd; }
function ddSeries(vals) { let pk = -Infinity; return vals.map((v) => { pk = Math.max(pk, v); return r2((v / pk - 1) * 100, 2); }); }

const out = { builtFrom: "data.js, data/markets.json, and the paper-test ledgers the site build already reads", asOf: SIFT.asOf, builtAt: SIFT.builtAt,
  lastUpdatedET: SIFT.lastUpdatedET, ddLimit: 10, capital: SIFT.capital, regime: { stock: SIFT.regime.stock.regime, crypto: SIFT.regime.crypto.regime, stockDate: SIFT.regime.stock.date, cryptoDate: SIFT.regime.crypto.date }, strategies: [], ticker: [], checks: [], warnings: [] };

// ticker strip from markets.json (real closes, 1-day change, last 20 closes)
for (const [sym, a] of Object.entries(MK)) {
  const p = a.points; const [d1, c1] = p[p.length - 1], [, c0] = p[p.length - 2];
  out.ticker.push({ sym, name: a.name, kind: a.kind, d: d1, px: c1, chg: r2((c1 / c0 - 1) * 100, 2), spark: p.slice(-20).map((x) => x[1]) });
}

const live = SIFT.strategies.filter((s) => s.points && s.points.length >= 2).sort((a, b) => a.rank - b.rank);
for (const s of live) {
  // align benchmark by date|session
  const key = (p) => p.date + "|" + (p.session || "");
  const bm = new Map((s.benchmark.points || []).map((p) => [key(p), p.equity]));
  const series = s.points.map((p) => ({ d: p.date, e: p.equity, b: bm.has(key(p)) ? bm.get(key(p)) : null }));
  const eqv = series.map((p) => p.e), bv = series.filter((p) => p.b != null).map((p) => p.b);
  const mdd = maxDD(eqv), bdd = bv.length ? maxDD(bv) : null;
  const last = series[series.length - 1];
  const rec = { n: s.n, name: s.name, display: s.display_name || s.name, family: s.family, tagLabel: s.tag, plain: s.plain, rank: s.rank, color: s.color,
    start: s.start, asOf: s.asOf, daysLive: s.daysLive, ended: !!s.stale, benchName: s.benchmark.name, series,
    dd: ddSeries(eqv), bdd: bv.length === series.length ? ddSeries(series.map((p) => p.b)) : null,
    ret: r2((last.e / SIFT.capital - 1) * 100, 2), benchRet: last.b != null ? r2((last.b / SIFT.capital - 1) * 100, 2) : null,
    maxDD: r2(mdd * 100, 2), benchMaxDD: bdd != null ? r2(bdd * 100, 2) : null,
    status: null, forwardText: s.forward, changeLabel: s.change,
    ledger: null };
  // ledger
  let L = null;
  try { L = readLedger(s.n); } catch (e) { out.warnings.push("strategy " + s.n + ": ledger unreadable (" + String(e.message).slice(0, 80) + "); shown as not tracked"); }
  if (L) {
    const fills = L.fills; const R = replay(fills);
    const closed = R.trips; const wins = closed.filter((t) => t.pnl > 0), losses = closed.filter((t) => t.pnl <= 0);
    const gw = wins.reduce((a, t) => a + t.pnl, 0), gl = -losses.reduce((a, t) => a + t.pnl, 0);
    const lastEq = L.eq && L.eq[L.eq.length - 1];
    const pv = lastEq ? +lastEq.positions_value : null;
    // open positions
    const open = L.openRows ? L.openRows.map((o) => ({ ...o })) : Object.entries(R.pos).filter(([, p]) => p.qty > 1e-9).map(([sym, p]) => ({ s: sym, qty: p.qty, avg: p.cost / p.qty, cost: p.cost }));
    // marks: last fill on the final equity date, else single-position derivation, else markets.json close on that date
    const eqDate = lastEq ? d10(lastEq.date) : null;
    for (const o of open) {
      const lf = [...fills].reverse().find((f) => f.s === o.s);
      if (lf && lf.d === eqDate) { o.mark = lf.px; o.markSrc = "last fill at the " + eqDate + " close"; }
    }
    if (open.some((o) => o.mark == null) && open.length === 1 && pv) { open[0].mark = pv / open[0].qty; open[0].markSrc = "positions value / quantity"; }
    if (open.some((o) => o.mark == null)) {
      for (const o of open) if (o.mark == null && MK[o.s]) { const pt = MK[o.s].points.find((x) => x[0] === eqDate); if (pt) { o.mark = pt[1]; o.markSrc = "data/markets.json close"; } }
    }
    let markOK = open.length > 0 && open.every((o) => o.mark != null);
    if (markOK && pv) { const tot = open.reduce((a, o) => a + o.qty * o.mark, 0); const diff = Math.abs(tot / pv - 1); out.checks.push({ n: s.n, name: s.name, markedValue: r2(tot), positionsValue: pv, diffPct: r2(diff * 100, 2) }); if (diff > 0.02) { markOK = false; } }
    if (!markOK) for (const o of open) { delete o.mark; delete o.markSrc; }
    const eqNow = lastEq ? +lastEq.equity : last.e;
    for (const o of open) {
      if (o.mark != null) { o.value = r2(o.qty * o.mark); o.upnl = r2(o.qty * o.mark - o.cost); o.upnlPct = r2((o.mark / o.avg - 1) * 100, 2); o.weight = r2((o.value / eqNow) * 100, 1); }
      o.qty = r2(o.qty, 6); o.avg = r2(o.avg, 4); o.cost = r2(o.cost); if (o.mark != null) o.mark = r2(o.mark, 4);
      if (L.targets && L.targets[o.s] != null) o.target = r2(L.targets[o.s] * 100, 1);
    }
    const sells = fills.filter((f) => f.side === "SELL");
    rec.ledger = { source: L.source, fills: fills.map((f) => ({ d: f.d, s: f.s, side: f.side, act: f.act, px: r2(f.px, 4), qty: r2(f.qty, 6), usd: r2(f.usd), fee: r2(f.fee, 4), pnl: f.pnl != null && f.side === "SELL" ? f.pnl : null, why: f.why })),
      fillCount: fills.length, sellCount: sells.length, openedCount: fills.filter((f) => f.act === "open").length,
      closedTrips: closed.length, trips: closed.map((t) => ({ s: t.s, open: t.open, close: t.close, pnl: r2(t.pnl) })).reverse(), wins: wins.length, losses: losses.length, winRate: closed.length ? r2((wins.length / closed.length) * 100, 1) : null,
      profitFactor: closed.length && gl > 0 ? r2(gw / gl, 2) : (closed.length && gw > 0 ? null : null), pfNote: closed.length && gl === 0 && gw > 0 ? "no losing round trips yet" : null,
      grossWin: r2(gw), grossLoss: r2(gl), realized: r2(R.realized), open, cash: lastEq ? r2(+lastEq.cash) : null, positionsValue: pv, equity: r2(eqNow), eqDate,
      targetsKnown: !!L.targets, signals: L.extra ? L.extra.signals : null, closedBasis: L.kind === "events" ? "engine exit P&L" : "round trips, average cost, fees included" };
  }
  // Badge rule. "none": never traded (in cash, no fills, equity never moved off the start). Otherwise forward max DD vs the 10% limit.
  const flatEquity = series.every((p) => Math.abs(p.e - SIFT.capital) < 0.005);
  const neverTraded = flatEquity && (rec.ledger ? rec.ledger.fillCount === 0 && rec.ledger.open.length === 0 : true);
  rec.status = neverTraded ? "none" : -mdd * 100 > 10 ? "research" : "eligible";
  out.strategies.push(rec);
}
// One strategy per line so a changed number never hides behind the "builtAt" line in publish.sh's diff filter.
const { strategies, ...head } = out;
const body = "window.DESK_VIEW = {\n" + Object.entries(head).map(([k, v]) => JSON.stringify(k) + ": " + JSON.stringify(v)).join(",\n") +
  ',\n"strategies": [\n' + strategies.map((x) => JSON.stringify(x)).join(",\n") + "\n]\n};\n";
const text = "/* Generated by tools/build_desk_view.mjs from SIFT's real paper-test records. Do not edit by hand. Paper only. */\n" + body;
const tmp = OUT + ".tmp";
fs.writeFileSync(tmp, text); fs.renameSync(tmp, OUT);
console.log("desk_view: wrote", path.relative(SITE, OUT), (text.length / 1024).toFixed(0) + " KB,", strategies.length, "strategies,", strategies.filter((x) => x.ledger).length, "with fill ledgers");
for (const w of out.warnings) console.error("desk_view warning:", w);
if (!strategies.length) { console.error("desk_view: no strategies"); process.exit(1); }
