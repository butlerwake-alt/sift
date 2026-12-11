import { readFileSync } from "node:fs";
import { parseSnapshot, simulate, strategies } from "../../crypto-paper.mjs";

const configs = {
  baseline: strategies.find(({ name }) => name === "Trend-filtered pullback"),
  dip_guard: strategies.find(({ name }) => name === "Dip Guard"),
};

const windows = [
  ["early", "2021-01-01", "2024-12-31"],
  ["holdout", "2025-01-01", "2026-11-27"],
  ["continuous", "2021-01-01", "2026-11-27"],
];
const results = Object.fromEntries(["BTC-USD", "ETH-USD"].map((pair) => {
  const candles = parseSnapshot(readFileSync(new URL("../../data/crypto-paper/" + pair + ".csv", import.meta.url), "utf8"));
  return [pair, Object.fromEntries(windows.map(([period, start, end]) => {
    const rows = candles.filter((bar) => bar.date <= end);
    const outcomes = Object.fromEntries(Object.entries(configs).map(([key, { target, allocation }]) => {
      const { return: totalReturn, benchmark, maxDrawdown, halted, fills } = simulate(rows, start, target, allocation);
      return [key, { totalReturn, benchmark, maxDrawdown, halted,
        closedTrades: fills.filter(({ side }) => side === "Sell").length }];
    }));
    return [period, { start, end, ...outcomes }];
  }))];
}));
console.log(JSON.stringify(results, null, 2));
