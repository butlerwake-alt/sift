#!/usr/bin/env python3
"""Regenerate SIFT data.js from the daily paper-test records on the box.

Descriptive text (rules, hypothesis, backtest, risk...) comes from template.json,
which is the text of the site's original data.js. Numbers come only from the
paper-test state/ledger files. Dated marks are appended to history.json and are
never rewritten. If a strategy's records can't be read, its previous values are
kept and it is marked stale. Paper only; reads files, never trades.
"""
import csv, glob, json, math, os, re, sys, datetime as dt
from zoneinfo import ZoneInfo

HERE = os.path.dirname(os.path.abspath(__file__))
W = "/workspace"
NY = ZoneInfo("America/New_York")
TODAY = dt.datetime.now(NY).date()
CAP = 10000.0
STALE_DAYS = 4

def money(v): return "${:,.2f}".format(v)
def pct(v):
    s = "+" if v > 0.00499 else ("−" if v < -0.00499 else "")
    return s + "{:.2f}%".format(abs(v))
def ret(v, base=CAP): return (v / base - 1) * 100
def d10(s): return str(s)[:10]
def label(iso):
    d = dt.date.fromisoformat(iso); return d.strftime("%b ") + str(d.day)
READ_FILES = set()
def rows(path):
    READ_FILES.add(path)
    with open(path, newline="") as f: return list(csv.DictReader(f))

# ---------- readers: each returns dict(series=..., fields=...) ----------
def equity_series(path, eq="equity", bench=None, bench_is_price=False):
    rs = rows(path)
    acct = [{"date": d10(r["date"]), "equity": round(float(r[eq]), 2)} for r in rs]
    b = None
    if bench:
        p0 = float(rs[0][bench])
        b = [{"date": d10(r["date"]),
              "equity": round(CAP * float(r[bench]) / p0 if bench_is_price else float(r[bench]), 2)} for r in rs]
    return acct, b

def ledger_counts(path, exit_event="EXIT"):
    rs = rows(path)
    ents = sum(1 for r in rs if r["event"] == "ENTRY")
    ex = [float(r["pnl"]) for r in rs if r["event"] == exit_event]
    return ents, ex

def closed_text(ex):
    if not ex: return "0 closed"
    w = sum(1 for p in ex if p > 0)
    return "{} closed ({} won, {} lost, {} total, win rate {:.0f}%)".format(
        len(ex), w, len(ex) - w, ("+" if sum(ex) >= 0 else "−") + money(abs(sum(ex))), 100 * w / len(ex))

def read_meanrev(folder, bench_name):
    acct, b = equity_series(f"{W}/{folder}/equity.csv", bench="btc_value")
    last = rows(f"{W}/{folder}/equity.csv")[-1]
    ents, ex = ledger_counts(f"{W}/{folder}/trades.csv")
    lat = acct[-1]["equity"]; bl = b[-1]["equity"]
    return dict(acct=acct, bench=b, latest=lat, change=pct(ret(lat)), asOf=acct[-1]["date"],
        forward="{} ({}). {} positions open, {}. {} {} ({}).".format(
            money(lat), pct(ret(lat)), int(float(last["open_positions"])), closed_text(ex), bench_name, money(bl), pct(ret(bl))))

def read_zscore(): return read_meanrev("zscore_crypto", "BTC buy-and-hold")
def read_bollinger(): return read_meanrev("bollinger_crypto", "BTC buy-and-hold")

def read_dipbuy():
    acct, b = equity_series(f"{W}/dipbuy_sp500/equity.csv", bench="spy_value")
    last = rows(f"{W}/dipbuy_sp500/equity.csv")[-1]
    ents, ex = ledger_counts(f"{W}/dipbuy_sp500/trades.csv")
    lat = acct[-1]["equity"]; bl = b[-1]["equity"]
    return dict(acct=acct, bench=b, latest=lat, change=pct(ret(lat)), asOf=acct[-1]["date"],
        forward="{} ({}) against SPY {} ({}). {} positions open, {}.".format(
            money(lat), pct(ret(lat)), money(bl), pct(ret(bl)), int(float(last["open_positions"])), closed_text(ex)))

