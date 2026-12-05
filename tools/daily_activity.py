#!/usr/bin/env python3
"""Per-day activity lines for every SIFT paper strategy, built only from the engines' own ledgers and
state files. Paper only; read-only.

For one data day, each strategy gets one line:
  "#12 Large-cap squeeze breakout: bought HON, META; sold WELL."
  "#14 Leader pullback + regime gate: no signal: stock regime range, in cash."
  "S-NEW-3 Asset-Class Trio: no trade; holds TLT, LQD, VNQ."
Buy/sell lines use the "#N Name: bought A; sold B." shape that lab.js already parses.
"""
from __future__ import annotations

import csv
import glob
import json
import os
import re

W = "/workspace"
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _rows(path):
    if not os.path.exists(path):
        return []
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


def _json(path, default=None):
    try:
        with open(path) as f:
            return json.load(f)
    except Exception:  # noqa: BLE001
        return default


def _names(xs):
    return ", ".join(sorted({str(x).replace("-USD", "") for x in xs if x}))


def _trade_bits(buys, sells, extra=None):
    bits = []
    if buys:
        bits.append("bought " + _names(buys))
    if sells:
        bits.append("sold " + _names(sells))
    if extra:
        bits.append(extra)
    return "; ".join(bits)


def _run_md(folder, day):
    """The JSON summary block of an engine's runs/<day>.md, or {}."""
    p = f"{folder}/runs/{day}.md"
    if not os.path.exists(p):
        return {}
    txt = open(p).read()
    m = re.search(r"\n(\{.*?\n\})\n", txt, re.S)
    try:
        return json.loads(m.group(1)) if m else {}
    except Exception:  # noqa: BLE001
        return {}


def _latest_date(dates):
    ds = [d for d in dates if d]
    return max(ds) if ds else None


def _behind(label, latest, day):
    return f"{label}: no new mark yet for {day} (data through {latest})."


# ------------------------------------------------------------------ desk engines (#1-#26) ----
def line_meanrev(n, name, folder, day, kind):
    eq = _rows(f"{W}/{folder}/equity.csv")
    latest = _latest_date([r["date"] for r in eq])
    tag = f"#{n} {name}"
    tr = [r for r in _rows(f"{W}/{folder}/trades.csv") if r["date"] == day]
    buys = [r["coin"] for r in tr if r["event"] == "ENTRY"]
    sells = [r["coin"] for r in tr if r["event"] in ("EXIT", "STOP")]
    if buys or sells:
        return f"{tag}: {_trade_bits(buys, sells)}."
    if latest and latest < day:
        return _behind(tag, latest, day)
    pos = [r["coin"] for r in _rows(f"{W}/{folder}/positions.csv")]
    held = f"holding {_names(pos)}" if pos else "in cash"
    sig = [r["coin"] for r in tr if r["event"] == "SIGNAL"]
    if sig:
        return f"{tag}: signal on {_names(sig)} (fills at the next run's price); {held}."
    if kind == "z":
        lz = (_run_md(f"{W}/{folder}", day) or {}).get("last_z") or {}
        if lz:
            c, z = min(lz.items(), key=lambda kv: kv[1])
            return f"{tag}: no signal: no coin crossed below z −1 (lowest {c} z {z:.2f}); {held}."
        return f"{tag}: no signal: no coin crossed below z −1; {held}."
    return f"{tag}: no signal: no coin closed back inside from below its lower band; {held}."


def line_dipbuy(n, name, day):
    F = f"{W}/dipbuy_sp500"
    tag = f"#{n} {name}"
    latest = _latest_date([r["date"] for r in _rows(f"{F}/equity.csv")])
    tr = [r for r in _rows(f"{F}/trades.csv") if r["date"] == day]
    buys = [r["ticker"] for r in tr if r["event"] == "ENTRY"]
    sells = [r["ticker"] for r in tr if r["event"] == "EXIT"]
    md = _run_md(F, day)
    q = []
    if md.get("pending_entries"):
        q.append("entry queued for next open: " + _names(md["pending_entries"]))
    if md.get("pending_exits"):
        q.append("exit queued for next open: " + _names(md["pending_exits"]))
    extra = "; ".join(q) or None
    if buys or sells:
        return f"{tag}: {_trade_bits(buys, sells, extra)}."
    if latest and latest < day:
        return _behind(tag, latest, day)
    if extra:
        return f"{tag}: no fill today; {extra}."
    return f"{tag}: no signal: no S&P 500 stock closed 20%+ below its 25-day average with a free slot; {md.get('open', '?')} positions open."


