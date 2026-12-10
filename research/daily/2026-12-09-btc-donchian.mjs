import { readFileSync } from "node:fs";
import { parseSnapshot, simulate } from "../../crypto-paper.mjs";

const snapshot = new URL("../../data/crypto-paper/BTC-USD.csv", import.meta.url);
const csv = readFileSync(snapshot, "utf8");
const candles = parseSnapshot(csv);
const channels = csv.trim().split(/\r?\n/).slice(1).map((line) => {
  const [, , high, low] = line.split(",");
  return { high: Number(high), low: Number(low) };
});
if (channels.some(({ high, low }, i) => !Number.isFinite(high) || !Number.isFinite(low) ||
  low <= 0 || high < candles[i].close || low > candles[i].close)) {
  throw new Error("Invalid BTC candle bounds");
}

const alpha = 2 / 201;
let ema = candles[0].close;
const signals = candles.map(({ close }, i) => {
  ema += alpha * (close - ema);
  return {
    breakout: i >= 199 && close > Math.max(...channels.slice(i - 20, i).map((bar) => bar.high)),
    aboveTrend: close > ema,
    exit: i >= 10 && close < Math.min(...channels.slice(i - 10, i).map((bar) => bar.low)),
  };
});

const periods = [
  ["early", "2021-07-01", "2024-12-31"],
  ["holdout", "2025-01-01", "2026-11-27"],
  ["after_source_cutoff", "2026-06-16", "2026-11-27"],
];

const results = Object.fromEntries(periods.map(([window, start, end]) => {
  const rows = candles.filter((bar) => bar.date <= end);
  const variants = Object.fromEntries([["baseline", false], ["ema_filter", true]].map(([name, filtered]) => {
    const target = (_closes, i, holding) => {
      const { breakout, aboveTrend, exit } = signals[i];
      return holding ? !exit : breakout && (!filtered || aboveTrend);
    };
    const { return: totalReturn, benchmark, maxDrawdown, halted, fills } = simulate(rows, start, target);
    return [name, { totalReturn, benchmark, maxDrawdown, halted,
      closedTrades: fills.filter(({ side }) => side === "Sell").length }];
  }));
  return [window, { start, end, ...variants }];
}));
console.log(JSON.stringify(results, null, 2));
