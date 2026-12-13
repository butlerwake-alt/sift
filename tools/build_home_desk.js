/* Write dated, crawlable homepage snapshots from the same data used by the lab. */
"use strict";

const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const root = path.resolve(__dirname, "..");
const read = (name) => fs.readFileSync(path.join(root, name), "utf8");
const ctx = vm.createContext({});
ctx.window = ctx;
for (const name of ["data.js", "factsheet.js", "new_experiments_data.js", "lab.js"]) {
  vm.runInContext(read(name), ctx, { filename: name });
}
const lab = ctx.SiftLab;
const strategies = lab.build({ sift: vm.runInContext("SIFT", ctx), neo: ctx.NEW_EXPERIMENTS });
const dates = new Intl.DateTimeFormat("en-US", { month: "short", day: "numeric", year: "numeric", timeZone: "UTC" });

function escape(value) {
  return String(value ?? "").replace(/[&<>"']/g, (ch) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[ch]);
}

function dateLabel(day) {
  return dates.format(new Date(day + "T00:00:00Z"));
}

function time(day) {
  return '<time datetime="' + escape(day) + '">' + dateLabel(day) + "</time>";
}

function percent(value) {
  return (value > 0 ? "+" : value < 0 ? "−" : "") + (100 * Math.abs(value)).toFixed(2) + "%";
}

function signed(value) {
  const cls = value > 0 ? "gain" : value < 0 ? "loss" : "flat";
  return '<strong class="' + cls + '">' + percent(value) + "</strong>";
}

function row(href, name, details, result = "") {
  return '<li><a href="' + escape(href) + '"><span><strong>' + escape(name) + "</strong><small>" +
    details + "</small></span>" + result + "</a></li>";
}

function list(rows, extraClass = "") {
  return '<ul class="home-desk-list' + extraClass + '">\n        ' + rows.join("\n        ") + "\n      </ul>";
}

function status(strategy) {
  if (strategy.breach.halted) return "Halted · in cash";
  if (strategy.breach.forward) return "Forward limit breached · still tracking";
  if (strategy.position.kind === "holding") return "Position open";
  return strategy.position.text;
}

const eligible = strategies.filter((st) => Number.isFinite(st.ret) && st.lastMarkDay && !st.stale);
// Give established stock and crypto tests equal space, independent of their return.
const featured = ["stocks", "crypto"].flatMap((family) =>
  eligible.filter((st) => st.family === family && !st.planned && !st.notStarted && !st.viral)
    .sort((a, b) => (b.days ?? -1) - (a.days ?? -1) || lab.activityOrder(a, b)).slice(0, 2));
if (!featured.length) throw new Error("No dated forward results. Keeping the previous homepage snapshot.");

const latest = featured.map((st) => st.lastMarkDay).sort().at(-1);
const desk = '<p class="home-desk-meta">Forward return since each test began · latest mark ' + time(latest) + "</p>\n      " +
  list(featured.map((st) => {
    const mark = st.lastMarkDay === latest ? "" : " · " + time(st.lastMarkDay);
    const benchmark = st.benchMatches && Number.isFinite(st.benchRet)
      ? escape(st.benchName || "Benchmark") + " " + percent(st.benchRet) : "No matched benchmark";
    const duration = Number.isInteger(st.days) ? st.days + " days tracked · " : "";
    const details = duration + escape(status(st)) + mark;
    return row(lab.withParams(st.href, {view: "forward"}), st.name, details,
      '<span class="home-desk-number">' + signed(st.ret) + '<small>' + benchmark + '</small></span>');
  }), " home-forward-results") +
  (featured.some((st) => st.breach.forward)
    ? '\n      <p class="home-desk-meta">A breach means the recorded peak-to-trough loss exceeded 10%. Tracking continues unless a halt is separately recorded; this is not a guaranteed stop-loss.</p>'
    : "");

const tradeKinds = new Set(["bought", "sold", "closed", "fill"]);
const latestMark = latest;
const tradeEvents = strategies.filter((st) => !st.stale).flatMap((st) => st.events).filter((event) => event.day === latestMark && tradeKinds.has(event.kind));
tradeEvents.sort((a, b) => (b.ms || 0) - (a.ms || 0));
const researchDecisions = {
  rejected_for_forward: "Did not advance to forward testing",
  pending: "Pending valid results",
};
const dailyPath = path.join(root, "research/daily");
const dailyFiles = fs.readdirSync(dailyPath).filter((name) => /^\d{4}-\d{2}-\d{2}-[\w-]+\.json$/.test(name)).sort().reverse();
const latestDecision = dailyFiles.map((name) => ({
  name,
  record: JSON.parse(read("research/daily/" + name)),
})).find(({ record }) => record.name && researchDecisions[record.status]);

const holdoutReturn = latestDecision?.record.backtest?.metrics?.holdout?.totalReturn;
const holdoutNote = Number.isFinite(holdoutReturn) ? " · Holdout return " + percent(holdoutReturn) : "";

const changes = '<p class="home-desk-meta">Recorded paper activity for ' + time(latestMark) + "</p>\n      " +
  (tradeEvents.length ? list(tradeEvents.slice(0, 3).map((event) =>
    row(event.href, event.stratName, escape([event.label, event.symbols.join(", ")].filter(Boolean).join(" · ")))))
    : "<p>No paper trades recorded for this date.</p>") +
  (latestDecision ? '<p class="home-desk-meta">Research decision · ' + time(latestDecision.name.slice(0, 10)) +
    ' · <a href="research/daily/' + encodeURIComponent(latestDecision.name) + '">' +
    escape(latestDecision.record.name) + '</a> · ' + escape(researchDecisions[latestDecision.record.status]) + holdoutNote + '</p>' : "");


const stories = JSON.parse(read("data/trade_stories.json")).stories;
const seen = new Set();
const disclosureRows = [];
for (const story of [...stories].sort((a, b) => String(b.public_date).localeCompare(String(a.public_date)))) {
  if (!story.source_url || !story.public_date || !Number.isFinite(story.return_from_disclosure) || seen.has(story.ticker)) continue;
  seen.add(story.ticker);
  disclosureRows.push(row("follow_money.html#" + encodeURIComponent(story.id), story.ticker + " · " + (story.who_short || story.who),
    escape(({buy: "Buy disclosed ", sell: "Sale disclosed "})[story.action_kind] || "Filed ") + time(story.public_date),
    '<span class="home-desk-number">' + signed(story.return_from_disclosure) + "<small>Share-price change since disclosure</small></span>"));
  if (disclosureRows.length === 3) break;
}

const xrp = JSON.parse(read("data/xrp_news.json")).items
  .filter((item) => item.headline && item.date && item.sources?.length)
  .sort((a, b) => b.date.localeCompare(a.date))[0];
const research = xrp
  ? list([row("news.html", xrp.headline, "XRP · " + time(xrp.date) + " · " + escape(xrp.status))])
  : "";

let html = read("index.html");
for (const [section, fragment] of Object.entries({
  desk, changes, research, disclosures: disclosureRows.length ? list(disclosureRows) : "<p>No priced disclosures available.</p>"
})) {
  const marker = new RegExp("(<!-- home-" + section + ":start -->)[\\s\\S]*?(<!-- home-" + section + ":end -->)");
  if ([...html.matchAll(new RegExp(marker.source, "g"))].length !== 1) {
    throw new Error("Expected exactly one homepage marker pair for " + section);
  }
  html = html.replace(marker, (_, start, end) => start + "\n      " + fragment + "\n      " + end);
}
const output = path.join(root, "index.html");
// Retain every forward field. Detailed historical paths/fills belong on the
// requested strategy's backtest page, which still loads the original bundle.
const summary = {...ctx.NEW_EXPERIMENTS, schema: 1, strategies: ctx.NEW_EXPERIMENTS.strategies.map((st) => {
  if (!st.backtest) return st;
  const backtest = {...st.backtest};
  for (const key of ["equity_curve", "benchmark_curve", "fills"]) delete backtest[key];
  return {...st, backtest};
})};
if (JSON.stringify(lab.build({sift: vm.runInContext("SIFT", ctx), neo: summary})) !== JSON.stringify(strategies)) {
  throw new Error("Homepage summary changed forward results; refusing to write.");
}
const summaryPath = path.join(root, "data/home_experiments.json");
fs.writeFileSync(summaryPath + ".tmp", JSON.stringify(summary) + "\n");
fs.renameSync(summaryPath + ".tmp", summaryPath);
fs.writeFileSync(output + ".tmp", html);
fs.renameSync(output + ".tmp", output);
