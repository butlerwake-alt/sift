#!/workspace/qvenv/bin/python
"""regime_paper — daily FORWARD paper engine for SIFT strategies 11–26. PAPER ONLY.
No keys, no orders, no leverage. Public keyless data only (Yahoo; Coinbase Exchange / OKX public candles fill missing crypto days).
Rules are frozen copies in rules/ (sha256 in MANIFEST.json) of /workspace/sift_strategy_lab/run_20261110.
Signal on close t -> fill at close t+1. Trades only the assets whose target weight changed. Cash earns 0%.
Costs per side: 0.05% stocks/ETFs, 0.25% crypto. $10,000 per strategy. Idempotent: re-running with no new bar is a no-op.
Forward marks start at the Nov 10, 2026 close (11-17) and at the Nov 11, 2026 close (18-21 stocks/ETFs; 22 crypto from its Nov 10 UTC close).
Strategies 18-22: frozen rules/strategies18.py from /workspace/sift_strategy_lab/run_20261111. "3x" = holding a listed 3x ETF with paper cash; no borrowing.
Strategies 23-26: frozen rules/strategies_crypto.py from /workspace/sift_strategy_lab/run_20261111_crypto, opened at the Nov 10, 2026 UTC close.
Backtest numbers live in the strategy lab, never here.
"""
from __future__ import annotations
import csv, json, sys, hashlib, datetime as dt, urllib.request
from pathlib import Path
import numpy as np, pandas as pd

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "rules"))
import lab, strategies as st  # frozen rules
import strategies18 as st18  # frozen rules for 18-22
import strategies_crypto as stc  # frozen rules for 23-26
from pandas.tseries.offsets import CustomBusinessDay
from pandas.tseries.holiday import USFederalHolidayCalendar

_BD = CustomBusinessDay(calendar=USFederalHolidayCalendar())
def _month_ends_live(idx):
    """Forward-safe month ends: the latest bar only counts as a month end if the next business day is in a new month.
    (The frozen lab helper treats the last bar of a partial month as its month end, which would rebalance daily in live use.)"""
    me = set(lab.month_ends(idx)); last = idx[-1]
    if (last + _BD).month == last.month: me.discard(last)
    return me
st.month_ends = _month_ends_live
st18.month_ends = _month_ends_live

STATE, RUNS, DATA = ROOT / "state", ROOT / "runs", ROOT / "data"
CAP = 10_000.0
START_BAR = "2026-11-10"
HIST_START = "2023-01-01"   # enough warm-up for 252-day momentum, 200-day averages and the 1-year volatility median
COST = {"stock": 0.0005, "crypto": 0.0025}
STOCKS = """AAPL MSFT NVDA GOOGL AMZN META AVGO TSLA BRK-B LLY JPM WMT V ORCL MA XOM NFLX COST JNJ PLTR HD PG ABBV BAC UNH KO GE CVX
AMD CSCO IBM WFC PM TMUS MS CRM ABT GS LIN MCD AXP INTU MRK DIS T RTX NOW UBER PEP CAT BX VZ TMO ISRG BKNG QCOM SCHW BA TXN C
GILD AMGN SPGI ADBE BLK ANET NEE PGR LOW DHR SYK HON AMAT ACN UNP KLAC ETN PFE LRCX TJX MU COF DE BSX ADP PANW MDT CB ADI LMT
CRWD KKR APH COP SBUX MO WELL VRTX ICE""".split()   # MMC omitted: no Yahoo data (same as the backtest)
ETFS = "SPY QQQ IWM DIA TLT IEF SHY BIL GLD EFA XLK XLF XLE XLV XLY XLP XLI XLU XLB XLRE XLC".split()
COINS = "BTC ETH XRP BNB SOL DOGE ADA TRX LINK AVAX".split()
# Regime rotator: frozen per-year tables (walk-forward pick from PRIOR years only). 2026 from the Nov 10 lab run.
ROTATOR_TABLES = {2026: {"trend_up": "donchian_55_20", "range": "donchian_55_20", "risk_off": "mom_top10", "trend_down": "spy_hold", "shock": "spy_hold"}}
TAGS = {"s11_breakout": ("stock", "Large-cap 55/20 breakout"), "s12_squeeze": ("stock", "Large-cap squeeze breakout"),
        "s13_btc200": ("crypto", "Bitcoin 200-day trend"), "s14_leader_pb": ("stock", "Leader pullback + regime gate"),
        "s15_crypto_brk": ("crypto", "Crypto breakout + regime gate"), "s16_crypto_mom3": ("crypto", "BTC-gated crypto top-3 momentum"),
        "s17_rotator": ("stock", "Regime rotator (walk-forward)")}
