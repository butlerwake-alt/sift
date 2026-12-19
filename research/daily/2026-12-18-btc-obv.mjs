import {readFileSync} from 'node:fs';
import {parseSnapshot, simulate, strategies} from '../../crypto-paper.mjs';

const csv=readFileSync(new URL('../../data/crypto-paper/BTC-USD.csv',import.meta.url),'utf8');
const rows=parseSnapshot(csv);
const volume=csv.trim().split(/\r?\n/).slice(1).map(line=>Number(line.split(',')[5]));
if(volume.length!==rows.length || volume.some(v=>!Number.isFinite(v)||v<=0)) throw Error('Missing volume');
const obv=[0];
for(let i=1;i<rows.length;i++) obv[i]=obv[i-1]+Math.sign(rows[i].close-rows[i-1].close)*volume[i];
const baseline=strategies.find(s=>s.name==='60-day momentum').target;
function target(closes,i,holding) {
  const average=obv.slice(i-8,i+1).reduce((sum,v)=>sum+v,0)/9;
  return baseline(closes,i) && (holding || obv[i]>average);
}
function run(start,end,signal) {
  const {fills,return:totalReturn,...rest}=simulate(rows.filter(r=>r.date<=end),start,signal,.25);
  return {start,...rest,totalReturn,endingUSD:Math.round(1e6*(1+totalReturn))/100,closed:fills.filter(f=>f.side==='Sell').length};
}
const windows={early:['2021-01-01','2024-12-31'],holdout:['2025-01-01','2026-11-27'],continuous:['2021-01-01','2026-11-27']};
console.log(JSON.stringify(Object.fromEntries(Object.entries(windows).map(([key,[start,end]])=>
  [key,{...run(start,end,target),baseline:run(start,end,baseline)}])),null,2));
