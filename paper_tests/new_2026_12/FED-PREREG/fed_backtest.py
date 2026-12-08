"""FED-1 backtest: Bitcoin around FOMC announcements. Implements PREREGISTRATION.md
(sha256 b4d7affe..., commit 0664cbf). Paper only. New experiment."""
import json, math
from statistics import NormalDist
import numpy as np
import pandas as pd

FEE = 0.00375
ND = 2000
SEED = 20261207
START = 2000.0
ENTRIES = [-5, -4, -3, -2, -1, 0]
EXITS = [0, 1, 2, 3, 5, 7, 10, 14, 21, 30]
POST_EXITS = [1, 2, 3, 5, 7, 10, 14, 21, 30]
HOLDOUT_START = pd.Timestamp("2023-12-07")
PORT_START = pd.Timestamp("2013-01-25")
PORT_END = pd.Timestamp("2026-12-07")
HPORT_START = pd.Timestamp("2023-12-08")

px = pd.read_csv("btc_usd_daily_bitstamp.csv", parse_dates=["date"]).set_index("date")["close"].astype(float)
cb = pd.read_csv("btc_usd_daily_coinbase.csv", parse_dates=["date"]).set_index("date")["close"].astype(float)
ev = pd.read_csv("fomc_decisions.csv", parse_dates=["decision_date"])
ev["split"] = np.where(ev.decision_date >= HOLDOUT_START, "holdout", "in_sample")

def close_at(series, dates):
    """close on given dates; NaN if outside data."""
    idx = pd.DatetimeIndex(dates)
    out = series.reindex(idx).to_numpy(dtype=float)
    return out

def off(dates, k):
    return pd.DatetimeIndex(dates) + pd.Timedelta(days=k)

# ---------------------------------------------------------------- event table
rows = []
for _, r in ev.iterrows():
    D = r.decision_date
    c = {k: close_at(px, [D + pd.Timedelta(days=k)])[0] for k in [-1, 0, 1, 7, 30, 60]}
    row = dict(decision_date=D.date().isoformat(), weekday=r.weekday, decision=r.decision, change_bp=int(r.change_bp),
               scheduled=r.scheduled, split=r.split, btc_close_day_minus1=round(c[-1], 2))
    for k in [0, 1, 7, 30, 60]:
        ret = c[k] / c[-1] - 1 if not np.isnan(c[k]) else np.nan
        lab = "decision_day" if k == 0 else f"plus{k}d"
        row[f"btc_ret_{lab}_pct"] = round(ret * 100, 2) if not np.isnan(ret) else np.nan
        row[f"usd2k_gross_{lab}"] = round(START * (1 + ret), 2) if not np.isnan(ret) else np.nan
        row[f"usd2k_net_{lab}"] = round(START * (1 + ret) * (1 - FEE) ** 2, 2) if not np.isnan(ret) else np.nan
    rows.append(row)
event_table = pd.DataFrame(rows)
event_table.to_csv("event_table.csv", index=False)

def summarize(df, by):
    out = []
    for key, g in df.groupby(by):
        d = {by: key, "meetings": len(g)}
        for lab in ["decision_day", "plus1d", "plus7d", "plus30d", "plus60d"]:
            s = g[f"btc_ret_{lab}_pct"].dropna()
            d[f"avg_{lab}_pct"] = round(s.mean(), 2) if len(s) else np.nan
            d[f"median_{lab}_pct"] = round(s.median(), 2) if len(s) else np.nan
            d[f"pct_positive_{lab}"] = round((s > 0).mean() * 100, 1) if len(s) else np.nan
            d[f"n_{lab}"] = len(s)
        out.append(d)
    return pd.DataFrame(out)

by_year = summarize(event_table.assign(year=event_table.decision_date.str[:4]), "year")
by_type = summarize(event_table, "decision")
by_type_split = summarize(event_table.assign(group=event_table.decision + " / " + event_table.split), "group")
by_year.to_csv("summary_by_year.csv", index=False)
by_type.to_csv("summary_by_decision_type.csv", index=False)
by_type_split.to_csv("summary_by_decision_type_and_split.csv", index=False)

# $2K day-before outcomes: average/median value by decision type
usd = []
for key, g in list(event_table.groupby("decision")) + [("all", event_table)]:
    d = {"decision": key, "meetings": len(g)}
    for lab in ["decision_day", "plus1d", "plus7d", "plus30d", "plus60d"]:
        s = g[f"usd2k_net_{lab}"].dropna()
        d[f"avg_2k_net_{lab}"] = round(s.mean(), 2)
        d[f"median_2k_net_{lab}"] = round(s.median(), 2)
        d[f"share_above_2k_net_{lab}_pct"] = round((s > START).mean() * 100, 1)
    usd.append(d)
