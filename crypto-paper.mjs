const DAY = 86400000;
const CAPITAL = 10000;
const ALLOCATION = 0.25;
const COST = 0.00375;
const HISTORICAL_START = "2021-01-01";
const FORWARD_START = "2026-11-29";
const SNAPSHOT_END = "2026-11-27";

const average = (closes, i, length) =>
  closes.slice(i + 1 - length, i + 1).reduce((sum, close) => sum + close, 0) / length;

export const strategies = [
  {
    name: "60-day momentum",
    display_name: "Sixty-Day Coin Trend",
    family: "Bot Strategy",
    plain: "Enter when the prior close is higher than the close 60 days earlier. Exit when the 60-day return is zero or negative.",
    why: "Liu and Tsyvinski found time-series momentum in their crypto sample. This experiment tests a fixed 60-day rule on BTC and ETH.",
    why_fail: "Sideways markets can trigger repeated trades and fees.",
    rules: [
      "Spot only. Start with $10,000 simulated cash.",
      "Allocate 25% of cash per entry; model 0.375% cost per fill.",
      "Signal on the prior UTC close; fill at the next daily open; mark at the daily close.",
      "Enter when prior close > close 60 days earlier; exit when 60-day return ≤ 0.",
      "A 10% drawdown from peak daily closing equity halts the bot and schedules any exit for the next open.",
      "No leverage. Paper only.",
    ],
    source: "https://www.nber.org/papers/w24877",
    target: (closes, i) => closes[i] > closes[i - 60],
  },
  {
    name: "Trend-filtered pullback",
    display_name: "Uptrend Coin Dip",
    family: "Bot Strategy",
    plain: "Enter when the prior close is at least 5% below its 20-day average and above its 100-day average. Exit at or above the 20-day average or at or below the 100-day average.",
    why: "Tests whether a short-term dip recovers while the longer trend is still positive.",
    why_fail: "A dip can turn into a sustained decline before the bot can exit.",
    rules: [
      "Spot only. Start with $10,000 simulated cash.",
      "Allocate 25% of cash per entry; model 0.375% cost per fill.",
      "Signal on the prior UTC close; fill at the next daily open; mark at the daily close.",
      "Enter when prior close ≤ 95% of its 20-day average and above its 100-day average.",
      "Exit at or above the 20-day average, or at or below the 100-day average.",
      "A 10% drawdown from peak daily closing equity halts the bot and schedules any exit for the next open.",
      "No leverage. Paper only.",
    ],
    source: "SIFT BTC/ETH paper lab",
    target(closes, i, holding) {
      const close = closes[i];
      const short = average(closes, i, 20);
      const long = average(closes, i, 100);
      return holding ? close < short && close > long : close <= 0.95 * short && close > long;
    },
  },
];

const dip = strategies.find((strategy) => strategy.name === "Trend-filtered pullback");
strategies.push({
  ...dip,
  name: "Dip Guard",
  display_name: "Dip Guard · 10% sizing experiment",
  allocation: 0.10,
  forwardStart: "2026-12-12",
  why: "Tests whether a smaller position keeps the original Uptrend Coin Dip rules within the drawdown limit.",
  rules: dip.rules.map((rule) => rule.replace("Allocate 25%", "Allocate 10%")),
});

const displayName = (s) => s.display_name || s.name;

const isoDay = timestamp => new Date(timestamp).toISOString().slice(0, 10);

function validate(rows, first, last) {
  const expected = (Date.parse(last) - Date.parse(first)) / DAY + 1;
  if (rows.length !== expected || rows.some(({date, open, close}, i) =>
    date !== isoDay(Date.parse(first) + i * DAY) ||
    !Number.isFinite(open) || open <= 0 || !Number.isFinite(close) || close <= 0)) {
    throw new Error("Missing or invalid daily candles");
  }
  return rows;
}

