/* Writes the homepage category tiles (index.html, between <!-- home-tiles --> markers).
   One tile per site section. A sparkline is drawn only where the site already has a real
   time series; otherwise the tile shows a key stat and no chart. Reads data files only and
   writes nothing but index.html. Paper only. Run after build_home_desk.js and build_desk_view.mjs. */
import fs from "node:fs";
import path from "node:path";
import vm from "node:vm";
import { fileURLToPath } from "node:url";

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const read = (n) => fs.readFileSync(path.join(root, n), "utf8");
const json = (n) => { try { return JSON.parse(read(n)); } catch { return null; } };
const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
const pct = (v, d = 2) => (v > 0.00005 ? "+" : v < -0.00005 ? "−" : "") + Math.abs(v * 100).toFixed(d) + "%";
const fmtDay = (d) => { try { return new Intl.DateTimeFormat("en-US", { month: "short", day: "numeric", timeZone: "UTC" }).format(new Date(String(d).slice(0, 10) + "T00:00:00Z")); } catch { return String(d); } };
function thin(vals, n = 40) { vals = vals.filter((v) => typeof v === "number" && Number.isFinite(v)); if (vals.length <= n) return vals; const out = []; for (let i = 0; i < n; i++) out.push(vals[Math.round(i * (vals.length - 1) / (n - 1))]); return out; }
function spark(vals, color) {
  vals = thin(vals); if (vals.length < 2) return "";
  const w = 64, h = 26, mn = Math.min(...vals), mx = Math.max(...vals), r = mx - mn || 1;
  const pts = vals.map((v, i) => (i / (vals.length - 1) * (w - 2) + 1).toFixed(1) + "," + (h - 2 - (v - mn) / r * (h - 4) + 1).toFixed(1)).join(" ");
  const c = color || (vals.at(-1) >= vals[0] ? "#067647" : "#c0162c");
  return '<svg width="' + w + '" height="' + h + '" viewBox="0 0 ' + w + " " + h + '" aria-hidden="true"><polyline fill="none" stroke="' + c + '" stroke-width="1.5" stroke-linejoin="round" points="' + pts + '"/></svg>';
}

// Load the same browser scripts the site uses, in a sandbox.
const ctx = vm.createContext({ console, Date, Math, Intl, JSON, Number, String, Array, Object, isFinite, encodeURIComponent, URLSearchParams,
  document: { readyState: "complete", getElementById: () => null, querySelector: () => null, querySelectorAll: () => [], addEventListener() {} },
  location: { pathname: "/index.html", hash: "", search: "" }, setTimeout() {}, fetch: () => Promise.reject(new Error("offline")) });
ctx.window = ctx;
function load(n) { try { vm.runInContext(read(n), ctx, { filename: n }); return true; } catch (e) { console.error("tiles: could not load " + n + ": " + e.message); return false; } }
for (const n of ["data.js", "factsheet.js", "scoreboard.js", "data/desk_view.js", "research_data.js", "prompt_library.js", "data/leverage_lab.js"]) load(n);
const SIFT = vm.runInContext("typeof SIFT !== 'undefined' ? SIFT : null", ctx);
const RESEARCH = vm.runInContext("typeof RESEARCH !== 'undefined' ? RESEARCH : null", ctx);
const home = json("data/home_experiments.json");
const neo = (home && home.strategies) || [];
const dv = ctx.DESK_VIEW || {};
const tick = (sym) => (dv.ticker || []).find((t) => t.sym === sym);

const tiles = [];
function tile(href, label, fn, cls = "") {
  let t = {};
  try { t = fn() || {}; } catch (e) { console.error("tiles: " + label + ": " + e.message); }
  tiles.push('<a class="tv-cat' + (cls ? " " + cls : "") + '" href="' + href + '"><span class="k">' + esc(label) + '</span><span class="v">' + esc(t.v ?? "Open") +
    '</span><span class="s">' + esc(t.s ?? "") + "</span>" + (t.sp ? '<span class="sp">' + t.sp + "</span>" : "") + "</a>");
}

// Rows exactly as the scoreboard computes them (b1/b2 and excluded rows already removed).
let rows = [];
try { rows = ctx.SiftScore.collect(SIFT, home, { noMeme: true }).filter((r) => r.ret != null); } catch (e) { console.error("tiles: scoreboard rows: " + e.message); }