def read_scalein():
    acct, b = equity_series(f"{W}/scalein_basket/equity.csv", bench="btc_hold")
    last = rows(f"{W}/scalein_basket/equity.csv")[-1]
    lat = acct[-1]["equity"]; cash = float(last["cash"])
    held = [k.replace("hold_", "").replace("-USD", "") for k, v in last.items() if k.startswith("hold_") and float(v or 0) > 0]
    cash_pct = 100 * cash / lat if lat else 0
    ch = "100% cash" if cash_pct > 99.95 else "{:.0f}% cash".format(cash_pct)
    return dict(acct=acct, bench=b, latest=lat, change=ch if abs(ret(lat)) < 0.005 else pct(ret(lat)) + " · " + ch, asOf=acct[-1]["date"],
        forward="{} ({}), {} through the {} close. {}Max drawdown {:.2f}%. BTC buy-and-hold {} ({}). Equal-weight basket hold {}. The forward test has not proven anything yet.".format(
            money(lat), pct(ret(lat)), ch, label(acct[-1]["date"]),
            ("Holding " + ", ".join(held) + ". ") if held else "",
            float(last["maxdd_pct"]), money(b[-1]["equity"]), pct(ret(b[-1]["equity"])), money(float(last["basket_hold"]))))

def social(tag, bench_name):
    acct, b = equity_series(f"{W}/social_paper/runs/{tag}/equity.csv", bench="benchmark", bench_is_price=True)
    st = json.load(open(f"{W}/social_paper/state/{tag}.json"))
    tp = f"{W}/social_paper/runs/{tag}/trades.csv"
    tr = rows(tp) if os.path.exists(tp) else []
    sells = sum(1 for r in tr if r["side"] == "SELL")
    lat = acct[-1]["equity"]
    held = [k for k, v in (st.get("holdings") or {}).items() if v]
    return acct, b, lat, held, len(tr), sells

def read_social(tag, bench_name, extra=""):
    acct, b, lat, held, ntr, sells = social(tag, bench_name)
    pos = ("holds " + ", ".join(held)) if held else "in cash"
    ch = pct(ret(lat)) if held or abs(ret(lat)) >= 0.005 else ("flat" if abs(ret(lat)) < 0.005 else "in cash")
    if not held and abs(ret(lat)) >= 0.005: ch = "in cash · " + pct(ret(lat))
    return dict(acct=acct, bench=b, latest=lat, change=ch, asOf=acct[-1]["date"],
        forward="{} ({}), {} as of the {} close. {} fills logged, {} sells. {} {} ({}).{}".format(
            money(lat), pct(ret(lat)), pos, label(acct[-1]["date"]), ntr, sells, bench_name,
            money(b[-1]["equity"]), pct(ret(b[-1]["equity"])), extra))

def read_ema(): return read_social("ema_1d", "BTC buy-and-hold")
def read_botwars(): return read_social("botwars_1d", "BTC buy-and-hold")
def read_halving(): return read_social("halving_500", "BTC buy-and-hold", " Next frozen buy date: Dec 14, 2026.")
def read_nasdaq(): return read_social("nasdaq_top5", "QQQ buy-and-hold")

