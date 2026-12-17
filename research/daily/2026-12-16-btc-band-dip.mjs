import {readFileSync} from 'node:fs';
import {parseSnapshot, simulate, strategies} from '../../crypto-paper.mjs';

const rows = parseSnapshot(readFileSync(new URL('../../data/crypto-paper/BTC-USD.csv', import.meta.url), 'utf8'));
const baseline = strategies.find(strategy => strategy.name === 'Dip Guard');
function target(closes, i, holding) {
  if (holding) return baseline.target(closes, i, holding);
  const sample = closes.slice(i - 19, i + 1);
  const mean = sample.reduce((sum, price) => sum + price, 0) / 20;
  const std = Math.sqrt(sample.reduce((sum, price) => sum + (price - mean) ** 2, 0) / 20);
  const trend = closes.slice(i - 99, i + 1).reduce((sum, price) => sum + price, 0) / 100;
  return closes[i] < mean - 2 * std && closes[i] > trend;
}
function run(start, end, signal) {
  const {fills, return:totalReturn, ...rest} = simulate(rows.filter(row => row.date <= end), start, signal, baseline.allocation);
  return {start, ...rest, totalReturn, endingUSD: Math.round(1e6 * (1 + totalReturn)) / 100,
    closed: fills.filter(fill => fill.side === 'Sell').length};
}
const windows = {early:['2021-01-01','2024-12-31'], holdout:['2025-01-01','2026-11-27'], continuous:['2021-01-01','2026-11-27']};
console.log(JSON.stringify(Object.fromEntries(Object.entries(windows).map(([key,[start,end]]) =>
  [key,{...run(start,end,target), baseline:run(start,end,baseline.target)}])),null,2));
