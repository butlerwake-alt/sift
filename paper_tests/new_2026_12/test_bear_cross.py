import pandas as pd
from bear_cross import cross, early_exit, fund_run, account

def test_exit_and_wait():
    p = pd.Series([100]*200 + [90]*25 + [99, 85])
    assert cross(p).iloc[-3:].tolist() == [-1,-1,-1]
    assert early_exit(p).iloc[-3:].tolist() == [-1,0,0]
    assert early_exit(p.iloc[:-2]).equals(early_exit(p).iloc[:-2])

def test_inception_and_cost():
    p = pd.Series([1,2,2], index=pd.date_range("2022-06-21", periods=3))
    r = fund_run(p,p*0-1,"2022","2022")
    assert r["start"] == "2022-06-22" and r["net"] == -0.005
    assert account("Test",r["net"],r["dd"],1,False)["ending"] == 9999.50

if __name__ == "__main__":
    test_exit_and_wait()
    test_inception_and_cost()