def read_emavwap():
    B = f"{W}/ema_vwap_paper"
    st = json.load(open(f"{B}/state/forward.json"))
    fills = [json.loads(l) for l in open(f"{B}/state/fills.jsonl")] if os.path.exists(f"{B}/state/fills.jsonl") else []
    P = st["processed"]
    if not P: raise RuntimeError("no sessions processed yet")
    out = {}
    for m in ("primary", "variant"):
        eq = CAP; pts = [{"date": st["start"], "equity": CAP, "session": "open"}]
        pn = []
        for d in P:
            day = [f["event"][4] for f in fills if f["mode"] == m and f["session"] == d and f["event"][1] == "SELL"]
            pn += day; eq += sum(day)
            pts.append({"date": d, "equity": round(eq, 2), "session": "close"})
        out[m] = (pts, pn, round(sum(st["acct"][m].values()), 2))
    # 50/50 buy-and-hold from the first session's open, same math as report.py
    first = {}; closes = {}
    for s in ("SPY", "QQQ"):
        f = sorted(glob.glob(f"{B}/raw/{s}_5m_*.csv"))[-1]
        for r in rows(f):
            t = dt.datetime.fromisoformat(r["Datetime"]).astimezone(NY); day = t.date().isoformat()
            if day < P[0] or day > P[-1]: continue
            first.setdefault(s, float(r["Open"])); closes.setdefault(s, {})[day] = float(r["Close"])
    bpts = [{"date": st["start"], "equity": CAP, "session": "open"}]
    for d in P:
        if all(d in closes.get(s, {}) for s in ("SPY", "QQQ")):
            v = CAP * (1 + sum(closes[s][d] / first[s] - 1 for s in ("SPY", "QQQ")) / 2)
            bpts.append({"date": d, "equity": round(v, 2), "session": "close"})
    pp, ppn, peq = out["primary"]; vp, vpn, veq = out["variant"]
    def tstats(pn):
        if not pn: return "0 trades"
        return "{} trades, win rate {:.0f}%".format(len(pn), 100 * sum(1 for x in pn if x > 0) / len(pn))
    bl = bpts[-1]["equity"]
    return dict(acct=pp, extra=vp, bench=bpts, latest=peq, change="primary " + pct(ret(peq)) + " · variant " + pct(ret(veq)),
        asOf=P[-1], sessions=len(P),
        forward="{} session{} through {}: primary {} ({}, {}); variant {} ({}, {}); 50/50 SPY/QQQ buy-and-hold {} ({}). Each version is its own $10,000 account split across SPY and QQQ.".format(
            len(P), "" if len(P) == 1 else "s", label(P[-1]), money(peq), pct(ret(peq)), tstats(ppn),
            money(veq), pct(ret(veq)), tstats(vpn), money(bl), pct(ret(bl))))


# ---------- regime_paper (strategies 11-17 from the Nov 10, 2026 close; 18-22 from the Nov 11, 2026 close, #22 from the Nov 10 UTC crypto close) ----------
RP = f"{W}/regime_paper"
def read_regime_paper(tag, bench_name):
    acct, b = equity_series(f"{RP}/runs/{tag}/equity.csv", bench="benchmark", bench_is_price=True)
    last = rows(f"{RP}/runs/{tag}/equity.csv")[-1]
    st = json.load(open(f"{RP}/state/{tag}.json"))
    tr = rows(f"{RP}/runs/{tag}/trades.csv")
    sells = sum(1 for r in tr if r["side"] == "SELL")
    lat = acct[-1]["equity"]
    held = sorted(a.replace("-USD", "") for a, u in (st.get("holdings") or {}).items() if u)
    queued = sorted(a for a, w in (st.get("pending_target") or {}).items() if w)
    pos = ("holds " + ", ".join(held)) if held else "100% cash"
    if not tr and len(acct) == 1:
        ch = "forward start"
        q = ("First buys queued for the next close: " + ", ".join(queued) + ".") if queued else "No buy signal at the start; waiting in cash."
        fwd = "{} paper, opened at the {} close. {} Regime at the start: {}.".format(money(lat), label(acct[-1]["date"]), q, last.get("regime") or "n/a")
    else:
        ch = pct(ret(lat)) if held or abs(ret(lat)) >= 0.005 else "100% cash"
        fwd = "{} ({}), {} as of the {} close. {} fills logged, {} sells. {} {} ({}). Regime that day: {}.".format(
            money(lat), pct(ret(lat)), pos, label(acct[-1]["date"]), len(tr), sells, bench_name,
            money(b[-1]["equity"]), pct(ret(b[-1]["equity"])), last.get("regime") or "n/a")
    return dict(acct=acct, bench=b, latest=lat, change=ch, asOf=acct[-1]["date"], forward=fwd)

def read_regime():
    try: return json.load(open(f"{RP}/state/regime.json"))
    except Exception: return None

RP_TAGS = {11: ("s11_breakout", "SPY buy-and-hold"), 12: ("s12_squeeze", "SPY buy-and-hold"), 13: ("s13_btc200", "BTC buy-and-hold"),
           14: ("s14_leader_pb", "SPY buy-and-hold"), 15: ("s15_crypto_brk", "BTC buy-and-hold"), 16: ("s16_crypto_mom3", "BTC buy-and-hold"),
           17: ("s17_rotator", "SPY buy-and-hold"),
           18: ("s18_tqqq_trend", "QQQ buy-and-hold"), 19: ("s19_soxl_trend", "SOXX buy-and-hold"), 20: ("s20_resid_mom", "SPY buy-and-hold"),
           21: ("s21_ibs_tqqq", "QQQ buy-and-hold"), 22: ("s22_crypto_vt", "BTC buy-and-hold"),
           23: ("s23_crypto_burst", "BTC buy-and-hold"), 24: ("s24_crypto_hi365", "BTC buy-and-hold"), 25: ("s25_crypto_squeeze", "BTC buy-and-hold"),
           26: ("s26_crypto_weekly", "BTC buy-and-hold")}