# Strategies 18-22 (run_20261111). kind, name, benchmark column, forward start bar
TAGS18 = {"s18_tqqq_trend": ("stock", "3x Nasdaq trend (TQQQ 200-day)", "QQQ", "2026-11-11"),
          "s19_soxl_trend": ("stock", "3x chip trend (SOXL 200-day)", "SOXX", "2026-11-11"),
          "s20_resid_mom": ("stock", "Residual momentum top 10", "SPY", "2026-11-11"),
          "s21_ibs_tqqq": ("stock", "3x Nasdaq IBS dip-buy", "QQQ", "2026-11-11"),
          "s22_crypto_vt": ("crypto", "Crypto vol-targeted trend + regime gate", "BTC", "2026-11-10")}
EXTRA18 = ["TQQQ", "SOXL", "SOXX", "QQQ"]
# Strategies 23-26 (crypto, run_20261111_crypto). All open at the Nov 10, 2026 UTC close (latest completed crypto close at launch).
TAGS23 = {"s23_crypto_burst": ("crypto", "Crypto momentum burst", "BTC", "2026-11-10"),
          "s24_crypto_hi365": ("crypto", "Crypto 52-week-high leaders", "BTC", "2026-11-10"),
          "s25_crypto_squeeze": ("crypto", "Crypto squeeze breakout + regime gate", "BTC", "2026-11-10"),
          "s26_crypto_weekly": ("crypto", "BTC/ETH weekly momentum + regime gate", "BTC", "2026-11-10")}
def targets23(K, regK):
    return {"s23_crypto_burst": stc.vol_burst(K, regK), "s24_crypto_hi365": stc.hi365(K, regK),
            "s25_crypto_squeeze": stc.bb_squeeze(K, regK), "s26_crypto_weekly": stc.weekly_tsmom(K, regK)}
LOG = []

def log(msg): LOG.append(msg); print(msg)

# ---------------- data ----------------
def _get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "sift-paper/1.0"})
    with urllib.request.urlopen(req, timeout=20) as r: return json.loads(r.read())

def fill_crypto_day(coin, day):
    """Close of one completed UTC daily candle from a public keyless venue. Returns (close, source) or (None, None)."""
    t0 = pd.Timestamp(day, tz="UTC"); t1 = t0 + pd.Timedelta(days=1)
    try:
        rows = _get(f"https://api.exchange.coinbase.com/products/{coin}-USD/candles?granularity=86400&start={t0.isoformat()}&end={t1.isoformat()}")
        for r in rows if isinstance(rows, list) else []:
            if int(r[0]) == int(t0.timestamp()): return float(r[4]), "coinbase"
    except Exception as e:
        if getattr(e, "code", None) != 404: log(f"coinbase {coin} {day}: {e}")   # 404 = pair not listed on Coinbase (e.g. TRX): go to OKX quietly
    try:
        js = _get(f"https://www.okx.com/api/v5/market/history-candles?instId={coin}-USDT&bar=1Dutc&after={int(t1.timestamp()*1000)+1}&limit=3")
        for r in js.get("data", []):
            if int(r[0]) == int(t0.timestamp() * 1000) and r[8] == "1": return float(r[4]), "okx_usdt"
    except Exception as e: log(f"okx {coin} {day}: {e}")
    return None, None

