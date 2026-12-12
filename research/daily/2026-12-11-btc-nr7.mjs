import { readFileSync } from "node:fs";
import { parseSnapshot, simulate } from "../../crypto-paper.mjs";

const csv = readFileSync(new URL("../../data/crypto-paper/BTC-USD.csv", import.meta.url), "utf8");
const candles = parseSnapshot(csv);
const ranges = csv.trim().split(/\r?\n/).slice(1).map((line) => {
  const [, , high, low] = line.split(",").map(Number);
  if (!(low > 0 && high >= low)) throw new Error("Invalid candle range");
  return { high, width: high - low };
});
const compressed = ranges.map(({ width }, index) =>
  index >= 6 && ranges.slice(index - 6, index).every((bar) => width < bar.width));
const target = (closes, index, holding) =>
  !holding && index > 0 && compressed[index - 1] && closes[index] > ranges[index - 1].high;
const windows = [
  ["early", "2021-01-01", "2024-12-31"],
  ["holdout", "2025-01-01", "2026-11-27"],
];
const results = Object.fromEntries(windows.map(([name, start, end]) => {
  const rows = candles.filter((bar) => bar.date <= end);
  const { return: totalReturn, benchmark, maxDrawdown, halted, fills } = simulate(rows, start, target);
  return [name, { start, end, totalReturn, benchmark, maxDrawdown, halted,
    closedTrades: fills.filter(({ side }) => side === "Sell").length }];
}));
console.log(JSON.stringify(results, null, 2));