def line_social(n, name, tag_, day, is_stock):
    F = f"{W}/social_paper"
    tag = f"#{n} {name}"
    eq = _rows(f"{F}/runs/{tag_}/equity.csv")
    latest = _latest_date([r["date"][:10] for r in eq])
    tr = [r for r in _rows(f"{F}/runs/{tag_}/trades.csv") if r["date"][:10] == day]
    buys = [r["asset"] for r in tr if r["side"] == "BUY"]
    sells = [r["asset"] for r in tr if r["side"] == "SELL"]
    if buys or sells:
        return f"{tag}: {_trade_bits(buys, sells)}."
    if latest and latest < day:
        return _behind(tag, latest, day)
    st = _json(f"{F}/state/{tag_}.json", {}) or {}
    held = [k for k, v in (st.get("holdings") or {}).items() if v]
    if held:
        return f"{tag}: no trade; holds {_names(held)} (targets unchanged)."
    return f"{tag}: no signal: entry rule not triggered, in cash."


def line_emavwap(n, name, day):
    B = f"{W}/ema_vwap_paper"
    tag = f"#{n} {name}"
    st = _json(f"{B}/state/forward.json", {}) or {}
    P = st.get("processed") or []
    fills = []
    if os.path.exists(f"{B}/state/fills.jsonl"):
        for l in open(f"{B}/state/fills.jsonl"):
            try:
                fills.append(json.loads(l))
            except Exception:  # noqa: BLE001
                pass
    if day not in P:
        if P and P[-1] < day:
            return _behind(tag, P[-1], day)
        return f"{tag}: no session on {day}."
    out = {}
    for m in ("primary", "variant"):
        ev = [f for f in fills if f.get("mode") == m and f.get("session") == day]
        b = [f["sym"] for f in ev if f["event"][1] == "BUY"]
        s = [f["sym"] for f in ev if f["event"][1] == "SELL"]
        pnl = sum(f["event"][4] for f in ev if f["event"][1] == "SELL")
        out[m] = (b, s, pnl)
    b, s, pnl = out["primary"]
    vb, vs, vp = out["variant"]
    if not b and not s:
        return f"{tag}: no signal: no 9 EMA / VWAP entry on SPY or QQQ (variant: {len(vb)} buys, {len(vs)} sells)."
    return (f"{tag}: {_trade_bits(b, s)}; primary book {len(b)} buys / {len(s)} sells, day P&L {pnl:+.2f}; "
            f"variant book {len(vb)} buys / {len(vs)} sells, day P&L {vp:+.2f}.")


def line_regime(n, name, tag_, day):
    RP = f"{W}/regime_paper"
    tag = f"#{n} {name}"
    eq = _rows(f"{RP}/runs/{tag_}/equity.csv")
    latest = _latest_date([r["date"] for r in eq])
    tr = [r for r in _rows(f"{RP}/runs/{tag_}/trades.csv") if r["date"] == day]
    buys = [r["asset"] for r in tr if r["side"] == "BUY"]
    sells = [r["asset"] for r in tr if r["side"] == "SELL"]
    st = _json(f"{RP}/state/{tag_}.json", {}) or {}
    held = {a for a, u in (st.get("holdings") or {}).items() if u}
    tgt = {a for a, w in (st.get("pending_target") or {}).items() if w}
    q = []
    if tgt - held:
        q.append("queued for next close: buy " + _names(tgt - held))
    if held - tgt:
        q.append(("" if q else "queued for next close: ") + "sell " + _names(held - tgt))
    extra = ", ".join(q) or None
    if buys or sells:
        return f"{tag}: {_trade_bits(buys, sells, extra)}."
    if latest and latest < day:
        return _behind(tag, latest, day)
    row = next((r for r in reversed(eq) if r["date"] == day), {})
    regime = (row.get("regime") or "n/a").replace("_", " ")
    market = "crypto" if st.get("kind") == "crypto" else "stock"
    if extra:
        return f"{tag}: no fill today; {extra}."
    if held:
        return f"{tag}: no trade; holds {_names(held)} (targets unchanged, {market} regime {regime})."
    return f"{tag}: no signal: {market} regime {regime}, entry rule not met, in cash."


