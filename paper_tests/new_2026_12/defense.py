"""SIFT research only. Historical closes through Dec 11 2026."""
import json
import pandas as pd
import numpy as np
from bear_lab import SPY, ROOT, get, replay, load, write_json
from bear_cross import END, account
from reserve import bills

SECTORS = ['XLP','XLU','XLV']


def sector_prices(spy):
    data = {}
    for symbol in SECTORS:
        r = get(SPY.replace('/SPY?', '/'+symbol+'?').format(1797120000))['chart']['result'][0]
        s = pd.Series(r['indicators']['adjclose'][0]['adjclose'],
                      index=pd.to_datetime(r['timestamp'],unit='s').normalize())
        if r['meta']['symbol'] != symbol or not s.index.equals(spy.index) or not s.between(.001,1e6).all():
            raise ValueError(symbol)
        data[symbol] = s
    data['BIL'] = bills(spy)
    return pd.DataFrame(data)


def targets(prices, spy):
    # Reconsider on the first session of a month. Fill one close later.
    score = prices[SECTORS].pct_change(63,fill_method=None)
    choice = score.fillna(-np.inf).idxmax(axis=1)
    choice = choice.where((spy < spy.rolling(200).mean()) & (score.max(axis=1)>0),'BIL')
    month = spy.index.to_period('M')
    return choice.where(~month.duplicated()).ffill().shift(1)


def sector_run(prices, picks, mode):
    values = np.zeros(4)
    cash = peak = 10000.
    prev = prices.iloc[0].values
    dd = entries = 0
    halted = False
    for day, *px in prices.itertuples(name=None):
        values *= np.array(px)/prev
        prev = np.array(px)
        equity = cash + values.sum()
        weights = np.array([0.,0.,0.,1.])
        if mode == 'Sector rotation' and picks[day] in SECTORS:
            weights[SECTORS.index(picks[day])] = .1
            weights[3] = .9
        elif mode == 'Equal sectors':
            weights[:3] = .1/3
            weights[3] = .9
        if halted:
            weights[:] = 0
        # Solve for post-cost capital so cash never finances turnover.
        net = equity
        for _ in range(6):
            net = equity - .0005*np.abs(weights*net-values).sum()
        new = weights*net
        entries += int(((new[:3]>0)&(values[:3]==0)).any())
        values, cash = new, net if halted else 0.
        peak = max(peak,net)
        dd = min(dd,net/peak-1)
        halted |= mode=='Sector rotation' and dd<=-.10
    return account(mode,net/100-100,100*dd,entries,halted)


def build():
    data = dict(load())
    prices = sector_prices(data['SPY'].loc[:END])
    picks = targets(prices,data['SPY'].loc[:END])
    report = {'markets':{},'status':'Retrospective experiments only. No selector changes.'}
    for asset, windows in json.loads((ROOT/'paper-10k.json').read_text())['markets'].items():
        s = data[asset].loc[:END]
        slow = s.rolling(200).mean()
        bear = (s<slow)&(slow<slow.shift(20))
        fast = s.rolling(10).mean()
        rules = {'Bear rally':(bear & (s>fast)).astype(int),
                 'Sustained decline':-bear.astype(int)}
        market = report['markets'][asset] = {}
        for k,w in windows.items():
            a,b = w['start'],w['end']
            row = market[k] = {'accounts':[]}
            for name,sig in rules.items():
                m = replay(s,sig,a,b,asset)
                row['accounts'].append(account(name,m['net'],m['dd'],m['entries'],m['halted']))
            if asset=='SPY':
                panel = prices.loc[max(a,'2007-05-30'):b]
                row['sector_start'] = str(panel.index[0].date())
                row['sector'] = [sector_run(panel,picks,n) for n in ('Sector rotation','Equal sectors','Bills only')]
    json.dumps(report,allow_nan=False)
    write_json(ROOT/'defense-10k.json',report)


if __name__=='__main__':
    build()
