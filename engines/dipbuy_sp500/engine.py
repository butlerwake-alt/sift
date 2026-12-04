#!/workspace/venv_dip/bin/python
"""S&P500 dip-buy paper test. Rules fixed. Run after close each weekday."""
import pandas as pd, numpy as np, yfinance as yf, os, json, sys, datetime as dt, io, urllib.request
from zoneinfo import ZoneInfo
B='/workspace/dipbuy_sp500'; os.chdir(B)
CAP=10000.0; POS=1000.0; MAXPOS=10; FEE=0.0005; MAXHOLD=20; STOP=-0.15; DIP=0.20; SMA=25
START='2026-11-03'; END='2027-02-01'
def rd(f,cols):
    return pd.read_csv(f) if os.path.exists(f) else pd.DataFrame(columns=cols)
PC=['ticker','signal_date','entry_date','entry_price','shares','entry_fee','sma_at_signal','signal_close','news']
TC=['date','ticker','event','price','shares','pnl','reason']
EC=['date','cash','positions_value','equity','spy_value','open_positions']
pos=rd('positions.csv',PC); tr=rd('trades.csv',TC); eq=rd('equity.csv',EC)
st=json.load(open('state.json')) if os.path.exists('state.json') else {'cash':CAP,'pending_entries':[],'pending_exits':[],'spy_shares':None,'last_run':None,'held_days':{}}
if not os.path.exists('sp500.csv') or (dt.date.today().weekday()==0):
    pass
req=urllib.request.Request('https://en.wikipedia.org/wiki/List_of_S%26P_500_companies',headers={'User-Agent':'Mozilla/5.0'})
try:
    t=pd.read_html(io.StringIO(urllib.request.urlopen(req,timeout=30).read().decode()))[0]; t.to_csv('sp500.csv',index=False)
except Exception as e:
    print('wiki fail',e); t=pd.read_csv('sp500.csv')
syms=[s.replace('.','-') for s in t['Symbol']]
names=dict(zip(syms,t['Security']))
allt=sorted(set(syms+['SPY']+list(pos['ticker'])))
d=yf.download(allt,period='8mo',progress=False,auto_adjust=False,group_by='column',threads=True)
C=d['Close']; O=d['Open']
# Data note (Dec 3, 2026): after the close Yahoo often shows today's row with the Open but a null Close
# for hours, so this engine fell one day behind every night (and, when an earlier run had already done
# today, re-processed an OLDER day). Fill today's missing closes with Yahoo's official session close
# (tools/yahoo_close.py: only values stamped at/after the regular-session end), never an intraday price.
# Data handling only; the trading rules below are unchanged.
_now=dt.datetime.now(ZoneInfo('America/New_York'))
_last=C.index[-1]
if _last.date()==_now.date():
    if _now.weekday()<5 and (_now.hour,_now.minute)>=(16,15):
        miss=[t for t in C.columns if pd.isna(C.at[_last,t]) and not pd.isna(O.at[_last,t])]
        if miss:
            try:
                sys.path.insert(0,'/workspace/sift_site/tools'); import yahoo_close
                oc=yahoo_close.official_closes(miss,_now.date(),log=print)
                for t,v in oc.items():
                    if t in C.columns: C.at[_last,t]=v['close']
                print(f'filled {len(oc)}/{len(miss)} missing {_now.date()} closes from Yahoo official session close')
            except Exception as e: print('official close fill failed:',e)
    else:
        C=C.iloc[:-1]; O=O.iloc[:-1]   # session not final yet: never treat an intraday price as the close
D=C['SPY'].dropna().index[-1]; Ds=D.strftime('%Y-%m-%d')
today=dt.date.today().strftime('%Y-%m-%d')
if Ds!=today: print(f'WARNING: latest data {Ds} != today {today}')
if st['last_run']==Ds: print('already ran',Ds); sys.exit(0)
if st['last_run'] and Ds<st['last_run']: print(f'latest complete data {Ds} is older than last run {st["last_run"]}; nothing to do'); sys.exit(0)
if Ds<START: sys.exit('before start')
log=[]; events=[]  # events -> messages
def addtr(*a): tr.loc[len(tr)]=list(a)
cash=st['cash']
def px(df,t,day):
    try:
        v=df.at[day,t]; return None if pd.isna(v) else float(v)
    except KeyError: return None
# 1. fill pending exits at today's open
for pe in list(st['pending_exits']):
    t=pe['ticker']; o=px(O,t,D)
    if o is None: log.append(f'DATA MISSING open for exit {t}; retry next run'); continue
    r=pos[pos.ticker==t].iloc[0]; sh=r.shares; proceeds=sh*o*(1-FEE)
    pnl=proceeds-(sh*r.entry_price+r.entry_fee); cash+=proceeds
    addtr(Ds,t,'EXIT',round(o,4),sh,round(pnl,2),pe['reason']); pos=pos[pos.ticker!=t]; st['held_days'].pop(t,None)
    st['pending_exits'].remove(pe); events.append(('exit',t,o,pnl,pe['reason'],r.news))
