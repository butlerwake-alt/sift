import { readFileSync } from "node:fs";
import { parseSnapshot, simulate } from "../../crypto-paper.mjs";

const data = new URL("../../data/crypto-paper/BTC-USD.csv", import.meta.url);
const candles = parseSnapshot(readFileSync(data, "utf8"));
const weeklyCloses = [];
let ema;
let signal = { sma: false, above: false, below: false };
const signals = candles.map(({ date, close }) => {
  // Skip the partial week at the start of the snapshot.
  if (new Date(date + "T00:00:00Z").getUTCDay() !== 0 || date < "2020-10-04") return signal;
  weeklyCloses.push(close);
  ema = ema === undefined ? close : ema + (close - ema) * 2 / 22;
  if (weeklyCloses.length < 21) return signal;
  const sma = weeklyCloses.slice(-20).reduce((sum, price) => sum + price, 0) / 20;
  signal = { sma: close > sma, above: close > Math.max(sma, ema), below: close < Math.min(sma, ema) };
  return signal;
});

const periods = [
  ["early", "2021-07-01", "2024-12-31"],
  ["holdout", "2025-01-01", "2026-11-27"],
];
const targets = {
  sma_control: (_closes, index) => signals[index].sma,
  support_band: (_closes, index, holding) => holding ? !signals[index].below : signals[index].above,
};

const results = Object.fromEntries(periods.map(([name, start, end]) => {
  const rows = candles.filter((bar) => bar.date <= end);
  const variants = Object.fromEntries(Object.entries(targets).map(([key, target]) => {
    const { return: totalReturn, benchmark, maxDrawdown, halted, fills } = simulate(rows, start, target);
    return [key, { totalReturn, benchmark, maxDrawdown, halted,
      closedTrades: fills.filter(({ side }) => side === "Sell").length }];
  }));
  return [name, { start, end, ...variants }];
}));
console.log(JSON.stringify(results, null, 2));
