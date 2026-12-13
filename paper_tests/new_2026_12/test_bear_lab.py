import pandas as pd
from bear_lab import signals, replay

def test_trap():
    price = pd.Series(list(range(500, 260, -1)) + [280] + [250]*7)
    assert signals(price)["Bull Trap"].iloc[-8:].tolist() == [0,-1,-1,-1,-1,-1,0,0]

def test_lag_and_halt():
    prices = pd.Series([100,100,200,400,800,50,60], index=pd.date_range("2026-01-01", periods=7))
    signal = prices*0-1
    result = replay(prices, signal, "2026-01-02", None, "BTC")
    assert result["halted"] and result["entries"] == 1 and result["exposure"] == "Cash"
    assert -21 < result["net"] < -18
    signal.iloc[0] = 0
    assert replay(prices,signal,"2026-01-02","2026-01-03","BTC")["net"] > -0.1

if __name__ == "__main__":
    test_trap()
    test_lag_and_halt()

def test_selector():
    from bear_lab import route
    s = pd.Series(range(1,501), index=pd.date_range('2017-01-01', periods=500))
    models = signals(s)
    item = {n: {"Early":{"halted":False}} for n in models}
    target = route(s, models, item, '2017', 'SPY')
    assert item['condition'] == 'Uptrend' and not target.any()
    item['selection']['Uptrend']['winner'] = 'Chameleon'
    target = route(s, models, item, '2017', 'SPY')
    assert target.iloc[-1] == 1 and target.iloc[0] == 0

if __name__ == "__main__":
    test_selector()