pd.DataFrame(usd).to_csv("usd2k_day_before_by_type.csv", index=False)

# ---------------------------------------------------------------- variants
variants = []
for e in ENTRIES:
    for x in EXITS:
        if x > e:
            variants.append(("L", e, x))
for e in ENTRIES:
    for x in EXITS:
        if x > e:
            variants.append(("C", e, x))
for x in POST_EXITS:
    variants.append(("H", 0, x))
for x in POST_EXITS:
    variants.append(("N", 0, x))
assert len(variants) == 136

def tag_filter(fam, tags):
    if fam == "H":
        return tags == "hike"
    if fam == "N":
        return tags != "hike"
    return np.ones(len(tags), dtype=bool)

def merged_intervals(dates, e, x):
    """list of (entry_date, exit_date) merged when overlapping/touching."""
    iv = sorted((d + pd.Timedelta(days=e), d + pd.Timedelta(days=x)) for d in dates)
    out = []
    for a, b in iv:
        if out and a <= out[-1][1]:
            out[-1] = (out[-1][0], max(out[-1][1], b))
        else:
            out.append((a, b))
    return out

EPOCH = pd.Timestamp("1970-01-01")
def _dn(d):
    return (pd.Timestamp(d) - EPOCH).days
_PX_DN0 = _dn(px.index[0])
_PX_ARR = px.to_numpy(dtype=float)
assert (np.diff(px.index.values).astype("timedelta64[D]").astype(int) == 1).all()

def _cl(dn):
    i = np.asarray(dn) - _PX_DN0
    out = np.full(i.shape, np.nan)
    ok = (i >= 0) & (i < len(_PX_ARR))
    out[ok] = _PX_ARR[i[ok]]
    return out

def trade_scores(series, dates, tags, fam, e, x):
    """per-window trade scores (net). dates: list/array of Timestamps or int day numbers."""
    dn = np.array([_dn(d) if not isinstance(d, (int, np.integer)) else d for d in dates])
    tg = np.asarray(tags)
    if fam == "H":
        dn = dn[tg == "hike"]
    elif fam == "N":
        dn = dn[tg != "hike"]
    if len(dn) == 0:
        return np.array([])
    dn = np.sort(dn)
    ent = dn + e; ex = dn + x
    if len(dn) > 1 and not np.all(ent[1:] > ex[:-1]):
        iv = []
        for a_, b_ in zip(ent, ex):
            if iv and a_ <= iv[-1][1]:
                iv[-1][1] = max(iv[-1][1], b_)
            else:
                iv.append([a_, b_])
        ent = np.array([i[0] for i in iv]); ex = np.array([i[1] for i in iv])
    a = _cl(ent); b = _cl(ex)
    if fam in ("L", "N"):
        return (b / a) * (1 - FEE) ** 2 - 1
    return (a / b) * (1 - FEE) ** 2 - 1

def portfolio(series, dates, tags, fam, e, x, start, end):
    """Daily equity marked at each UTC close.
    state[i] = True if BTC is held from close i to close i+1.
    L/N: long from the entry close (D+e) up to the exit close (D+x), cash otherwise.
    C/H: cash from the entry close (D+e) up to the exit close (D+x), long otherwise.
    Fees 0.375% on every switch at the close where the switch happens."""
    days = series.loc[start:end]
    closes = days.to_numpy()
    iv = merged_intervals([d for d, t in zip(dates, tags) if tag_filter(fam, np.array([t]))[0]], e, x)
    inside = np.zeros(len(days), dtype=bool)
    for a, b in iv:
        inside |= (days.index >= a) & (days.index < b)
    state = inside if fam in ("L", "N") else ~inside
    # Before the start close the book is in cash. Families C/H (long by default) buy at the start close unless a
    # cash window covers it; families L/N buy at the start close only if a long window covers it.
    val = START
    pos = bool(state[0])
    if pos:
        val = START * (1 - FEE)
        units = val / closes[0]
    eq = np.empty(len(days)); eq[0] = val
    cash = val
    days_in = 0
    entries = 1 if pos else 0
    closed = []
    entry_val = val if pos else None
    for i in range(1, len(days)):
        if pos:
            val = units * closes[i]
            days_in += 1
        want = bool(state[i])
        if want and not pos:
            val = val * (1 - FEE); units = val / closes[i]; pos = True; entry_val = val; entries += 1
        elif (not want) and pos:
            val = val * (1 - FEE); cash = val; pos = False
            closed.append(val / entry_val - 1)
        eq[i] = val
    if pos:
        closed_open = val / entry_val - 1
    rets = np.diff(eq) / eq[:-1]
    peak = np.maximum.accumulate(eq)
    mdd = float((eq / peak - 1).min())
    years = (days.index[-1] - days.index[0]).days / 365.25
    cagr = (eq[-1] / START) ** (1 / years) - 1
    sd = rets.std(ddof=1)
    sharpe = float(rets.mean() / sd * math.sqrt(365)) if sd > 0 else 0.0
    closed = np.array(closed)
    return dict(equity=pd.Series(eq, index=days.index), final=float(eq[-1]), cagr=float(cagr), mdd=mdd, sharpe=sharpe,
                exposure=(days_in + (1 if state[0] else 0)) / len(days), daily_rets=rets, entries=entries,
                closed_trades=len(closed), win_rate=float((closed > 0).mean()) if len(closed) else np.nan)