def drop_partial_tail(df, *more):
    """Data note (Nov 30, 2026): Yahoo can publish a session's row before every ticker has its close
    (e.g. 8 of the universe NaN at 8:41 PM ET on Nov 30). Drop trailing rows where a ticker that had a
    close on the previous row is missing, so an incomplete session is never marked; it is processed on
    the next run once complete. Data handling only; no rule change."""
    while len(df) > 1:
        last, prev = df.iloc[-1], df.iloc[-2]
        if not (last.isna() & prev.notna()).any(): break
        log(f"incomplete Yahoo row {str(df.index[-1])[:10]} held back (missing: {', '.join(map(str, df.columns[last.isna() & prev.notna()][:12]))})")
        df = df.iloc[:-1]; more = tuple(m.iloc[:-1] for m in more)
    return (df, *more) if more else df

def load_data():
    import yfinance as yf
    def closes(tks):
        df = yf.download(tks, start=HIST_START, auto_adjust=True, progress=False, threads=True)["Close"]
        return df.dropna(how="all").sort_index()
    se = closes(STOCKS + ETFS)
    now_et = pd.Timestamp.now(tz="America/New_York")
    if se.index[-1].date() == now_et.date() and now_et.hour < 17:   # today's stock bar not final until after the close
        se = se.iloc[:-1]
    import sys; sys.path.insert(0, "/workspace/paper_data"); import close_fill
    se = close_fill.fill_today(close_fill.apply_recorded(se), log)
    se = drop_partial_tail(se)
    se.index = pd.DatetimeIndex(se.index.date)
    k = closes([c + "-USD" for c in COINS]); k.columns = [c.replace("-USD", "") for c in k.columns]
    k.index = pd.DatetimeIndex(k.index.date)
    today_utc = pd.Timestamp.now(tz="UTC").normalize().tz_localize(None)
    k = k[k.index < today_utc]                        # drop the forming UTC candle
    full = pd.date_range(k.index[0], today_utc - pd.Timedelta(days=1), freq="D")
    k = k.reindex(full); fills = []
    for day in full[-10:]:                            # repair recent gaps from public venues
        for c in COINS:
            if pd.isna(k.at[day, c]):
                v, src = fill_crypto_day(c, day.date().isoformat())
                if v is not None: k.at[day, c] = v; fills.append(dict(date=str(day.date()), coin=c, close=v, source=src))
    if fills:
        p = DATA / "crypto_gap_fills.jsonl"
        seen = {(j["date"], j["coin"]) for j in map(json.loads, open(p))} if p.exists() else set()
        with open(p, "a") as f:
            for r in fills:
                if (r["date"], r["coin"]) not in seen: f.write(json.dumps(r) + "\n")
        log(f"filled {len(fills)} missing crypto closes from public venues (see data/crypto_gap_fills.jsonl)")
    k = k.dropna(how="all")
    return se[[c for c in STOCKS if c in se.columns]], se[ETFS], k

def load_extra18():
    """Closes for TQQQ/SOXL/SOXX/QQQ plus QQQ high/low (IBS). Same final-bar rule as load_data."""
    import yfinance as yf
    x = yf.download(EXTRA18, start=HIST_START, auto_adjust=True, progress=False, threads=True)
    c, h, l = (x[f].dropna(how="all").sort_index() for f in ("Close", "High", "Low"))
    now_et = pd.Timestamp.now(tz="America/New_York")
    if c.index[-1].date() == now_et.date() and now_et.hour < 17: c, h, l = c.iloc[:-1], h.iloc[:-1], l.iloc[:-1]
    import sys; sys.path.insert(0, "/workspace/paper_data"); import close_fill
    c = close_fill.fill_today(close_fill.apply_recorded(c), log)
    c, h, l = drop_partial_tail(c, h, l)
    for f in (c, h, l): f.index = pd.DatetimeIndex(f.index.date)
    return c, h, l

