"""Run from repository root. Independent implementation, paper only."""
from pathlib import Path
import sys, json
import pandas as pd
root = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(root/'paper_tests/new_2026_12'))
from bear_lab import replay, write_json

def target(s):
    diff = s.rolling(3).mean()-s.rolling(48).mean()
    flag = pd.Series(float('nan'),index=s.index)
    flag[(diff<0)&(diff.shift()>=0)&(s<s.rolling(168).mean())] = -1
    flag[(diff>0)&(diff.shift()<=0)] = 0
    return flag.ffill().fillna(0)

src='paper_tests/new_2026_12/FED-PREREG/btc_usd_daily_coinbase.csv'
s=pd.read_csv(root/src,index_col=0,parse_dates=True)['close']
assert s.index.equals(pd.date_range('2015-07-20','2026-12-07')) and (s>0).all()
sig=target(s)
assert target(s.loc[:'2023']).equals(sig.loc[:'2023'])
windows={'early':['2017-01-01','2023-12-31'],'holdout':['2024-01-01','2026-12-07'],'continuous':['2017-01-01','2026-12-07']}
metrics={}
for key,(start,end) in windows.items():
    m=replay(s,sig,start,end,'BTC')
    m['totalReturn']=m['net']/100
    m['endingUSD']=round(10000+m['net']*100,2)
    metrics[key]=m
print(metrics)
record=json.loads((root/'docs/strategy-candidate.template.json').read_text())
record.update(candidate_id='CAND-20261213-01',status='rejected_for_forward',name='BTC triple-average decline experiment',market='BTC-USD synthetic inverse',
 hypothesis='A 168-day trend filter may reduce false bearish 3/48 crossovers.',
 sources=[dict(author='rsouzaeverton',url='https://in.tradingview.com/script/Nqu2Bqhu-BTC-Averages-Strategy-Long-Short/',published_at=None,accessed_at='2026-12-13')],
 original_idea='Trade fast/slow crossovers only on the matching side of the long average.',
 proposed_adaptation='Bearish side only. Daily bars and a fully funded inverse proxy replace directional orders.',
 duplicate_check=dict(existing_strategy_ids=['Bear Cross','Sustained decline','Chameleon'],difference='Fresh 3/48 down-cross with 168-day price filter at entry only. No 50/200 state or falling-average requirement.'))
record['rules'].update(universe=['BTC-USD'],timeframe='Daily UTC',entry=['SMA3 crosses strictly below SMA48 while close < SMA168.'],exit=['SMA3 crosses strictly above SMA48, or permanent drawdown halt.'],position_sizing='Daily 10% inverse target on $10,000. Rest cash earning zero. No leverage.',signal_time='Completed close',fill_time='Next close',fees='37.5 bp per turnover including slippage and 8% annual inverse carry prorated daily',slippage='Included',risk_and_failure_conditions=['10% peak closing drawdown triggers permanent halt and next-close exit. Overshoot possible.'])
record['backtest'].update(status='completed',data_sources=[src],training_window=windows['early'],chronological_holdout=windows['holdout'],benchmark='10% BTC buy and hold after entry cost (hold, percent) and cash at zero',metrics=metrics,evidence_paths=[str(Path(__file__).resolve().relative_to(root))],bias_and_limitations=['Retrospective reset windows inherit prior signals. Net, hold and dd in percent. Synthetic daily inverse exposure may differ from actual products.'])
write_json(Path(__file__).with_suffix('.json'),record)
