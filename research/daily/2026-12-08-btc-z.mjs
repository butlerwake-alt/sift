import {readFileSync} from 'node:fs';
import {parseSnapshot,simulate} from '../../crypto-paper.mjs';
const rows=parseSnapshot(readFileSync(new URL('../../data/crypto-paper/BTC-USD.csv', import.meta.url),'utf8'));
const span=65;
const z=[];
let ema=rows[0].close;
for (let i=0;i<rows.length;i++){
  const close=rows[i].close;
  ema+=(close-ema)*2/(span+1);
  if(i<span-1) continue;
  const values=rows.slice(i-span+1,i+1).map(r=>r.close);
  const mean=values.reduce((a,b)=>a+b,0)/span;
  const sd=Math.sqrt(values.reduce((a,b)=>a+(b-mean)**2,0)/span);
  z[i]=sd?(close-ema)/sd:0;
}
const target=(_,i,holding)=>holding?z[i]>=-1:z[i]>1;
for(const [start,end] of [['2021-01-01','2024-12-31'],['2025-01-01','2026-11-27'],['2026-01-19','2026-11-27']]){
 const r=simulate(rows.filter(x=>x.date<=end),start,target);
 console.log(start,end,JSON.stringify({...r,closed:r.fills.filter(x=>x.side==='Sell').length,fills:r.fills.length}));
}
