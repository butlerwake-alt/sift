import {readFileSync} from 'node:fs';
import {parseSnapshot,simulate} from '../../crypto-paper.mjs';
const csv=readFileSync(new URL('../../data/crypto-paper/BTC-USD.csv',import.meta.url),'utf8');
const rows=parseSnapshot(csv);
const tr=csv.trim().split(/\r?\n/).slice(1).map((line,i)=>{
  const [,o,h,l,c]=line.split(',').map(Number);
  if(!(h>=Math.max(o,c)&&l<=Math.min(o,c)&&l>0))throw Error('Invalid range');
  const prev=i?rows[i-1].close:o;
  return Math.max(h-l,Math.abs(h-prev),Math.abs(l-prev));
});
const mean=a=>a.reduce((s,x)=>s+x,0)/a.length;
const atr=[];
for(let i=11;i<tr.length;i++)atr[i]=i===11?mean(tr.slice(0,12)):(11*atr[i-1]+tr[i])/12;
function run(start,end){
  let entry;
  const result=simulate(rows.filter(r=>r.date<=end),start,(_,i,holding)=>{
    const last=rows.slice(i-2,i+1);
    if(holding)return i-entry+1<22&&!last.every(r=>r.close>r.open);
    if(last.every(r=>r.close<r.open)&&atr[i]>mean(atr.slice(i-29,i+1))){
      entry=i+1;
      return true;
    }
    return false;
  },.10);
  const {fills,return:totalReturn,...rest}=result;
  return {start,...rest,totalReturn,endingUSD:Math.round(1e6*(1+totalReturn))/100,closed:fills.filter(f=>f.side==='Sell').length};
}
const metrics={early:run('2021-01-01','2024-12-31'),holdout:run('2025-01-01','2026-11-27'),continuous:run('2021-01-01','2026-11-27')};
console.log(JSON.stringify(metrics,null,2));
