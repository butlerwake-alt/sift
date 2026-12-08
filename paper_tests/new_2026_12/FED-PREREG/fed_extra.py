"""FED-1 extra reported checks (descriptive; do not change selection):
- public-commentary claim checks (last 12 hikes; 2022-23 hikes)
- Brian's literal '$2K the day before' windows
- Coinbase robustness for the chosen windows
- portfolio stats of the chosen windows vs buy-and-hold
- baseline check: unconditional 30-day BTC returns"""
import json
import numpy as np, pandas as pd
src = open("fed_backtest.py").read()
cut = src.index("# ---------------------------------------------------------------- random-date draws")
ns = {}; exec(src[:cut], ns)
px, cb, ev = ns["px"], ns["cb"], ns["ev"]
FEE = ns["FEE"]
rd = list(ev.decision_date); tg = list(ev.decision)
t = pd.read_csv("event_table.csv", parse_dates=["decision_date"])
out = {}

# --- claim checks
h = t[t.decision == "hike"].sort_values("decision_date")
last12 = h.tail(12)
out["last12_hikes"] = dict(first=str(last12.decision_date.iloc[0].date()), last=str(last12.decision_date.iloc[-1].date()),
    higher_on_decision_day=int((last12.btc_ret_decision_day_pct > 0).sum()),
    lower_30d_later=int((last12.btc_ret_plus30d_pct < 0).sum()), n=len(last12))
h2223 = h[(h.decision_date >= "2022-01-01") & (h.decision_date <= "2023-12-31")]
out["hikes_2022_23"] = dict(n=len(h2223), **{f"avg_{c}_pct": round(h2223[c].mean(), 2) for c in
    ["btc_ret_decision_day_pct", "btc_ret_plus7d_pct", "btc_ret_plus30d_pct", "btc_ret_plus60d_pct"]})
sept = t[t.decision_date == "2026-09-16"].iloc[0]
out["sept_2026_hike"] = {c: float(sept[c]) for c in ["btc_close_day_minus1", "btc_ret_decision_day_pct", "btc_ret_plus7d_pct", "btc_ret_plus30d_pct", "btc_ret_plus60d_pct"]}
after = px.loc["2026-09-16":]
out["sept_2026_hike"]["peak_close_after_and_date"] = [float(after.max()), str(after.idxmax().date())]

# --- Brian's literal $2K the day before: buy at day -1 close, sell at day x close
rows = []
for x, lab in [(0, "decision_day"), (1, "plus1d"), (7, "plus7d"), (30, "plus30d"), (60, "plus60d")]:
    for grp, g in [("all", t)] + [(k, t[t.decision == k]) for k in ["hike", "cut", "hold"]] + \
                  [("in_sample", t[t.split == "in_sample"]), ("holdout", t[t.split == "holdout"])]:
        gg = g[g[f"usd2k_net_{lab}"].notna()]
        comp = 2000 * np.prod(1 + gg[f"btc_ret_{lab}_pct"] / 100 * 1) * 0  # placeholder
        rows.append(dict(sell_at=f"day +{x}" if x else "decision day close", group=grp, n=len(gg),
                         avg_value_net=round(gg[f"usd2k_net_{lab}"].mean(), 2),
                         median_value_net=round(gg[f"usd2k_net_{lab}"].median(), 2),
                         avg_value_gross=round(gg[f"usd2k_gross_{lab}"].mean(), 2),
                         share_profit_net_pct=round((gg[f"usd2k_net_{lab}"] > 2000).mean() * 100, 1)))
pd.DataFrame(rows).to_csv("usd2k_day_before_by_type.csv", index=False)

# compound across all meetings, reinvesting the proceeds into the next meeting's window (sequential, no overlap issues except 2020)
def compound(g, lab):
    r = g[f"btc_ret_{lab}_pct"].dropna() / 100
    return 2000 * np.prod((1 + r) * (1 - FEE) ** 2)
print("Brian literal: buy day -1, sequential compounding")
for x, lab in [(0, "decision_day"), (1, "plus1d"), (7, "plus7d"), (30, "plus30d"), (60, "plus60d")]:
    print(lab, "all", round(compound(t, lab)), "IS", round(compound(t[t.split == "in_sample"], lab)), "HO", round(compound(t[t.split == "holdout"], lab)))

# --- unconditional baseline: every day's forward return
fwd = {}
for k in [1, 7, 30, 60]:
    r = (px.shift(-k) / px).loc["2013-01-25":] - 1
    r = r.dropna()
    fwd[k] = dict(mean_pct=round(r.mean() * 100, 2), median_pct=round(r.median() * 100, 2), pct_positive=round((r > 0).mean() * 100, 1))