export function parseSnapshot(csv) {
  const rows = csv.trim().split(/\r?\n/).slice(1).map(line => {
    const [date, open, , , close] = line.split(",");
    return {date, open: Number(open), close: Number(close)};
  });
  return validate(rows, "2020-09-23", SNAPSHOT_END);
}

async function fetchRecent(pair) {
  const first = Date.parse(SNAPSHOT_END) + DAY;
  const end = Math.floor(Date.now() / DAY) * DAY;
  const rows = [];
  for (let start = first; start < end; start += 280 * DAY) {
    const limit = Math.min(start + 280 * DAY, end);
    const params = new URLSearchParams({
      start: new Date(start).toISOString(),
      end: new Date(limit).toISOString(),
      granularity: "86400",
    });
    const response = await fetch(`https://api.exchange.coinbase.com/products/${pair}/candles?${params}`,
      {signal: AbortSignal.timeout(12000)});
    if (!response.ok) throw new Error("Coinbase candles unavailable");
    const batch = await response.json();
    for (const [seconds, , , open, close] of batch) {
      const time = seconds * 1000;
      if (time >= start && time < limit) rows.push({date: isoDay(time), open, close});
    }
  }
  rows.sort((a, b) => a.date.localeCompare(b.date));
  return validate(rows, isoDay(first), isoDay(end - DAY));
}

export function simulate(rows, start, target, allocation = ALLOCATION) {
  if (!(allocation > 0 && allocation <= 1)) throw new Error("Allocation must be above 0% and at most 100%");
  const first = rows.findIndex(row => row.date >= start);
  if (first < 0) return null;
  if (first < 100) throw new Error("Insufficient signal history");

  const closes = rows.map(row => row.close);
  const passiveBudget = CAPITAL * allocation;
  const passiveUnits = passiveBudget / (rows[first].open * (1 + COST));
  let cash = CAPITAL;
  let units = 0;
  let peak = CAPITAL;
  let equity = CAPITAL;
  let maxDrawdown = 0;
  let halted = false;
  const fills = [];

  for (let i = first; i < rows.length; i++) {
    const {date, open, close} = rows[i];
    const holding = units > 0;
    const enterOrHold = !halted && target(closes, i - 1, holding);
    if (holding && !enterOrHold) {
      const fee = units * open * COST;
      cash += units * open - fee;
      fills.push({date, side: "Sell", price: open, units, fee});
      units = 0;
    } else if (!holding && enterOrHold) {
      const budget = cash * allocation;
      units = budget / (open * (1 + COST));
      const fee = units * open * COST;
      cash -= budget;
      fills.push({date, side: "Buy", price: open, units, fee});
    }
    equity = cash + units * close;
    peak = Math.max(peak, equity);
    maxDrawdown = Math.min(maxDrawdown, equity / peak - 1);
    halted ||= maxDrawdown <= -0.10;
  }
  const last = rows.at(-1);
  return {
    end: last.date,
    allocation,
    return: equity / CAPITAL - 1,
    benchmark: (CAPITAL - passiveBudget + passiveUnits * last.close) / CAPITAL - 1,
    maxDrawdown,
    position: units > 0 ? "Long" : "Cash",
    halted,
    fills,
  };
}

export async function forwardReplay(pair, snapshot, target, { allocation, forwardStart = FORWARD_START } = {}) {
  if (isoDay(Date.now()) <= forwardStart) {
    return {status: `Waiting for the first completed candle from ${forwardStart} UTC.`};
  }
  try {
    const rows = snapshot.concat(await fetchRecent(pair));
    const result = simulate(rows, forwardStart, target, allocation);
    return {result, status: `Forward candle replay through ${result.end} UTC.`};
  } catch {
    return {status: "Forward candles are unavailable or incomplete. Reload to retry."};
  }
}

const pct = value => new Intl.NumberFormat("en-US", {style: "percent", maximumFractionDigits: 2}).format(value);