READERS = {1: read_scalein, 2: read_zscore, 3: read_bollinger, 4: read_ema, 5: read_botwars,
           6: read_halving, 8: read_dipbuy, 9: read_nasdaq, 10: read_emavwap}  # 7 = SEASONS, planned
for _n, (_tag, _bn) in RP_TAGS.items():
    READERS[_n] = (lambda t=_tag, b=_bn: read_regime_paper(t, b))

# ---------- history (append-only) ----------
def key(p): return p["date"] + "|" + p.get("session", "")
def merge(hist, series):
    have = {key(p) for p in hist}
    for p in series:
        if key(p) not in have: hist.append(dict(p)); have.add(key(p))
    hist.sort(key=lambda p: (p["date"], p.get("session") == "close"))
    return hist

# ---------- "Last updated" stamp + Updates log (updates.json, newest first, one auto entry per data day) ----------
UPDATES_CAP = 60
def _fmt_et(t):
    return t.strftime("%b ") + str(t.day) + t.strftime(", %Y, ") + (t.strftime("%I:%M %p").lstrip("0")) + " ET"

def _fingerprint(strategies, reg):
    import hashlib
    key = [(s["n"], (s.get("points") or [{}])[-1].get("date"), (s.get("points") or [{}])[-1].get("equity"), len(s.get("points") or [])) for s in strategies]
    key.append(((reg or {}).get("stock", {}).get("regime"), (reg or {}).get("crypto", {}).get("regime")))
    return hashlib.sha256(json.dumps(key, default=str).encode()).hexdigest()[:16]

def _data_run_time():
    """Newest modification time of the paper-test record files this build read (= when the engines last wrote data)."""
    ts = [os.path.getmtime(f) for f in READ_FILES if os.path.exists(f)]
    t = dt.datetime.fromtimestamp(max(ts), NY) if ts else dt.datetime.now(NY)
    return min(t, dt.datetime.now(NY))

def _day_entry(day, strategies, reg, when):
    """Auto summary for one data day: every strategy's buys/sells or a 'no signal: <reason>' line (from the
    engines' own ledgers, tools/daily_activity.py), biggest movers since the previous mark, regime."""
    items = []
    byn = {s["n"]: s for s in strategies}
    try:
        sys.path.insert(0, f"{HERE}/tools")
        import daily_activity
        names = {n: s["name"] for n, s in byn.items() if not s.get("planned")}
        items += daily_activity.all_lines(day, names, RP_TAGS)
    except Exception as e:   # fall back to regime-engine trades only; never block the build
        print("daily activity ERROR:", type(e).__name__, e)
        for n, (tag, _b) in sorted(RP_TAGS.items()):
            tp = f"{RP}/runs/{tag}/trades.csv"
            if not os.path.exists(tp): continue
            tr = [r for r in rows(tp) if r["date"] == day]
            if not tr: continue
            buys = sorted({r["asset"] for r in tr if r["side"] == "BUY"}); sells = sorted({r["asset"] for r in tr if r["side"] == "SELL"})
            bits = (["bought " + ", ".join(buys)] if buys else []) + (["sold " + ", ".join(sells)] if sells else [])
            items.append("#{} {}: {}.".format(n, byn[n]["name"] if n in byn else tag, "; ".join(bits)))
    moves = []
    for s in strategies:
        pts = s.get("points") or []
        if s.get("planned") or len(pts) < 2 or pts[-1]["date"] != day: continue
        prev = next((p for p in reversed(pts[:-1]) if p["date"] < day), None)
        if prev and prev["equity"]:
            moves.append(((pts[-1]["equity"] / prev["equity"] - 1) * 100, s))
    moves = [m for m in moves if abs(m[0]) >= 0.005]
    if moves:
        moves.sort(key=lambda m: m[0])
        up = [m for m in reversed(moves) if m[0] > 0][:3]; dn = [m for m in moves if m[0] < 0][:3]
        if up: items.append("Biggest gains since the previous mark: " + "; ".join("#{} {} {}".format(s["n"], s["name"], pct(v)) for v, s in up) + ".")
        if dn: items.append("Biggest drops: " + "; ".join("#{} {} {}".format(s["n"], s["name"], pct(v)) for v, s in dn) + ".")
    if not items: items.append("New daily marks recorded; no trades and no strategy moved more than 0.01%.")
    if reg:
        items.append("Market regime: stocks (SPY) {}, crypto (BTC) {}.".format(reg.get("stock", {}).get("regime", "n/a").replace("_", " "), reg.get("crypto", {}).get("regime", "n/a").replace("_", " ")))
    d = dt.date.fromisoformat(day)
    return {"date": day, "kind": "daily", "title": "Daily update · " + d.strftime("%a %b ") + str(d.day), "updatedET": _fmt_et(when), "items": items}

