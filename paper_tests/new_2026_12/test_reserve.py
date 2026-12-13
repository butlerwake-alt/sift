import pandas as pd
from reserve import run

def test_reserve():
    days = pd.date_range('2024-01-04', periods=6)
    px = pd.Series([1,2,2,4,1,1], index=days)
    bil = pd.Series([100,99,99,99], index=days[days.weekday<5])
    signal = pd.Series([False,True,True,True,True,True], index=days)
    def sim(mode,n):
        return run(px,bil,signal,days[0],days[n],"BTC",mode)
    assert sim("Reserve Trend",1)["entries"] == 0
    assert sim("Reserve Trend",2)["entries"] == 1
    assert sim("Reserve Trend",2)["ending"] < 10_000
    assert sim("Reserve Trend",5)["halted"]
    assert sim("Bills only",3)["ending"] == sim("Bills only",1)["ending"]
    assert sim("Fixed mix",1)["ending"] > 10_000

if __name__ == "__main__":
    test_reserve()
