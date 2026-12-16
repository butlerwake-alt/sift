import { readFileSync } from 'node:fs';
import { parseSnapshot, simulate } from '../../crypto-paper.mjs';

const rows = parseSnapshot(readFileSync(new URL('../../data/crypto-paper/BTC-USD.csv', import.meta.url), 'utf8'));
const closes = rows.map(row => row.close);
function ema(values, span) {
  const weight = 2 / (span + 1);
  let previous = values[0];
  return values.map(value => previous += weight * (value - previous));
}
const slow = ema(closes, 26);
const macd = ema(closes, 12).map((value, i) => value - slow[i]);
const signal = ema(macd, 9);
function run(start, end, filter) {
  const {fills, return: totalReturn, ...rest} = simulate(rows.filter(row => row.date <= end), start,
    (_, i, holding) => macd[i] > signal[i] && (
      !filter || holding || (i >= 199 && closes[i] > closes.slice(i - 199, i + 1).reduce((a,b) => a+b,0)/200)
    ), 0.10);
  return {start, ...rest, totalReturn, endingUSD: Math.round(1e6*(1+totalReturn))/100,
    closed: fills.filter(fill => fill.side === 'Sell').length};
}
const windows = {early: ['2021-04-11','2024-12-31'], holdout: ['2025-01-01','2026-11-27'],
  continuous: ['2021-04-11','2026-11-27']};
console.log(JSON.stringify(Object.fromEntries(Object.entries(windows).map(([key, [start,end]]) =>
  [key, {...run(start,end,true), baseline: run(start,end,false)}])), null, 2));