def update_log(strategies, reg, data_day):
    up = f"{HERE}/updates.json"
    U = json.load(open(up)) if os.path.exists(up) else {"meta": {}, "entries": []}
    fp = _fingerprint(strategies, reg); meta = U.setdefault("meta", {})
    if fp != meta.get("fingerprint") or not meta.get("lastUpdatedISO"):
        when = _data_run_time()
        meta.update(fingerprint=fp, lastUpdatedISO=when.isoformat(timespec="seconds"), lastUpdatedET=_fmt_et(when), dataDay=data_day)
        ent = _day_entry(data_day, strategies, reg, when)
        E = [e for e in U["entries"] if not (e.get("kind") == "daily" and e.get("date") == data_day)]   # one auto entry per data day (upsert)
        E.append(ent)
        E.sort(key=lambda e: (e["date"], e.get("kind") != "daily"), reverse=True)
        U["entries"] = E[:UPDATES_CAP]
        tmp = up + ".tmp"; json.dump(U, open(tmp, "w"), indent=1, ensure_ascii=False); os.replace(tmp, up)
    else:
        # marks unchanged, but a late ledger write (fills, queued orders) can still change the day's activity:
        # always refresh the current data day's auto entry
        cur = next((e for e in U["entries"] if e.get("kind") == "daily" and e.get("date") == data_day), None)
        if cur is not None:
            when = _data_run_time()
            ent = _day_entry(data_day, strategies, reg, when)
            if ent["items"] != cur.get("items"):
                cur["items"] = ent["items"]; cur["updatedET"] = ent["updatedET"]
                tmp = up + ".tmp"; json.dump(U, open(tmp, "w"), indent=1, ensure_ascii=False); os.replace(tmp, up)
    return U