def targets18(C, K, regS, regK, X, H, L):
    """Strategies 18-22 target weights. C2 = stock+ETF closes (same as 11-17) plus the extra ETFs, on the stock calendar."""
    C2 = pd.concat([C, X[[c for c in X.columns if c not in C.columns]]], axis=1).reindex(C.index)
    H2, L2 = H.reindex(C.index), L.reindex(C.index); SC = [c for c in C.columns if c not in ETFS]
    W = {"s18_tqqq_trend": st18.lev_trend(C2, regS, under="QQQ", lev="TQQQ"),
         "s19_soxl_trend": st18.lev_trend(C2, regS, under="SOXX", lev="SOXL"),
         "s20_resid_mom": st18.resid_mom(C2, SC, regS),
         "s21_ibs_tqqq": st18.ibs_lev(C2, regS, H2, L2, under="QQQ", lev="TQQQ"),
         "s22_crypto_vt": st18.cr_tsmom_vt(K, regK)}
    return C2, W

# ---------------- target weights (frozen rules) ----------------
def targets(S, E, K):
    C = pd.concat([S, E], axis=1); SC = list(S.columns)
    regS = lab.stock_regime(E); regK = lab.crypto_regime(K, regS)
    W = {"s11_breakout": st.donchian(C, SC, regS), "s12_squeeze": st.squeeze(C, SC, regS),
         "s13_btc200": st.btc_trend(K, regK), "s14_leader_pb": st.leader_pullback(C, SC, regS),
         "s15_crypto_brk": st.crypto_donchian(K, regK, gate=True), "s16_crypto_mom3": st.crypto_mom(K, regK, btc_gate=True)}
    sleeves = {"donchian_55_20": W["s11_breakout"], "mom_top10": st.mom_top(C, SC, regS),
               "spy_hold": pd.DataFrame({"SPY": 1.0}, index=C.index)}
    cols = sorted(set().union(*[s.columns for s in sleeves.values()]))
    R = pd.DataFrame(0.0, index=C.index, columns=cols)
    for d in C.index:
        tbl = ROTATOR_TABLES.get(d.year)
        if tbl is None:
            tbl = ROTATOR_TABLES[max(ROTATOR_TABLES)]
            if d == C.index[-1]: log(f"WARNING: no rotator table for {d.year}; using {max(ROTATOR_TABLES)}. Re-pick with the strategy lab walk-forward and add it.")
        r = regS.get(d)
        if isinstance(r, str) and tbl.get(r) in sleeves:
            s = sleeves[tbl[r]]; R.loc[d, s.columns] = s.loc[d].values
    W["s17_rotator"] = R
    return C, K, regS, regK, W