def buy_hold(series, start, end):
    days = series.loc[start:end]
    eq = START * (1 - FEE) * days / days.iloc[0]
    rets = np.diff(eq) / eq[:-1]
    peak = np.maximum.accumulate(eq)
    years = (days.index[-1] - days.index[0]).days / 365.25
    return dict(final=float(eq.iloc[-1]), cagr=float((eq.iloc[-1] / START) ** (1 / years) - 1),
                mdd=float((eq / peak).min() - 1), sharpe=float(rets.mean() / rets.std(ddof=1) * math.sqrt(365)),
                equity=eq)

# ---------------------------------------------------------------- random-date draws
real_dates = list(ev.decision_date)
real_tags = list(ev.decision)
is_mask = (ev.split == "in_sample").to_numpy()

EPOCH = pd.Timestamp("1970-01-01")
def _dn(d):
    return (pd.Timestamp(d) - EPOCH).days

REAL_DN = np.array([_dn(d) for d in real_dates])
PX0_DN = _dn(px.index[0]); PXN_DN = _dn(PORT_END)

def draw_pseudo(rng, dates):
    """replace each date by a random UTC date in the same calendar year, >=10 days from every real decision
    date and from every other pseudo date in the draw. Integer day numbers for speed."""
    out = []
    for d in dates:
        y = d.year
        lo = max(_dn(pd.Timestamp(y, 1, 1)), PX0_DN + 5)
        hi = min(_dn(pd.Timestamp(y, 12, 31)), PXN_DN - 30)
        cands = np.arange(lo, hi + 1)
        ok = np.all(np.abs(cands[:, None] - REAL_DN[None, :]) >= 10, axis=1)
        if out:
            ok &= np.all(np.abs(cands[:, None] - np.array(out)[None, :]) >= 10, axis=1)
        c = cands[ok]
        out.append(int(c[rng.integers(len(c))]))
    return [int(v) for v in out]

rng = np.random.default_rng(SEED)
is_dates = [d for d, m in zip(real_dates, is_mask) if m]
ho_dates = [d for d, m in zip(real_dates, is_mask) if not m]
is_tags = [t for t, m in zip(real_tags, is_mask) if m]
ho_tags = [t for t, m in zip(real_tags, is_mask) if not m]
pseudo_is = [draw_pseudo(rng, is_dates) for _ in range(ND)]
pseudo_ho = [draw_pseudo(rng, ho_dates) for _ in range(ND)]