def main():
    tpl = json.load(open(f"{HERE}/template.json"))
    hp = f"{HERE}/history.json"
    H = json.load(open(hp)) if os.path.exists(hp) else {"note": "Append-only daily marks from the paper-test records. Existing marks are never rewritten.", "series": {}, "last": {}}
    report = {}
    strategies = []
    for s in tpl["strategies"]:
        s = json.loads(json.dumps(s)); n = s["n"]; sid = str(n)
        if s.get("planned"):
            strategies.append(s); report[n] = "planned"; continue
        try:
            r = READERS[n]()
            ser = H["series"].setdefault(sid, {})
            s["points"] = merge(ser.setdefault("acct", []), r["acct"])
            if r.get("extra") is not None: s["extra"]["points"] = merge(ser.setdefault("extra", []), r["extra"])
            if r.get("bench") is not None:
                bp = merge(ser.setdefault("bench", []), r["bench"])
                bname = (s.get("benchmark") or {}).get("name") or ("QQQ buy-and-hold" if n == 9 else "BTC buy-and-hold")
                if n == 10: bname = "50/50 SPY/QQQ buy-and-hold"
                if n in RP_TAGS: bname = RP_TAGS[n][1]
                bcolor = (s.get("benchmark") or {}).get("color") or ("#f0c53a" if s["color"] != "#f0c53a" else "#3c7dff")
                s["benchmark"] = {"name": bname, "color": bcolor, "points": bp}
            s["start"] = s["points"][0]["date"]
            s["latest"] = r["latest"]; s["change"] = r["change"]; s["forward"] = r["forward"]
            s["asOf"] = r["asOf"]
            age = (TODAY - dt.date.fromisoformat(r["asOf"])).days
            s["asOfLabel"] = "mark of " + label(r["asOf"]) + (" · stale ({} days old)".format(age) if age > STALE_DAYS else "")
            s["stale"] = age > STALE_DAYS
            if n == 10:
                s.pop("scale", None); s.pop("sleeveNote", None)
                s["lineName"] = "Primary account"
                s["tag"] = "Day {}".format(r["sessions"]) if r["sessions"] < 20 else "Forward paper"
                s["asOfLabel"] = "session {} · {}".format(r["sessions"], label(r["asOf"]))
            H["last"][sid] = s
            report[n] = "live" + (" (stale)" if s["stale"] else "")
        except Exception as e:
            prev = H["last"].get(sid)
            if prev:
                s = json.loads(json.dumps(prev))
                s["points"] = H["series"].get(sid, {}).get("acct", s["points"])
            if not s.get("points"):
                s["points"] = [{"date": s.get("start") or TODAY.isoformat(), "equity": CAP}]
            if s.get("latest") is None: s["latest"] = s["points"][-1]["equity"]
            s["stale"] = True
            s["asOfLabel"] = (s.get("asOfLabel") or "") + " · stale: records unreadable"
            s["tag"] = "Stale"
            report[n] = "STALE ({}: {})".format(type(e).__name__, e)
        strategies.append(s)

    # 'why' (the original backtest that led to the pick) is REQUIRED for every strategy and always comes from template.json,
    # so it survives regeneration and the stale-record fallback. See README.md.
    # 'display_name' is the short public label; also always from template.json (same survival rule).
    # 'family' is the factsheet badge (Stock / Bot / Memecoin Bot); always from template.json.
    why = {x["n"]: x.get("why") for x in tpl["strategies"]}
    display_names = {x["n"]: x.get("display_name") for x in tpl["strategies"]}
    families = {x["n"]: x.get("family") for x in tpl["strategies"]}
    backtest_text = {x["n"]: x.get("backtest") for x in tpl["strategies"]}
    for s in strategies:
        s["why"] = why.get(s["n"])
        if not (isinstance(s["why"], dict) and s["why"].get("text")):
            raise SystemExit("template.json strategy {} is missing the required 'why' field".format(s["n"]))
        s["display_name"] = display_names.get(s["n"])
        if not (isinstance(s["display_name"], str) and s["display_name"].strip()):
            raise SystemExit("template.json strategy {} is missing the required 'display_name' field".format(s["n"]))
        fam = families.get(s["n"])
        if fam not in ("Stock Strategy", "Bot Strategy", "Memecoin Bot Strategy"):
            raise SystemExit("template.json strategy {} is missing a valid 'family' field".format(s["n"]))
        s["family"] = fam
        if backtest_text.get(s["n"]) is not None:
            s["backtest"] = backtest_text[s["n"]]

    # ---------- ranking: best to worst by forward return since each strategy's own start; recomputed every build ----------
    data_day_r = max(s["asOf"] for s in strategies if s.get("asOf"))
    rp = f"{HERE}/ranks.json"
    RK = json.load(open(rp)) if os.path.exists(rp) else {"note": "Daily rank snapshot per data day (last 60 days). Used for the up/down arrows.", "byDay": {}}
    live = [s for s in strategies if not s.get("planned") and s.get("latest") is not None]
    for s in live:
        s["fwdPct"] = round((s["latest"] / CAP - 1) * 100, 4)
        s["marks"] = len({p["date"] for p in s.get("points") or []})
        d0, d1 = dt.date.fromisoformat(s["start"]), dt.date.fromisoformat(s["asOf"])
        s["daysLive"] = (d1 - d0).days            # same count as the leaderboard's "Days live" column
        s["isNew"] = s["daysLive"] < 5           # fewer than ~5 days live (crypto trades daily; stocks about 5 sessions a week)
    live.sort(key=lambda s: (-s["fwdPct"], s["n"]))
    prev_days = sorted(d for d in RK["byDay"] if d < data_day_r)
    prev = RK["byDay"][prev_days[-1]] if prev_days else {}
    for i, s in enumerate(live, 1):
        s["rank"] = i; pr = prev.get(str(s["n"]))
        s["prevRank"] = pr; s["rankMove"] = (pr - i) if pr else None
    for s in strategies:
        if s.get("planned"): s["rank"] = None; s["prevRank"] = None; s["rankMove"] = None
    RK["byDay"][data_day_r] = {str(s["n"]): s["rank"] for s in live}
    RK["byDay"] = {d: RK["byDay"][d] for d in sorted(RK["byDay"])[-60:]}
    RK["prevDay"] = prev_days[-1] if prev_days else None
    json.dump(RK, open(rp + ".tmp", "w"), indent=1); os.replace(rp + ".tmp", rp)
    strategies = live + [s for s in strategies if s not in live]   # board order = rank; planned/inactive last

    vals = []
    for s in strategies:
        for k in ("points",): vals += [p["equity"] for p in s.get(k, [])]
        if s.get("extra"): vals += [p["equity"] for p in s["extra"]["points"]]
        if s.get("benchmark") and s["benchmark"].get("points"): vals += [p["equity"] for p in s["benchmark"]["points"]]
    lo = min(vals + [CAP]); hi = max(vals + [CAP])
    mmin = int(math.floor((lo - 150) / 200.0) * 200); mmax = int(math.ceil((hi + 150) / 200.0) * 200)

    asof = max(s["asOf"] for s in strategies if s.get("asOf"))
    d = dt.date.fromisoformat(asof); asof_txt = d.strftime("%B ") + str(d.day) + d.strftime(", %Y")
    built = dt.datetime.now(NY).strftime("%Y-%m-%d %H:%M %Z")
    SIFT = {"asOf": asof_txt, "builtAt": built,
            "source": "Daily paper-test records (state and ledger files of each paper engine)",
            "capital": CAP, "moneyMin": mmin, "moneyMax": mmax, "rankPrevDay": RK.get("prevDay"), "strategies": strategies}
    reg = read_regime()
    if reg: SIFT["regime"] = reg
    data_day = max(s["asOf"] for s in strategies if s.get("asOf"))
    try:
        U = update_log(strategies, reg, data_day)
    except Exception as e:   # the log must never block the data update
        print("updates log ERROR:", type(e).__name__, e)
        U = json.load(open(f"{HERE}/updates.json")) if os.path.exists(f"{HERE}/updates.json") else {"meta": {}, "entries": []}
        if not U["meta"].get("lastUpdatedISO"):
            w = _data_run_time(); U["meta"].update(lastUpdatedISO=w.isoformat(timespec="seconds"), lastUpdatedET=_fmt_et(w))
    SIFT["lastUpdatedISO"] = U["meta"]["lastUpdatedISO"]; SIFT["lastUpdatedET"] = U["meta"]["lastUpdatedET"]
    SIFT["nextUpdate"] = "Daily after the market close (about 8:30 PM ET)"
    SIFT["updates"] = U["entries"]
    js = ("/* Generated by build_data.py at {} from the daily paper-test records.\n"
          "   Do not edit by hand. Marks accumulate in history.json and are never rewritten. Paper only. */\n"
          "const SIFT = {};\n").format(built, json.dumps(SIFT, indent=1, ensure_ascii=False))
    tmp = f"{HERE}/data.js.tmp"; open(tmp, "w").write(js); os.replace(tmp, f"{HERE}/data.js")
    json.dump(H, open(f"{HERE}/history.json.tmp", "w"), indent=1); os.replace(f"{HERE}/history.json.tmp", hp)

    # keep the page header/footer dates in step with the data
    ip = f"{HERE}/index.html"; html = open(ip).read()
    html = re.sub(r'(<p class="eyebrow">Paper research · )[^<]*(</p>)', r"\g<1>" + asof_txt + r"\g<2>", html)
    html = re.sub(r"Source: [^<]*</footer>", "Source: daily paper-test records, latest mark " + asof_txt + ", built " + built + ".</footer>", html)
    open(ip, "w").write(html)
    stamp = "Last updated: " + U["meta"]["lastUpdatedET"]
    for page in ("index.html", "strategy.html", "updates.html"):
        pp = f"{HERE}/{page}"
        if not os.path.exists(pp): continue
        h = open(pp).read()
        h2 = re.sub(r'(<b id="stamp-when">)[^<]*(</b>)', r"\g<1>" + stamp + r"\g<2>", h)
        if h2 != h: open(pp, "w").write(h2)
    for n in sorted(report): print("{:>2} {}".format(n, report[n]))
    print("asOf", asof_txt, "range", mmin, mmax, "| last updated", U["meta"]["lastUpdatedET"], "| updates", len(U["entries"]))

if __name__ == "__main__":
    main()