tile("bots.html", "Paper Bots", () => {
  const inv = neo.filter((s) => /invested/i.test(s.status || "")).length;
  const cash = neo.filter((s) => /cash/i.test(s.status || "")).length;
  return { v: inv + " invested", s: cash + " in cash · " + neo.length + " experiments" };
});
tile("scoreboard.html", "Scoreboard", () => {
  const elig = rows.filter((r) => !r.overDd).length;
  // Strategies tracked over time: count of ranked tests whose forward start is on or before each day.
  const starts = rows.map((r) => r.start).filter(Boolean).sort();
  const days = [...new Set(starts)];
  const series = days.map((d) => starts.filter((s) => s <= d).length);
  return { v: rows.length + " ranked", s: elig + " Eligible · " + (rows.length - elig) + " Research-only · count over time", sp: spark(series, "#3a4a5c") };
});
tile("desk.html", "Live View", () => ({ v: (dv.strategies || []).length + " live", s: "Equity, positions and fills · " + (dv.asOf || "") }));
tile("rejected.html", "Rejected", () => { const r = json("data/rejected.json"); return { v: ((r && r.ideas) || []).length + " ideas", s: "Failed ideas stay public" }; });
tile("qqqi.html", "QQQ vs QQQI", () => { const m = read("qqqi.html").match(/averaging \$([0-9.]+)/); return m ? { v: "$" + m[1], s: "QQQI average monthly payout per share" } : { v: "Study", s: "Income ETF comparison" }; });
tile("research.html", "Backtests", () => ({ v: ((RESEARCH && RESEARCH.strategies) || []).length + " ideas", s: "Rules, sources and verdicts" }));
tile("desk/", "Research Desk", () => {
  const files = fs.readdirSync(path.join(root, "research/daily")).filter((n) => /^\d{4}-\d{2}-\d{2}-.*\.json$/.test(n)).sort();
  return { v: files.length + " records", s: files.length ? "Latest research decision " + fmtDay(files.at(-1).slice(0, 10)) : "Daily research log" };
});
tile("prompts.html", "Prompt Library", () => ({ v: ((ctx.SIFT_PROMPTS && ctx.SIFT_PROMPTS.cards) || []).length + " prompts", s: "Ready-to-paste research prompts" }));
tile("methodology.html", "Methodology", () => ({ v: "10% DD", s: "Drawdown limit · $10,000 per paper account" }));
tile("conditions.html", "Bitcoin conditions", () => {
  const c = json("data/btc_conditions.json"); if (!c) return {};
  const sc = ((c.chart && c.chart.score) || []).slice(-90);
  return { v: Number(c.composite).toFixed(1), s: (c.band || "") + " · score, last 90 days", sp: spark(sc, "#3a4a5c") };
});
tile("index.html#markets", "Markets", () => { const t = tick("SPY"); return t ? { v: "SPY " + Number(t.px).toFixed(2), s: (t.chg >= 0 ? "+" : "−") + Math.abs(t.chg).toFixed(2) + "% · daily closes", sp: spark(t.spark) } : {}; });
tile("memescan.html", "Meme Coins", () => {
  const b = json("memescan/data/board.json"); if (!b) return {};
  const g = (b.graded || []).filter((x) => (x.rule_version || "v2") === "v2" && x.verdict !== "TRAP" && typeof x.net_return === "number")
    .sort((x, y) => String(x.graded_at).localeCompare(String(y.graded_at)));
  if (!g.length) return { v: "0 graded", s: "Paper audit book" };
  let cum = 0; const series = g.map((x, i) => (cum += 100 * x.net_return) / (i + 1));
  const ret = cum / (100 * g.length);
  return { v: pct(ret), s: g.length + " graded paper picks · avg. net return", sp: spark(series) };
});
tile("news.html", "XRP News", () => { const n = json("data/xrp_news.json"); const t = tick("XRP"); const items = ((n && n.items) || []).length;
  return t ? { v: "XRP " + Number(t.px).toFixed(2), s: items + " recent stories · price", sp: spark(t.spark) } : { v: items + " stories", s: "XRP research news" }; });
tile("small-cap-alerts.html", "Small-Cap Alerts", () => { const f = json("data/small_cap_alerts/feed.json") || {};
  return { v: (f.alert_count ?? ((f.alerts || []).length)) + " alerts", s: f.last_alert_published_at ? "Last alert " + fmtDay(f.last_alert_published_at) : "No alerts published yet" }; });
tile("buy-signals.html", "Buy Signals", () => { const s = json("data/buy_signals/summary.json") || {};
  return { v: (s.signal_count ?? 0) + " signals", s: s.latest_signal ? "Latest " + s.latest_signal.ticker : "No qualifying signals yet" }; });
tile("follow_money.html", "Follow the Money", () => { const st = (json("data/trade_stories.json") || {}).stories || [];
  const latest = [...st].sort((a, b) => String(b.public_date).localeCompare(String(a.public_date)))[0];
  return { v: st.length + " stories", s: latest ? "Latest: " + latest.ticker + " · " + fmtDay(latest.public_date) : "Public filings" }; });
tile("updates.html", "Updates", () => { const u = json("updates.json"); const e = (u && u.entries) || [];
  const series = [...e].reverse().map((x) => (x.items || []).length);
  return { v: e.length + " days", s: e.length ? "Latest " + fmtDay(e[0].date) + " · entries per day" : "Daily log", sp: spark(series, "#3a4a5c") }; });
tile("leverage.html", "Leverage Lab", () => { const L = ctx.LEVERAGE_LAB || {}; const n = (L.variants || []).length;
  return { v: n ? n + " variants" : "Lab", s: "Paper only · Research-only" }; }, "is-lab");
tile("disclaimer.html", "Disclaimer", () => ({ v: "Paper only", s: "No real orders · not financial advice" }));

const html0 = read("index.html");
const marker = /(<!-- home-tiles:start -->)[\s\S]*?(<!-- home-tiles:end -->)/;
if ((html0.match(new RegExp(marker.source, "g")) || []).length !== 1) throw new Error("Expected exactly one home-tiles marker pair");
const html = html0.replace(marker, (_, a, b) => a + "\n      " + tiles.join("\n      ") + "\n      " + b);
if (html !== html0) { fs.writeFileSync(path.join(root, "index.html.tmp"), html); fs.renameSync(path.join(root, "index.html.tmp"), path.join(root, "index.html")); }
console.log("home tiles: " + tiles.length);
