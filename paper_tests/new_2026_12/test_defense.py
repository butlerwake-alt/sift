import pandas as pd
from defense import SECTORS, targets, sector_run

def test_rotation():
    days = pd.bdate_range('2024-01-01',periods=300)
    p = pd.DataFrame(100.,index=days,columns=SECTORS+['BIL'])
    p['XLP'] += range(300)
    spy = pd.Series(range(400,100,-1),index=days)
    picks = targets(p,spy)
    first = days[~days.to_period('M').duplicated()]
    day = first[first>=days[199]][0]
    assert picks[day]=='BIL' and picks[days[days.get_loc(day)+1]]=='XLP'
    p['BIL'] = [100]*250+[70]*50
    m = sector_run(p,picks,'Sector rotation')
    assert m['halted'] and m['drawdown_pct'] < -10
    assert m == sector_run(p.iloc[:252],picks,'Sector rotation')

if __name__=='__main__':
    test_rotation()