# 2. fill pending entries at today's open
for pn in list(st['pending_entries']):
    t=pn['ticker']; o=px(O,t,D)
    if o is None: addtr(Ds,t,'SKIPPED','',0,0,'no open price data for entry fill'); st['pending_entries'].remove(pn); log.append(f'entry {t} skipped: no open'); continue
    fee=POS*FEE; sh=POS/o
    if cash<POS+fee: addtr(Ds,t,'SKIPPED','',0,0,'insufficient cash'); st['pending_entries'].remove(pn); continue
    cash-=POS+fee
    pos.loc[len(pos)]=[t,pn['signal_date'],Ds,o,sh,fee,pn['sma'],pn['close'],pn['news']]
    st['held_days'][t]=0
    addtr(Ds,t,'ENTRY',round(o,4),sh,0,f"filled at open; signal {pn['signal_date']} close {pn['close']:.2f} was {pn['disc']*100:.1f}% below SMA25 {pn['sma']:.2f}. {pn['news']}")
    st['pending_entries'].remove(pn); events.append(('entry',t,o,0,f"{pn['disc']*100:.1f}% below 25-day avg",pn['news']))
# benchmark
so=px(O,'SPY',D)
if st['spy_shares'] is None and Ds>='2026-11-04' and so: st['spy_shares']=CAP/so; log.append(f'SPY benchmark bought at open {so:.2f}')
# 3. exits check at today's close (positions held before today's fills count a day)
newly=set(x[1] for x in events if x[0]=='entry')
for _,r in pos.iterrows():
    t=r.ticker
    if t in newly: pass
    else: st['held_days'][t]=st['held_days'].get(t,0)+1
    c=px(C,t,D)
    if c is None: log.append(f'DATA MISSING close for {t}'); continue
    if any(p['ticker']==t for p in st['pending_exits']): continue
    ret=c/r.entry_price-1
    s=C[t].dropna().rolling(SMA).mean().loc[D]
    if ret<=STOP:
        # stop evaluated on close: fill at that close
        proceeds=r.shares*c*(1-FEE); pnl=proceeds-(r.shares*r.entry_price+r.entry_fee); cash+=proceeds
        addtr(Ds,t,'EXIT',round(c,4),r.shares,round(pnl,2),f'STOP -15% (close {ret*100:.1f}% vs entry), filled at close')
        pos=pos[pos.ticker!=t]; st['held_days'].pop(t,None); events.append(('stop',t,c,pnl,f'stop {ret*100:.1f}%',r.news))
    elif c>=s:
        st['pending_exits'].append({'ticker':t,'reason':f'close {c:.2f} >= SMA25 {s:.2f}; exit at next open'})
    elif st['held_days'].get(t,0)>=MAXHOLD:
        st['pending_exits'].append({'ticker':t,'reason':f'max hold {MAXHOLD} trading days; exit at next open'})
# 4. new signals
sma=C.rolling(SMA).mean().loc[D]; cl=C.loc[D]
disc=(1-cl/sma)
sig=disc[(disc>=DIP)&disc.notna()].drop('SPY',errors='ignore').sort_values(ascending=False)
held=set(pos.ticker)|{p['ticker'] for p in st['pending_entries']}
slots=MAXPOS-len(pos)-len(st['pending_entries'])
missing=[s for s in syms if pd.isna(cl.get(s))]
if missing: log.append(f'{len(missing)} tickers had no close on {Ds}: {missing[:15]}')
def news(t):
    try:
        n=yf.Ticker(t).news[:3]
        out=[]
        for x in n:
            c=x.get('content',x); out.append(c.get('title') or x.get('title',''))
        return ' | '.join(o for o in out if o)[:300] or 'no news found'
    except Exception as e: return 'no news found'
for t,v in sig.items():
    if t in held: continue
    if slots>0:
        nw=news(t); slots-=1
        st['pending_entries'].append({'ticker':t,'signal_date':Ds,'sma':float(sma[t]),'close':float(cl[t]),'disc':float(v),'news':nw})
        addtr(Ds,t,'SIGNAL',round(float(cl[t]),4),0,0,f'{v*100:.1f}% below SMA25 {sma[t]:.2f}; entry queued for next open. News: {nw}')
        events.append(('signal',t,float(cl[t]),0,f'{v*100:.1f}% below 25-day avg',nw))
    else:
        addtr(Ds,t,'SKIPPED_SIGNAL',round(float(cl[t]),4),0,0,f'{v*100:.1f}% below SMA25; no free slot (max {MAXPOS})')
# 5. equity
pv=0.0
for _,r in pos.iterrows():
    c=px(C,r.ticker,D) or r.entry_price; pv+=r.shares*c
spyc=px(C,'SPY',D)
spyv=st['spy_shares']*spyc if st['spy_shares'] else CAP
eqv=cash+pv
eq.loc[len(eq)]=[Ds,round(cash,2),round(pv,2),round(eqv,2),round(spyv,2),len(pos)]
pos.to_csv('positions.csv',index=False); tr.to_csv('trades.csv',index=False); eq.to_csv('equity.csv',index=False)
st['cash']=cash; st['last_run']=Ds; json.dump(st,open('state.json','w'),indent=1)
closed=tr[tr.event=='EXIT']; wins=(closed.pnl.astype(float)>0).sum()
summ=dict(date=Ds,equity=round(eqv,2),ret=round((eqv/CAP-1)*100,2),spy=round(spyv,2),spy_ret=round((spyv/CAP-1)*100,2),open=len(pos),closed=len(closed),wins=int(wins),nsignals=len(sig),pending_entries=[p['ticker'] for p in st['pending_entries']],pending_exits=[p['ticker'] for p in st['pending_exits']])
open(f'runs/{Ds}.md','w').write(f"# Run {Ds}\n\n{json.dumps(summ,indent=1)}\n\n## Events\n"+'\n'.join(map(str,events))+'\n\n## Log\n'+'\n'.join(log)+'\n\n## Signals\n'+sig.head(30).to_string()+'\n')
print(json.dumps(summ,indent=1)); print('EVENTS',events); print('LOG',log)