# ------------------------------------------------------------- S-NEW / B-NEW ledgers ----
def _holdings(st):
    """Assets held according to a forward state.json (several engine layouts)."""
    held = set()
    for k in ("holdings", "positions", "haa_shares", "perm_shares"):
        v = st.get(k)
        if isinstance(v, dict):
            held |= {a for a, q in v.items() if _pos(q)}
    for k, a in (("btc", "BTC"), ("eth", "ETH"), ("btc_units", "BTC"), ("spot_units", "BTC")):
        if _pos(st.get(k)):
            held.add(a)
    if _pos(st.get("units")) and st.get("asset"):
        held.add(st["asset"])
    if _pos(st.get("shares")) and st.get("symbol"):
        held.add(st["symbol"])
    if _pos(st.get("short_btc")):
        held.add("BTC short")
    return sorted(h.replace("-USD", "") for h in held if str(h).upper() != "CASH")


def _pos(v):
    try:
        return float(v) > 1e-12
    except (TypeError, ValueError):
        return False


def _reason_bits(dec):
    dec = dec or {}
    bits = []
    if dec.get("williams_r") is not None:
        bits.append(f"Williams %R(2) {float(dec['williams_r']):.1f}, no dip")
    if dec.get("action") == "hold_inside_band":
        bits.append(f"BTC weight {float(dec.get('btc_weight', 0))*100:.1f}% inside the 40–60% band")
    if dec.get("cash_weight") is not None and float(dec["cash_weight"]) > 0:
        bits.append(f"{float(dec['cash_weight'])*100:.0f}% cash")
    return bits


def line_new(sid, name, folder, day):
    tag = f"{sid} {name}"
    st = _json(f"{folder}/forward/state.json", {}) or {}
    eq = _rows(f"{folder}/forward/equity.csv")
    latest = _latest_date([r["date"][:10] for r in eq]) or st.get("as_of")
    tr = [r for r in _rows(f"{folder}/forward/trades.csv") if (r.get("timestamp") or "")[:10] == day]
    buy_sides = {"BUY", "BUY_SPOT"}
    sell_sides = {"SELL", "SELL_SPOT"}
    buys = [r["symbol"] for r in tr if r["side"].upper() in buy_sides]
    sells = [r["symbol"] for r in tr if r["side"].upper() in sell_sides]
    other = sorted({f"{r['side'].lower().replace('_', ' ')} {r['symbol']}" for r in tr if r["side"].upper() not in buy_sides | sell_sides})
    if buys or sells or other:
        return f"{tag}: {_trade_bits(buys, sells, ', '.join(other) or None)}."
    if latest and latest < day:
        return _behind(tag, latest, day)
    dec = st.get("last_decision") or st.get("latest_decision") or {}
    if sid == "B-NEW-7":
        hrs = [r for r in _rows(f"{folder}/forward/hourly.csv") if r["bar_close_utc"][:10] == day]
        if not hrs:
            return f"{tag}: no hourly bars recorded for {day}."
        bmax = max(float(r["b"]) for r in hrs if r.get("b") not in (None, ""))
        if any(r.get("kill") in ("1", "True", "true") for r in hrs):
            return f"{tag}: no signal: kill switch on (price broke the 24h range top by 2%)."
        if float(st.get("short_btc") or 0) > 0:
            return f"{tag}: no trade; short {float(st['short_btc']):.4f} BTC held (highest range position {bmax:.2f})."
        return f"{tag}: no signal: no bounce to the range top (highest range position {bmax:.2f}; adds start above 0.80), in cash."
    hold, bits = _holdings(st), _reason_bits(dec)
    if hold:
        return f"{tag}: no trade; holds {_names(hold)}" + (f" ({'; '.join(bits)})" if bits else "") + "."
    sig = st.get("last_signal") or ""
    why = "; ".join(bits) if bits else ("rule not triggered" if sig in ("cash", "", None) else str(sig))
    return f"{tag}: no signal: {why}, in cash."


