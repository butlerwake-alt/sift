#!/usr/bin/env python3
"""Leverage Lab simulator (frozen rules: see specs/ and SHA256SUMS.txt). Paper / simulation only.
Isolated-margin USDT-M perp model with taker fees, slippage, 8h funding and maintenance-margin liquidation."""
import math, statistics as st
from bisect import bisect_left
DAY = 86400000
HOUR = 3600000
FEE = 0.0005          # perp taker fee per side
SPOT_FEE = 0.0010     # spot taker fee per side (LL-2 spot leg)
MMR = 0.005           # maintenance margin rate, single tier
def slip_for(sym): return 0.0002 if sym in ("BTCUSDT", "ETHUSDT") else 0.0005

class Funding:
    def __init__(self, fmap):
        self.t = sorted(fmap); self.r = [fmap[k] for k in self.t]
    def between(self, a, b):
        """Funding events with a < time <= b... returned as (t, rate) for a < t < b+1 (open interval on the left)."""
        i = bisect_left(self.t, a + 1); out = []
        while i < len(self.t) and self.t[i] <= b:
            out.append((self.t[i], self.r[i])); i += 1
        return out

def _liq_long(margin, Q, entry, px):  return margin + Q * (px - entry) <= MMR * Q * px
def _liq_short(margin, Q, entry, px): return margin + Q * (entry - px) <= MMR * Q * px

# ---------------- LL-1 ladder ----------------
def ladder(bars, fund, L, start_t, end_t=None, capital=10000.0, sym="BTCUSDT"):
    slip = slip_for(sym)
    idx = [i for i, b in enumerate(bars) if b["t"] >= start_t and (end_t is None or b["t"] <= end_t)]
    if not idx: return None
    i0 = idx[0]; b0 = bars[i0]
    entry = b0["o"] * (1 + slip); notional = L * capital; Q = notional / entry
    margin = capital - FEE * notional
    curve = []; liq = None; last_t = b0["t"] - 1
    for i in idx:
        b = bars[i]
        for ft, r in fund.between(last_t if i > i0 else b["t"], b["t"] + DAY - 1):
            margin -= r * Q * b["o"]
        last_t = b["t"] + DAY - 1
        if _liq_long(margin, Q, entry, b["l"]):
            liq = b["t"]; curve.append((b["t"], 0.0)); break
        eq = margin + Q * (b["c"] - entry) - (FEE + slip) * Q * b["c"]
        curve.append((b["t"], max(eq, 0.0)))
    liq_px = (Q * entry - margin) / (Q * (1 - MMR)) if Q else None
    return dict(curve=curve, liq_t=liq, entry=entry, liq_px_at_end=liq_px,
                liq_px_at_entry=(Q * entry - (capital - FEE * notional)) / (Q * (1 - MMR)))

# ---------------- LL-2 funding carry ----------------
def carry(bars, fund, L, start_t, end_t=None, capital=10000.0, sym="BTCUSDT"):
    slip = slip_for(sym)
    idx = [i for i, b in enumerate(bars) if b["t"] >= start_t and (end_t is None or b["t"] <= end_t)]
    if not idx: return None
    leg_cost = SPOT_FEE + FEE + 2 * slip
    def open_hedge(E, P):
        Q = E / (P * (1 + 1 / L)); E2 = E - leg_cost * Q * P
        Q = E2 / (P * (1 + 1 / L)); return Q, Q * P / L, P, leg_cost * Q * P
    i0 = idx[0]; P0 = bars[i0]["o"]
    Q, smargin, Pr, cost = open_hedge(capital, P0)
    fees = cost; funding_net = 0.0; liqs = []; rebal = 0; curve = []; last_t = bars[i0]["t"]
    for i in idx:
        b = bars[i]
        for ft, r in fund.between(last_t if i > i0 else b["t"], b["t"] + DAY - 1):
            smargin += r * Q * b["o"]; funding_net += r * Q * b["o"]
        last_t = b["t"] + DAY - 1
        if _liq_short(smargin, Q, Pr, b["h"]):
            liqs.append(b["t"])
            E = Q * b["c"]                      # spot kept, short margin forfeited
            Q, smargin, Pr, cost = open_hedge(E, b["c"]); fees += cost; rebal += 1
        elif abs(b["c"] / Pr - 1) > 1 / (2 * L):
            E = Q * b["c"] + smargin + Q * (Pr - b["c"])
            Qn = E / (b["c"] * (1 + 1 / L))
            cost = abs(Q - Qn) * b["c"] * leg_cost; E -= cost; fees += cost
            Q = E / (b["c"] * (1 + 1 / L)); smargin = Q * b["c"] / L; Pr = b["c"]; rebal += 1
        eq = Q * b["c"] + smargin + Q * (Pr - b["c"])
        curve.append((b["t"], eq))
    return dict(curve=curve, liq_ts=liqs, rebalances=rebal, fees=fees, funding_net=funding_net)

