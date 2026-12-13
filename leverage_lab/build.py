#!/usr/bin/env python3
"""Leverage Lab site data: frozen backtest (backtest_results.json, never rewritten) + forward paper tracking
from 2026-12-13 00:00 UTC on the same frozen rules. Writes data/leverage_lab.js (window.LEVERAGE_LAB).
Paper / simulation only. Research-only: nothing here is read by data.js, desk scoring, rankings or Live View.
Non-fatal in publish.sh: on any failure the previous data/leverage_lab.js stays in place."""
import json, os, sys, datetime as dt
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import fetch, engine as E
OUT = os.path.join(ROOT, "data", "leverage_lab.js")
FWD = dt.date(2026, 12, 13)
def ms(d): return int(dt.datetime(d.year, d.month, d.day, tzinfo=dt.timezone.utc).timestamp() * 1000)
def iso(t): return dt.datetime.fromtimestamp(t / 1000, dt.timezone.utc).strftime("%Y-%m-%d")
bt = json.load(open(os.path.join(HERE, "backtest_results.json")))
specs = {}
for f in sorted(os.listdir(os.path.join(HERE, "specs"))):
    txt = open(os.path.join(HERE, "specs", f)).read()
    get = lambda k: next((l.split(":", 1)[1].strip() for l in txt.splitlines() if l.startswith(k + ":")), "")
    specs[f[:4]] = dict(file=f, title=txt.splitlines()[0].lstrip("# ").strip(), category=get("Category"), why=get("Why we picked this"), sha256=bt["spec_sha256"].get(f))
today = dt.datetime.now(dt.timezone.utc).date()
FS = ms(FWD)
forward = {}; notes = []
try:
    btc = fetch.klines("BTCUSDT", "1d", dt.date(2026, 4, 1), today)
    fb = E.Funding(fetch.funding("BTCUSDT", dt.date(2026, 11, 1), today))
    H = {s: fetch.klines(s, "1h", FWD - dt.timedelta(days=2), today) for s in E.SCALP_SYMS}
    F = {s: fetch.funding(s, dt.date(2026, 12, 1), today) for s in E.SCALP_SYMS}
except Exception as e:
    print(f"leverage_lab: data fetch failed ({e}); keeping previous data/leverage_lab.js", file=sys.stderr); sys.exit(1)
last_daily = max((b["t"] for b in btc), default=0)
last_hourly = max((b["t"] for s in E.SCALP_SYMS for b in H[s]), default=0)
def pack(curve): return [[iso(t), round(v, 2)] for t, v in curve]
def fwd_entry(vid, r, curve, liqs, trades=None, open_pos=None):
    m = E.metrics(curve) if curve else {}
    return dict(id=vid, marks=len(curve), curve=pack(curve), end=m.get("end"), ret=m.get("total_return"), max_dd=m.get("max_dd"),
                liquidations=liqs, trades=(len(trades) if trades is not None else None), recent=(trades or [])[-8:],
                open=(dict(sym=open_pos.get("sym", "BTCUSDT"), since=iso(open_pos["t"]), entry=round(open_pos["entry"], 6)) if open_pos else None))
if last_daily >= FS:
    for L in [1, 2, 3, 5, 10, 25]:
        r = E.ladder(btc, fb, L, FS); forward[f"LL-1-{L}x"] = fwd_entry(f"LL-1-{L}x", r, r["curve"], 1 if r["liq_t"] else 0)
    for L in [2, 3]:
        r = E.carry(btc, fb, L, FS); forward[f"LL-2-{L}x"] = fwd_entry(f"LL-2-{L}x", r, r["curve"], len(r["liq_ts"]))
    for L in [3, 5]:
        r = E.dip(btc, fb, L, FS); tr = r["trades"]
        forward[f"LL-4-{L}x"] = fwd_entry(f"LL-4-{L}x", r, r["curve"], sum(1 for t in tr if t["how"] == "liquidation"), tr, r["open"])
if last_hourly >= FS:
    for L in [10, 25]:
        r = E.scalp(H, F, L, FS); tr = r["trades"]
        forward[f"LL-3-{L}x"] = fwd_entry(f"LL-3-{L}x", r, r["curve"], sum(1 for t in tr if t["how"] == "liquidation"), tr, r["open"])
for t in (forward.get("LL-3-10x", {}).get("recent") or []) + (forward.get("LL-3-25x", {}).get("recent") or []) + (forward.get("LL-4-3x", {}).get("recent") or []) + (forward.get("LL-4-5x", {}).get("recent") or []):
    t["entry_d"] = iso(t["entry_t"]); t["exit_d"] = iso(t["exit_t"])
if not forward: notes.append("Forward tracking starts Dec 13, 2026 (UTC). The first mark appears after Binance publishes that day's archive file, usually the next morning.")
for v in bt["variants"]:
    for t in (v.get("recent_trades") or []) + (v.get("trades_list") or []):
        t["entry_d"] = iso(t["entry_t"] * 1 if t["entry_t"] > 1e11 else t["entry_t"] * 1000); t["exit_d"] = iso(t["exit_t"] if t["exit_t"] > 1e11 else t["exit_t"] * 1000)
from zoneinfo import ZoneInfo
now_et = dt.datetime.now(ZoneInfo("America/New_York"))
out = dict(
    label="New experiment", status="Research-only", paperOnly=True,
    builtAt=now_et.strftime("%Y-%m-%d %H:%M ET"), lastUpdatedET=now_et.strftime("%b %-d, %Y, %-I:%M %p ET"),
    forwardStart=str(FWD), dataThrough=dict(daily=(iso(last_daily) if last_daily else None), hourly=(iso(last_hourly) if last_hourly else None)),
    backtestWindowEnd=bt["window_end"], specs=specs, deflated=bt["deflated"], ruinTable=bt["ruin_table"],
    ladderPaths=bt["ladder_paths"], variants=bt["variants"], forward=forward, notes=notes,
    model=dict(fee=E.FEE, spotFee=E.SPOT_FEE, mmr=E.MMR, slipMajor=0.0002, slipAlt=0.0005),
    sources=["Binance USDT-M perpetual klines and funding history, public archive at data.binance.vision",
             "OKX public funding-rate history, forward funding for the current month only (Binance archives it monthly)"],
    unavailable=["Binance live futures API (fapi) and Bybit API: HTTP 451/403 from SIFT's research box, so the public archives are used instead",
                 "Order-book depth and liquidation-engine queue: not public, so liquidation fills use a single 0.5% maintenance-margin tier",
                 "The Threads trader's full trade history: only one screenshot was available, so LL-3 models the style, not his actual trades"])
for v in out["variants"]:
    for k in ("T", "days"): v.pop(k, None)
tmp = OUT + ".tmp"
with open(tmp, "w") as f:
    f.write("/* Generated by leverage_lab/build.py. Do not edit by hand. Leverage Lab: Research-only, paper only, new experiment. Never read by rankings, desk scoring or Live View. */\n")
    f.write("window.LEVERAGE_LAB = " + json.dumps(out, separators=(",", ":")) + ";\n")
os.replace(tmp, OUT)
print(f"leverage_lab.js OK: {len(out['variants'])} backtest variants, {len(forward)} forward, daily data through {out['dataThrough']['daily']}")