out["unconditional_forward_returns"] = fwd
# FOMC: from day -1 to day -1+k already in event table; also from decision day close to +30
dd = (px.shift(-30) / px) - 1
fomc_0_30 = [dd.get(d, np.nan) for d in rd]
out["fomc_day0_to_plus30_mean_pct"] = round(np.nanmean(fomc_0_30) * 100, 2)

# --- portfolio stats of chosen windows
g = pd.read_csv("grid_results.csv")
chosen = {}
w = g.iloc[0]; chosen["overall_winner"] = (w.family, int(w.entry), int(w.exit))
for f in "LCHN":
    r = g[g.family == f].sort_values(["is_score_pct", "is_port_sharpe"], ascending=[False, False]).iloc[0]
    chosen[f"best_{f}"] = (r.family, int(r.entry), int(r.exit))
chosen["brian_literal_minus1_to_0"] = ("L", -1, 0)
stats = []
for name, (f, e, x) in chosen.items():
    for per, (s0, s1, dates, tags) in {
        "full": (ns["PORT_START"], ns["PORT_END"], rd, tg),
        "in_sample": (ns["PORT_START"], ns["HPORT_START"], [d for d in rd if d < ns["HOLDOUT_START"]], [tt for d, tt in zip(rd, tg) if d < ns["HOLDOUT_START"]]),
        "holdout": (ns["HPORT_START"], ns["PORT_END"], [d for d in rd if d >= ns["HOLDOUT_START"]], [tt for d, tt in zip(rd, tg) if d >= ns["HOLDOUT_START"]])}.items():
        pf = ns["portfolio"](px, dates, tags, f, e, x, s0, s1)
        bh = ns["buy_hold"](px, s0, s1)
        sc = ns["trade_scores"](px, dates, tags, f, e, x)
        stats.append(dict(strategy=name, family=f, entry=e, exit=x, period=per, trades=len(sc),
                          mean_trade_net_pct=round(sc.mean() * 100, 2), median_trade_net_pct=round(np.median(sc) * 100, 2),
                          trade_win_pct=round((sc > 0).mean() * 100, 1),
                          final_usd=round(pf["final"], 2), cagr_pct=round(pf["cagr"] * 100, 2), mdd_pct=round(pf["mdd"] * 100, 2),
                          sharpe=round(pf["sharpe"], 2), exposure_pct=round(pf["exposure"] * 100, 1),
                          bh_final_usd=round(bh["final"], 2), bh_cagr_pct=round(bh["cagr"] * 100, 2), bh_mdd_pct=round(bh["mdd"] * 100, 2), bh_sharpe=round(bh["sharpe"], 2)))
st = pd.DataFrame(stats)
st.to_csv("chosen_strategies_portfolios.csv", index=False)

# --- Coinbase robustness for chosen windows
rob = []
cb_start = cb.index[0]
for name, (f, e, x) in chosen.items():
    dd_ = [d for d in rd if d + pd.Timedelta(days=e) >= cb_start]
    tt_ = [tt for d, tt in zip(rd, tg) if d + pd.Timedelta(days=e) >= cb_start]
    isd = [d for d in dd_ if d < ns["HOLDOUT_START"]]; ist = [tt for d, tt in zip(dd_, tt_) if d < ns["HOLDOUT_START"]]
    hod = [d for d in dd_ if d >= ns["HOLDOUT_START"]]; hot = [tt for d, tt in zip(dd_, tt_) if d >= ns["HOLDOUT_START"]]
    rob.append(dict(strategy=name, family=f, entry=e, exit=x,
        bitstamp_is_score_pct=round(ns["trade_scores"](px, isd, ist, f, e, x).mean() * 100, 2),
        coinbase_is_score_pct=round(ns["trade_scores"](cb, isd, ist, f, e, x).mean() * 100, 2),
        bitstamp_ho_score_pct=round(ns["trade_scores"](px, hod, hot, f, e, x).mean() * 100, 2),
        coinbase_ho_score_pct=round(ns["trade_scores"](cb, hod, hot, f, e, x).mean() * 100, 2), n_is=len(isd), n_ho=len(hod)))
rb = pd.DataFrame(rob)
rb.to_csv("coinbase_robustness.csv", index=False)
json.dump(out, open("extra_checks.json", "w"), indent=2, default=str)
print(json.dumps(out, indent=1, default=str))
print(st.to_string())
print(rb.to_string())