# ---------------- LL-3 breakout scalp ----------------
SCALP_SYMS = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT", "DOGEUSDT"]
def scalp(hbars, funds, L, start_t, end_t=None, capital=10000.0, margin_frac=0.10, stop=0.02, tp=0.06, max_bars=24):
    sig = {}; pos_of = {}
    for s in SCALP_SYMS:
        bs = hbars.get(s) or []; pos_of[s] = {b["t"]: i for i, b in enumerate(bs)}; ss = set()
        for i in range(24, len(bs)):
            prev = bs[i - 24:i]
            if bs[i]["t"] - prev[0]["t"] != 24 * HOUR: continue   # need 24 contiguous prior bars
            hh = max(p["h"] for p in prev); av = sum(p["v"] for p in prev) / 24
            if bs[i]["c"] > hh and av > 0 and bs[i]["v"] > 2 * av: ss.add(bs[i]["t"])
        sig[s] = ss
    funds = {s: {round(k / HOUR) * HOUR: v for k, v in (funds.get(s) or {}).items()} for s in SCALP_SYMS}
    times = sorted({b["t"] for s in SCALP_SYMS for b in (hbars.get(s) or []) if b["t"] >= start_t and (end_t is None or b["t"] <= end_t)})
    E = capital; pos = None; pending = None; trades = []; curve = {}; ruined = None
    for t in times:
        if ruined: break
        if pos is None and pending and pending[1] == t:
            s = pending[0]; i = pos_of[s].get(t)
            if i is not None:
                b = hbars[s][i]; sl = slip_for(s); m = margin_frac * E; entry = b["o"] * (1 + sl)
                Q = L * m / entry; fee = FEE * L * m; E -= m + fee
                pos = dict(sym=s, t=t, entry=entry, Q=Q, margin=m, held=0, fees=fee, funding=0.0, m0=m)
        pending = None; closed_now = False
        if pos:
            s = pos["sym"]; i = pos_of[s].get(t)
            if i is not None:
                b = hbars[s][i]; sl = slip_for(s); Q = pos["Q"]; en = pos["entry"]
                if t > pos["t"]:
                    r = funds[s].get(t)
                    if r is not None: pos["margin"] -= r * Q * b["o"]; pos["funding"] += r * Q * b["o"]
                pos["held"] += 1
                liq_px = (Q * en - pos["margin"]) / (Q * (1 - MMR)); stp = en * (1 - stop); tgt = en * (1 + tp)
                fill = None; how = None
                if t > pos["t"] and b["o"] <= stp: fill, how = b["o"] * (1 - sl), "stop-gap"
                elif b["l"] <= stp: fill, how = stp * (1 - sl), "stop"
                elif b["h"] >= tgt: fill, how = tgt * (1 - sl), "target"
                elif pos["held"] >= max_bars: fill, how = b["c"] * (1 - sl), "time"
                if fill is None and _liq_long(pos["margin"], Q, en, b["l"]): fill, how = liq_px, "liquidation"
                if how in ("stop", "stop-gap") and fill <= liq_px: how = "liquidation"
                if fill is not None:
                    if how == "liquidation": pnl = -pos["margin"]; back = 0.0
                    else:
                        fee = FEE * Q * fill; pnl = Q * (fill - en) - fee; back = pos["margin"] + pnl; pos["fees"] += fee
                    E += back
                    net = back - pos["m0"] - (FEE * L * pos["m0"])
                    trades.append(dict(sym=s, entry_t=pos["t"], exit_t=t, entry=round(en, 6), exit=round(fill, 6), how=how,
                                       margin=round(pos["m0"], 2), roi_margin=round(net / pos["m0"] * 100, 2), pnl=round(net, 2), bars=pos["held"]))
                    pos = None; closed_now = True
                    if E < 100: ruined = t
        mark = E + ((pos["margin"] + pos["Q"] * (hbars[pos["sym"]][pos_of[pos["sym"]][t]]["c"] - pos["entry"])) if pos and pos_of[pos["sym"]].get(t) is not None else (pos["margin"] if pos else 0))
        curve[(t // DAY) * DAY] = mark
        if pos is None and not closed_now and not ruined:
            for s in SCALP_SYMS:
                if t in sig[s]: pending = (s, t + HOUR); break
    return dict(curve=sorted(curve.items()), trades=trades, ruin_t=ruined, open=pos)

# ---------------- LL-4 leveraged dip ----------------
def dip(bars, fund, L, start_t, end_t=None, capital=10000.0, sym="BTCUSDT", margin_frac=0.25, stop=0.08, drop=0.10, max_days=30):
    sl = slip_for(sym); E = capital; pos = None; trades = []; curve = []; pending = None
    closes = [b["c"] for b in bars]
    for i, b in enumerate(bars):
        if end_t is not None and b["t"] > end_t: break
        if b["t"] >= start_t and pos is None and pending is not None:
            m = margin_frac * E; en = b["o"] * (1 + sl); Q = L * m / en; E -= m + FEE * L * m
            pos = dict(t=b["t"], entry=en, Q=Q, margin=m, m0=m, target=pending, days=0, funding=0.0)
        pending = None
        if pos:
            Q, en = pos["Q"], pos["entry"]
            for ft, r in fund.between(b["t"], b["t"] + DAY - 1) if b["t"] == pos["t"] else fund.between(b["t"] - 1, b["t"] + DAY - 1):
                pos["margin"] -= r * Q * b["o"]; pos["funding"] += r * Q * b["o"]
            pos["days"] += 1
            liq_px = (Q * en - pos["margin"]) / (Q * (1 - MMR)); stp = en * (1 - stop)
            fill = how = None
            if b["t"] > pos["t"] and b["o"] <= stp: fill, how = b["o"] * (1 - sl), "stop-gap"
            elif b["l"] <= stp: fill, how = stp * (1 - sl), "stop"
            elif b["c"] >= pos["target"]: fill, how = b["c"] * (1 - sl), "target"
            elif pos["days"] >= max_days: fill, how = b["c"] * (1 - sl), "time"
            if fill is None and _liq_long(pos["margin"], Q, en, b["l"]): fill, how = liq_px, "liquidation"
            if how in ("stop", "stop-gap") and fill <= liq_px: how = "liquidation"
            if fill is not None:
                back = 0.0 if how == "liquidation" else pos["margin"] + Q * (fill - en) - FEE * Q * fill
                E += back; net = back - pos["m0"] - FEE * L * pos["m0"]
                trades.append(dict(sym=sym, entry_t=pos["t"], exit_t=b["t"], entry=round(en, 2), exit=round(fill, 2), how=how,
                                   margin=round(pos["m0"], 2), roi_margin=round(net / pos["m0"] * 100, 2), pnl=round(net, 2), days=pos["days"]))
                pos = None
        if b["t"] >= start_t:
            curve.append((b["t"], E + ((pos["margin"] + pos["Q"] * (b["c"] - pos["entry"])) if pos else 0)))
        if pos is None and i >= 199 and b["t"] + DAY >= start_t:
            sma = sum(closes[i - 199:i + 1]) / 200; hh = max(x["h"] for x in bars[max(0, i - 19):i + 1])
            if b["c"] > sma and b["c"] <= (1 - drop) * hh: pending = hh
    return dict(curve=curve, trades=trades, open=pos)

# ---------------- metrics ----------------
def metrics(curve, capital=10000.0):
    if not curve: return {}
    eq = [v for _, v in curve]; n = len(eq)
    rets = []; prev = capital
    for v in eq:
        rets.append(v / prev - 1 if prev > 0 else 0.0); prev = v
        if v <= 0: break
    peak = capital; mdd = 0.0
    for v in eq:
        peak = max(peak, v); mdd = max(mdd, 1 - v / peak if peak > 0 else 0)
    days = (curve[-1][0] - curve[0][0]) / DAY + 1
    end = eq[-1]
    cagr = -1.0 if end <= 0 else (end / capital) ** (365 / days) - 1
    sd = st.pstdev(rets) if len(rets) > 1 else 0
    mu = st.fmean(rets) if rets else 0
    sr = mu / sd if sd > 0 else 0.0
    m3 = st.fmean([(r - mu) ** 3 for r in rets]) / sd ** 3 if sd > 0 else 0
    m4 = st.fmean([(r - mu) ** 4 for r in rets]) / sd ** 4 if sd > 0 else 3
    return dict(end=round(end, 2), total_return=round((end / capital - 1) * 100, 2), cagr=round(cagr * 100, 2), max_dd=round(mdd * 100, 2),
                sharpe=round(sr * math.sqrt(365), 3), sr_daily=sr, skew=m3, kurt=m4, T=len(rets), days=int(days))

def _phi(x): return 0.5 * (1 + math.erf(x / math.sqrt(2)))
def _inv_phi(p):
    lo, hi = -10.0, 10.0
    for _ in range(100):
        mid = (lo + hi) / 2
        if _phi(mid) < p: lo = mid
        else: hi = mid
    return (lo + hi) / 2
def deflated_sharpe(trials):
    """trials: list of metrics dicts (daily SR, skew, kurt, T). Returns (SR0_daily, [DSR prob])."""
    N = len(trials); srs = [t["sr_daily"] for t in trials]; V = st.pvariance(srs)
    g = 0.5772156649
    sr0 = math.sqrt(V) * ((1 - g) * _inv_phi(1 - 1 / N) + g * _inv_phi(1 - 1 / (N * math.e)))
    out = []
    for t in trials:
        sr = t["sr_daily"]; den = 1 - t["skew"] * sr + (t["kurt"] - 1) / 4 * sr ** 2
        out.append(_phi((sr - sr0) * math.sqrt(max(t["T"] - 1, 1)) / math.sqrt(den)) if den > 0 else 0.0)
    return sr0, out