function renderResults(mount, runs, pair) {
  const table = document.createElement("table");
  table.innerHTML = "<thead><tr><th scope='col'>Strategy</th><th scope='col'>Return</th><th scope='col'>Buy &amp; hold (matched allocation)</th><th scope='col'>Max drawdown</th><th scope='col'>Fills</th><th scope='col'>Position</th></tr></thead>";
  const body = table.createTBody();
  runs.forEach(({name, display_name, result}) => {
    const row = body.insertRow();
    const label = document.createElement("th");
    label.scope = "row";
    const href = `bots.html?lab=${encodeURIComponent(name)}&pair=${encodeURIComponent(pair)}`;
    label.innerHTML = `<a href="${href}">${displayName({name, display_name})}</a><span class="strat-id">${name}</span>`;
    row.append(label);
    const position = result.halted
      ? (result.position === "Long" ? "Exit at next open" : "Halted in cash")
      : result.position;
    [pct(result.return), `${pct(result.benchmark)} (${pct(result.allocation)} invested)`, pct(result.maxDrawdown), result.fills.length, position]
      .forEach(value => { row.insertCell().textContent = value; });
  });
  const button = document.createElement("button");
  button.type = "button";
  button.className = "btn-cta btn-cta-ghost";
  button.textContent = "Download simulated fills";
  button.onclick = () => {
    const lines = ["strategy,date,side,open,units,cost_usd"];
    for (const {name, result} of runs) {
      for (const {date, side, price, units, fee} of result.fills) {
        lines.push([name, date, side, price, units, fee].join(","));
      }
    }
    const url = URL.createObjectURL(new Blob([lines.join("\n") + "\n"], {type: "text/csv"}));
    const link = document.createElement("a");
    link.href = url;
    link.download = `sift-${pair}-${mount.id}-fills.csv`;
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  };
  mount.replaceChildren(table, button);
}

function init() {
  const select = document.getElementById("crypto-pair");
  if (!select) return;
  const historical = document.getElementById("crypto-history");
  const forward = document.getElementById("crypto-forward");
  const status = document.getElementById("crypto-forward-status");
  const source = document.getElementById("crypto-candles");
  let runId = 0;

  async function refresh() {
    const id = ++runId;
    const pair = select.value;
    source.href = `data/crypto-paper/${pair}.csv`;
    historical.textContent = "Loading historical candles…";
    forward.replaceChildren();
    status.textContent = "Checking for closed daily candles…";
    let snapshot;
    try {
      const response = await fetch(source.href);
      if (!response.ok) throw new Error("Snapshot unavailable");
      snapshot = parseSnapshot(await response.text());
      if (id !== runId) return;
      renderResults(historical, strategies.map(({name, display_name, target, allocation}) =>
        ({name, display_name, result: simulate(snapshot, HISTORICAL_START, target, allocation)})), pair);
    } catch {
      if (id !== runId) return;
      historical.textContent = "Historical candles unavailable. Reload to retry.";
      status.textContent = "Forward replay requires the historical candles for signal warm-up.";
      return;
    }
    if (isoDay(Date.now()) <= FORWARD_START) {
      status.textContent = "Waiting for the first forward daily candle to close (November 30 at 00:00 UTC).";
      return;
    }
    try {
      const recent = await fetchRecent(pair);
      if (id !== runId) return;
      const rows = snapshot.concat(recent);
      const runs = strategies.map(({name, display_name, target, allocation, forwardStart = FORWARD_START}) =>
        ({name, display_name, result: simulate(rows, forwardStart, target, allocation)})).filter(({ result }) => result);
      renderResults(forward, runs, pair);
      status.textContent = `Forward paper replay through ${runs[0].result.end} UTC.`;
    } catch {
      if (id !== runId) return;
      status.textContent = "Forward candles are unavailable or incomplete. Reload to retry.";
    }
  }

  select.addEventListener("change", refresh);
  refresh();
}

if (typeof document !== "undefined") init();