# ---------------- paper accounting ----------------
def _csv(path, row, cols):
    new = not path.exists()
    with open(path, "a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        if new: w.writeheader()
        w.writerow({c: row.get(c) for c in cols})

EQ_COLS = ["date", "cash", "positions_value", "equity", "exposure", "benchmark", "regime"]
TR_COLS = ["date", "asset", "side", "price", "dollars", "units", "fee", "reason"]

def mark(stt, px):
    return float(stt["cash"]) + sum(u * px[a] for a, u in stt["holdings"].items() if a in px and np.isfinite(px[a]))

def fill(stt, px, target, cost, name, day):
    """Move only assets whose target weight changed. Sells first, then buys capped by cash."""
    filled = stt.get("filled_target", {}); eq = mark(stt, px); trades = []
    changed = {a for a in set(target) | set(filled) if abs(target.get(a, 0) - filled.get(a, 0)) > 1e-9}
    for side in ("SELL", "BUY"):
        for a in sorted(changed):
            p = px.get(a)
            if p is None or not np.isfinite(p) or p <= 0: continue
            want = target.get(a, 0.0) * eq; have = stt["holdings"].get(a, 0.0) * p; delta = want - have
            if side == "SELL" and delta < -1:
                sell = min(-delta, have); fee = sell * cost; u = sell / p
                stt["holdings"][a] = stt["holdings"].get(a, 0) - u
                if stt["holdings"][a] * p < 0.01: stt["holdings"].pop(a)
                stt["cash"] += sell - fee
                trades.append(dict(date=day, asset=a, side="SELL", price=round(p, 6), dollars=round(sell, 2), units=u, fee=round(fee, 4), reason=f"{name}: target {target.get(a,0):.4f}"))
            elif side == "BUY" and delta > 1:
                buy = min(delta, stt["cash"] / (1 + cost))
                if buy <= 1: continue
                fee = buy * cost; u = buy / p
                stt["holdings"][a] = stt["holdings"].get(a, 0) + u; stt["cash"] -= buy + fee
                trades.append(dict(date=day, asset=a, side="BUY", price=round(p, 6), dollars=round(buy, 2), units=u, fee=round(fee, 4), reason=f"{name}: target {target.get(a,0):.4f}"))
    stt["filled_target"] = {a: w for a, w in target.items() if w > 1e-9}
    return trades

def step(tag, kind, name, prices, W, reg, bench_col, start_bar=START_BAR):
    run = RUNS / tag; run.mkdir(parents=True, exist_ok=True); sp = STATE / f"{tag}.json"
    W = W.reindex(prices.index).fillna(0.0)
    tw = lambda d: {a: float(v) for a, v in W.loc[d].items() if v > 1e-9}
    if not sp.exists():
        d0 = pd.Timestamp(start_bar)
        if d0 not in prices.index: raise SystemExit(f"{tag}: start bar {start_bar} missing from data")
        stt = dict(tag=tag, name=name, kind=kind, cash=CAP, holdings={}, filled_target={}, start_cash=CAP, init_bar=start_bar,
                   last_bar=start_bar, pending_target=tw(d0), started_et=dt.datetime.now().isoformat(timespec="seconds"),
                   notes=f"Forward paper. Initialized flat at $10,000 at the {d0.strftime('%b')} {d0.day}, {d0.year} close; that close's signal fills at the next close.")
        _csv(run / "equity.csv", dict(date=start_bar, cash=CAP, positions_value=0, equity=CAP, exposure=0,
                                      benchmark=float(prices.at[d0, bench_col]), regime=reg.get(d0)), EQ_COLS)
        if not (run / "trades.csv").exists():
            with open(run / "trades.csv", "w", newline="") as f: csv.writer(f).writerow(TR_COLS)
        sp.write_text(json.dumps(stt, indent=1)); return dict(tag=tag, status="initialized", bar=start_bar, queued=stt["pending_target"])
    stt = json.loads(sp.read_text())
    bars = [d for d in prices.index if d > pd.Timestamp(stt["last_bar"])]
    if not bars: return dict(tag=tag, status="no_new_bar", bar=stt["last_bar"], equity=round(mark(stt, prices.iloc[-1].to_dict()), 2))
    n = 0
    for d in bars:
        px = {a: float(v) for a, v in prices.loc[d].items() if pd.notna(v)}
        for t in fill(stt, px, stt.get("pending_target", {}), COST[kind], name, str(d.date())): _csv(run / "trades.csv", t, TR_COLS); n += 1
        eq = mark(stt, px)
        _csv(run / "equity.csv", dict(date=str(d.date()), cash=round(stt["cash"], 2), positions_value=round(eq - stt["cash"], 2), equity=round(eq, 2),
                                      exposure=round((eq - stt["cash"]) / eq, 4) if eq else 0, benchmark=px.get(bench_col), regime=reg.get(d)), EQ_COLS)
        stt["pending_target"] = tw(d); stt["last_bar"] = str(d.date()); stt["equity"] = round(eq, 2)
    sp.write_text(json.dumps(stt, indent=1))
    return dict(tag=tag, status="stepped", bars=len(bars), fills=n, bar=stt["last_bar"], equity=stt["equity"], queued=stt["pending_target"])

def regime_snapshot(E, K, regS, regK):
    def one(p, reg, ann):
        r = p.pct_change(); rv = r.rolling(20).std() * np.sqrt(ann); rvm = rv.rolling(252, min_periods=126).median()
        d = reg.dropna().index[-1]
        return dict(regime=reg.loc[d], date=str(d.date()), close=round(float(p.loc[d]), 2), sma50=round(float(lab.sma(p, 50).loc[d]), 2),
                    sma200=round(float(lab.sma(p, 200).loc[d]), 2), ret63=round(100 * float(p.pct_change(63).loc[d]), 2),
                    vol_ratio=round(float((rv / rvm).loc[d]), 2), dd20=round(100 * float((p / p.rolling(20).max() - 1).loc[d]), 2),
                    last20={k: int(v) for k, v in reg.dropna().iloc[-20:].value_counts().items()})
    snap = dict(asOf=dt.datetime.now().strftime("%Y-%m-%d %H:%M ET"), stock=one(E["SPY"], regS, 252) | {"asset": "SPY"},
                crypto=one(K["BTC"], regK, 365) | {"asset": "BTC"},
                definitions="Priority shock > trend_down > risk_off > trend_up > range, data through that close only (rules/lab.py).")
    (STATE / "regime.json").write_text(json.dumps(snap, indent=1)); return snap

def main():
    for d in (STATE, RUNS, DATA): d.mkdir(exist_ok=True)
    man = json.loads((ROOT / "MANIFEST.json").read_text())
    for f, h in man["rules_sha256"].items():
        if hashlib.sha256((ROOT / "rules" / f).read_bytes()).hexdigest() != h: raise SystemExit(f"rules/{f} changed; rules are frozen")
    S, E, K = load_data()
    C, K, regS, regK, W = targets(S, E, K)
    out = {}
    for tag, (kind, name) in TAGS.items():
        prices = C if kind == "stock" else K
        out[tag] = step(tag, kind, name, prices, W[tag], regS if kind == "stock" else regK, "SPY" if kind == "stock" else "BTC")
        print(tag, out[tag])
    try:   # 18-22 run after 11-17 and can never block them
        X, H, L = load_extra18(); C2, W18 = targets18(C, K, regS, regK, X, H, L)
        for tag, (kind, name, bcol, sb) in TAGS18.items():
            prices = C2 if kind == "stock" else K
            out[tag] = step(tag, kind, name, prices, W18[tag], regS if kind == "stock" else regK, bcol, sb)
            print(tag, out[tag])
    except Exception as e:
        log(f"ERROR strategies 18-22: {type(e).__name__}: {e}"); out["s18_22_error"] = str(e)
    try:   # 23-26 (crypto) run last and can never block 11-22
        W23 = targets23(K, regK)
        for tag, (kind, name, bcol, sb) in TAGS23.items():
            out[tag] = step(tag, kind, name, K, W23[tag], regK, bcol, sb); print(tag, out[tag])
    except Exception as e:
        log(f"ERROR strategies 23-26: {type(e).__name__}: {e}"); out["s23_26_error"] = str(e)
    snap = regime_snapshot(E, K, regS, regK)
    rec = dict(ran_et=dt.datetime.now().isoformat(timespec="seconds"), last_stock_bar=str(C.index[-1].date()), last_crypto_bar=str(K.index[-1].date()),
               results=out, regime={"stock": snap["stock"]["regime"], "crypto": snap["crypto"]["regime"]}, log=LOG)
    with open(RUNS / "engine_runs.jsonl", "a") as f: f.write(json.dumps(rec, default=str) + "\n")
    print("regime", rec["regime"])

if __name__ == "__main__":
    main()
