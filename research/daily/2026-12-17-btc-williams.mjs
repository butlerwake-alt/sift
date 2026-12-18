import {readFileSync} from 'node:fs';
import {parseSnapshot,simulate} from '../../crypto-paper.mjs';

const csv=readFileSync(new URL('../../data/crypto-paper/BTC-USD.csv',import.meta.url),'utf8');
const rows=parseSnapshot(csv);
const ranges=csv.trim().split(/\r?\n/).slice(1).map(line=>line.split(',').slice(2,4).map(Number));
if(ranges.some(([h,l],i)=>!(l>0 && h>=Math.max(rows[i].open,rows[i].close) && l<=Math.min(rows[i].open,rows[i].close)))) throw Error('Invalid candle');
const wr=rows.map((row,i)=>{
  if(i<13)return null;
  const lookback=ranges.slice(i-13,i+1);
  const high=Math.max(...lookback.map(r=>r[0]));
  const low=Math.min(...lookback.map(r=>r[1]));
  return high===low?-50:-100*(high-row.close)/(high-low);
});
function run(start,end){
  const {fills,return:totalReturn,...rest}=simulate(rows.filter(r=>r.date<=end),start,
    (_,i,holding)=>holding?wr[i]<-20:wr[i-1]<=-80&&wr[i]>-80,.10);
  return {start,...rest,totalReturn,endingUSD:Math.round(1e6*(1+totalReturn))/100,closed:fills.filter(f=>f.side==='Sell').length};
}
console.log(JSON.stringify({early:run('2021-01-01','2024-12-31'),holdout:run('2025-01-01','2026-11-27'),
  continuous:run('2021-01-01','2026-11-27')},null,2));
