#!/usr/bin/env python3
"""Run the preregistered Leverage Lab backtests ONCE and write backtest_results.json (frozen evidence).
Refuses to overwrite an existing results file. Specs and hashes: specs/ + SHA256SUMS.txt."""
import json, os, sys, datetime as dt, hashlib
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fetch, engine as E
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.environ.get("LL_OUT", os.path.join(HERE, "backtest_results.json"))
if os.path.exists(OUT): sys.exit("backtest_results.json already exists; evidence is frozen. Refusing to overwrite.")
def ms(d): return int(dt.datetime(d.year, d.month, d.day, tzinfo=dt.timezone.utc).timestamp() * 1000)
END = dt.date(2026, 11, 30); END_T = ms(END)
btc = fetch.klines("BTCUSDT", "1d", dt.date(2019, 9, 1), END)
fb = E.Funding(fetch.funding("BTCUSDT", dt.date(2019, 9, 1), END))
H = {s: fetch.klines(s, "1h", dt.date(2021, 12, 1), END) for s in E.SCALP_SYMS}
F = {s: fetch.funding(s, dt.date(2021, 12, 1), END) for s in E.SCALP_SYMS}
def wk(curve, keep=()):
    out = [c for k, c in enumerate(curve) if k % 7 == 0 or k == len(curve) - 1 or c[0] in keep]
    return [[c[0] // 1000, round(c[1], 2)] for c in out]
res = dict(generatedAt=dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), window_end=str(END), variants=[], ladder_paths={}, ruin_table=[])
trials = []
# LL-1
LEVS = [1, 2, 3, 5, 10, 25]
for start in ["2020-01-01", "2022-01-01", "2023-01-01", "2025-01-01"]:
    st = ms(dt.date.fromisoformat(start)); res["ladder_paths"][start] = {}
    for L in LEVS:
        r = E.ladder(btc, fb, L, st, END_T)
        res["ladder_paths"][start][str(L)] = dict(curve=wk(r["curve"], (r["liq_t"],)), liq_t=(r["liq_t"] // 1000 if r["liq_t"] else None),
                                                  liq_px_at_entry=round(r["liq_px_at_entry"], 2), entry=round(r["entry"], 2), m=E.metrics(r["curve"]))
        if start == "2020-01-01":
            m = E.metrics(r["curve"]); trials.append(m)
            res["variants"].append(dict(id=f"LL-1-{L}x", spec="LL-1", lev=L, liquidations=1 if r["liq_t"] else 0, liq_t=(r["liq_t"] // 1000 if r["liq_t"] else None), **{k: v for k, v in m.items() if k not in ("sr_daily",)}))
starts = []
d = dt.date(2020, 1, 1)
while d <= dt.date(2026, 11, 1):
    starts.append(d); d = dt.date(d.year + (d.month == 12), d.month % 12 + 1, 1)
for L in LEVS:
    days_to = []; n_liq = 0
    for s in starts:
        r = E.ladder(btc, fb, L, ms(s), END_T)
        if r["liq_t"]: n_liq += 1; days_to.append((r["liq_t"] - ms(s)) // E.DAY)
        else: days_to.append(None)
    def share(k): return round(100 * sum(1 for x in days_to if x is not None and x < k) / len(starts), 1)
    liq_days = sorted(x for x in days_to if x is not None)
    res["ruin_table"].append(dict(lev=L, starts=len(starts), within7=share(7), within30=share(30), within90=share(90), within365=share(365),
                                  ever=round(100 * n_liq / len(starts), 1), median_days=(liq_days[len(liq_days) // 2] if liq_days else None)))
# LL-2
for L in [2, 3]:
    r = E.carry(btc, fb, L, ms(dt.date(2020, 1, 1)), END_T); m = E.metrics(r["curve"]); trials.append(m)
    res["variants"].append(dict(id=f"LL-2-{L}x", spec="LL-2", lev=L, liquidations=len(r["liq_ts"]), liq_ts=[t // 1000 for t in r["liq_ts"]], rebalances=r["rebalances"],
                                fees=round(r["fees"], 2), funding_net=round(r["funding_net"], 2), curve=wk(r["curve"], tuple(r["liq_ts"])), **{k: v for k, v in m.items() if k != "sr_daily"}))
def tstats(tr):
    w = [t for t in tr if t["pnl"] > 0]; l = [t for t in tr if t["pnl"] <= 0]
    gp = sum(t["pnl"] for t in w); gl = -sum(t["pnl"] for t in l)
    return dict(trades=len(tr), win_rate=round(100 * len(w) / len(tr), 1) if tr else None, profit_factor=round(gp / gl, 2) if gl > 0 else None,
                avg_roi_margin=round(sum(t["roi_margin"] for t in tr) / len(tr), 2) if tr else None,
                share_ge_100pct=round(100 * sum(1 for t in tr if t["roi_margin"] >= 100) / len(tr), 1) if tr else None,
                exits={k: sum(1 for t in tr if t["how"] == k) for k in ("target", "stop", "stop-gap", "time", "liquidation")})
# LL-3
for L in [10, 25]:
    r = E.scalp(H, F, L, ms(dt.date(2022, 1, 1)), END_T + E.DAY - 1); m = E.metrics(r["curve"]); trials.append(m)
    ts = tstats(r["trades"])
    res["variants"].append(dict(id=f"LL-3-{L}x", spec="LL-3", lev=L, liquidations=ts["exits"]["liquidation"], ruin_t=(r["ruin_t"] // 1000 if r["ruin_t"] else None),
                                curve=wk(r["curve"]), recent_trades=r["trades"][-12:], **ts, **{k: v for k, v in m.items() if k != "sr_daily"}))
# LL-4
for L in [3, 5]:
    r = E.dip(btc, fb, L, ms(dt.date(2020, 4, 1)), END_T); m = E.metrics(r["curve"]); trials.append(m)
    ts = tstats(r["trades"])
    res["variants"].append(dict(id=f"LL-4-{L}x", spec="LL-4", lev=L, liquidations=ts["exits"]["liquidation"], curve=wk(r["curve"]), trades_list=r["trades"], **ts, **{k: v for k, v in m.items() if k != "sr_daily"}))
sr0, dsr = E.deflated_sharpe(trials)
res["deflated"] = dict(N=len(trials), sr0_annual=round(sr0 * (365 ** 0.5), 3))
one = res["variants"][0]["sharpe"]
for v, p in zip(res["variants"], dsr):
    v["dsr_prob"] = round(p, 3)
    v["pass"] = bool(v["liquidations"] == 0 and v["sharpe"] > one and p >= 0.95) if v["id"] != "LL-1-1x" else None
    v["breaks_dd_rule"] = v["max_dd"] > 10
for v in res["variants"]: v.pop("skew", None); v.pop("kurt", None)
res["spec_sha256"] = {l.split()[1].split("/")[-1]: l.split()[0] for l in open(os.path.join(HERE, "SHA256SUMS.txt")) if l.strip()}
json.dump(res, open(OUT, "w"), separators=(",", ":"))
for v in res["variants"]:
    print(v["id"], "CAGR", v["cagr"], "DD", v["max_dd"], "Sh", v["sharpe"], "liq", v["liquidations"], "DSR", v["dsr_prob"], "trades", v.get("trades"), "wr", v.get("win_rate"), "pf", v.get("profit_factor"), "end", v["end"])
print("ruin", res["ruin_table"]); print("deflated", res["deflated"])