results = []
null_is_store = {}
for fam, e, x in variants:
    s_is = trade_scores(px, is_dates, is_tags, fam, e, x)
    s_ho = trade_scores(px, ho_dates, ho_tags, fam, e, x)
    s_full = trade_scores(px, real_dates, real_tags, fam, e, x)
    null_is = np.array([trade_scores(px, p, is_tags, fam, e, x).mean() for p in pseudo_is])
    null_ho = np.array([trade_scores(px, p, ho_tags, fam, e, x).mean() for p in pseudo_ho])
    p_is = (1 + (null_is >= s_is.mean()).sum()) / (ND + 1)
    p_ho = (1 + (null_ho >= s_ho.mean()).sum()) / (ND + 1)
    pf_full = portfolio(px, real_dates, real_tags, fam, e, x, PORT_START, PORT_END)
    pf_is = portfolio(px, is_dates, is_tags, fam, e, x, PORT_START, HPORT_START)
    pf_ho = portfolio(px, ho_dates, ho_tags, fam, e, x, HPORT_START, PORT_END)
    dsr_sr = pf_is["daily_rets"]
    results.append(dict(family=fam, entry=e, exit=x,
        is_trades=len(s_is), is_score_pct=s_is.mean() * 100, is_median_pct=np.median(s_is) * 100, is_win_pct=(s_is > 0).mean() * 100,
        is_rand_median_pct=np.median(null_is) * 100, is_p=p_is, is_bonf_p=min(1, p_is * 136),
        ho_trades=len(s_ho), ho_score_pct=s_ho.mean() * 100, ho_median_pct=np.median(s_ho) * 100, ho_win_pct=(s_ho > 0).mean() * 100,
        ho_rand_median_pct=np.median(null_ho) * 100, ho_p=p_ho,
        full_trades=len(s_full), full_score_pct=s_full.mean() * 100,
        is_port_sharpe=pf_is["sharpe"],
        full_final=pf_full["final"], full_cagr_pct=pf_full["cagr"] * 100, full_mdd_pct=pf_full["mdd"] * 100, full_sharpe=pf_full["sharpe"], full_exposure_pct=pf_full["exposure"] * 100,
        ho_final=pf_ho["final"], ho_cagr_pct=pf_ho["cagr"] * 100, ho_mdd_pct=pf_ho["mdd"] * 100, ho_sharpe=pf_ho["sharpe"], ho_exposure_pct=pf_ho["exposure"] * 100,
        _daily_is=dsr_sr))
    null_is_store[(fam, e, x)] = null_is

res = pd.DataFrame(results)
# selection: highest in-sample score; tie-break higher in-sample portfolio Sharpe, then shorter window
res["window_len"] = res.exit - res.entry
res = res.sort_values(["is_score_pct", "is_port_sharpe", "window_len"], ascending=[False, False, True]).reset_index(drop=True)
res.drop(columns=["_daily_is"]).round(4).to_csv("grid_results.csv", index=False)

# ---------------------------------------------------------------- DSR for overall winner
def dsr(rets, sr_var_trials, n_trials):
    T = len(rets)
    sr = rets.mean() / rets.std(ddof=1)
    sk = pd.Series(rets).skew(); ku = pd.Series(rets).kurt() + 3  # pandas kurt is excess
    g = 0.5772156649015329
    z = NormalDist().inv_cdf
    sr0 = math.sqrt(sr_var_trials) * ((1 - g) * z(1 - 1 / n_trials) + g * z(1 - 1 / (n_trials * math.e)))
    denom = math.sqrt(max(1e-12, 1 - sk * sr + (ku - 1) / 4 * sr ** 2))
    stat = (sr - sr0) * math.sqrt(T - 1) / denom
    return dict(daily_sr=sr, sr0=sr0, dsr=NormalDist().cdf(stat), skew=sk, kurt=ku, T=T)

sr_trials = np.array([r["_daily_is"].mean() / r["_daily_is"].std(ddof=1) if r["_daily_is"].std(ddof=1) > 0 else 0 for r in results])
winner = res.iloc[0]
wkey = (winner.family, int(winner.entry), int(winner.exit))
w_daily = [r["_daily_is"] for r in results if (r["family"], r["entry"], r["exit"]) == wkey][0]
dsr_w = dsr(w_daily, float(np.var(sr_trials, ddof=1)), 136)

bh_full = buy_hold(px, PORT_START, PORT_END)
bh_ho = buy_hold(px, HPORT_START, PORT_END)

summary = dict(
    prereg_sha256="b4d7affe273ee106f783ed622b38eb3d6701b48024a52b2bc7bc238ccadcc8b1", prereg_commit="0664cbf",
    meetings=len(ev), in_sample=int(is_mask.sum()), holdout=int((~is_mask).sum()),
    overall_winner=dict(family=wkey[0], entry=wkey[1], exit=wkey[2]),
    dsr_winner=dsr_w,
    buy_hold_full={k: v for k, v in bh_full.items() if k != "equity"},
    buy_hold_holdout={k: v for k, v in bh_ho.items() if k != "equity"},
)
json.dump(summary, open("summary.json", "w"), indent=2, default=str)
print(json.dumps(summary, indent=2, default=str))
cols = ["family", "entry", "exit", "is_trades", "is_score_pct", "is_p", "is_bonf_p", "ho_trades", "ho_score_pct", "ho_p", "full_final", "full_cagr_pct", "full_mdd_pct", "full_exposure_pct", "ho_final", "ho_mdd_pct"]
print(res[cols].head(15).round(3).to_string())
for fam in "LCHN":
    print(fam); print(res[res.family == fam][cols].head(3).round(3).to_string())