def new_experiment_lines(day):
    out = []
    for d in ("new_2026_11", "new_2026_12"):
        for folder in sorted(sorted(glob.glob(f"{HERE}/paper_tests/{d}/[SB]-NEW-*") + glob.glob(f"{HERE}/paper_tests/{d}/AD-[0-9]*") + glob.glob(f"{HERE}/paper_tests/{d}/MS-[XR][0-9]*"))):
            meta = _json(f"{folder}/META.json", {}) or {}
            sid = meta.get("id") or os.path.basename(folder)
            out.append((sid, line_new(sid, meta.get("display_name") or meta.get("name") or sid, folder, day)))
    order = lambda s: (s[0].split("-")[0], int("".join(c for c in s[0].split("-")[-1] if c.isdigit()) or 0), s[0])  # noqa: E731
    return [l for _, l in sorted(out, key=order)]


def copy_bot_lines(day):
    doc = _json(f"{HERE}/data/follow_money_bots.json", {}) or {}
    out = []
    for b in doc.get("bots") or []:
        tag = f"{b.get('id')} {b.get('display_name') or b.get('name')}"
        fills = [f for f in b.get("fills") or [] if str(f.get("timestamp") or f.get("date") or "")[:10] == day]
        buys = [f["symbol"] for f in fills if str(f.get("side")).lower() == "buy"]
        sells = [f["symbol"] for f in fills if str(f.get("side")).lower() == "sell"]
        if buys or sells:
            out.append(f"{tag}: {_trade_bits(buys, sells)}.")
            continue
        if (b.get("as_of") or "") < day:
            out.append(_behind(tag, b.get("as_of"), day))
            continue
        pos = (b.get("latest_decision") or {}).get("positions") or {}
        if pos:
            out.append(f"{tag}: no trade; holds {_names(pos)} (no new qualifying disclosure).")
        else:
            out.append(f"{tag}: no signal: no new qualifying disclosure from the top-5 list, in cash.")
    return out


def desk_lines(day, names, rp_tags):
    """names: {n: display name}; rp_tags: {n: (tag, bench)} for regime_paper strategies."""
    out = []
    for n in sorted(names):
        name = names[n]
        try:
            if n == 1:
                continue  # test window ended Nov 25, 2026
            if n == 2:
                out.append(line_meanrev(n, name, "zscore_crypto", day, "z"))
            elif n == 3:
                out.append(line_meanrev(n, name, "bollinger_crypto", day, "bb"))
            elif n in (4, 5, 6, 9):
                tag = {4: "ema_1d", 5: "botwars_1d", 6: "halving_500", 9: "nasdaq_top5"}[n]
                out.append(line_social(n, name, tag, day, n == 9))
            elif n == 8:
                out.append(line_dipbuy(n, name, day))
            elif n == 10:
                out.append(line_emavwap(n, name, day))
            elif n in rp_tags:
                out.append(line_regime(n, name, rp_tags[n][0], day))
        except Exception as e:  # noqa: BLE001  one bad file must not hide the rest
            out.append(f"#{n} {name}: activity unavailable ({type(e).__name__}).")
    return out


def all_lines(day, names, rp_tags):
    lines = desk_lines(day, names, rp_tags)
    for fn in (new_experiment_lines, copy_bot_lines):
        try:
            lines += fn(day)
        except Exception as e:  # noqa: BLE001
            lines.append(f"Activity for {fn.__name__.replace('_lines', '').replace('_', ' ')} unavailable ({type(e).__name__}).")
    trades = [l for l in lines if re.search(r": (bought|sold|short|buy spot|sell spot|open|rebalance)", l)]
    rest = [l for l in lines if l not in trades]
    return trades + rest


if __name__ == "__main__":
    import sys
    sys.path.insert(0, HERE)
    import build_data as B  # noqa: E402
    tpl = json.load(open(f"{HERE}/template.json"))
    names = {s["n"]: s["name"] for s in tpl["strategies"] if not s.get("planned")}
    day = sys.argv[1] if len(sys.argv) > 1 else None
    for l in all_lines(day, names, B.RP_TAGS):
        print(l)
