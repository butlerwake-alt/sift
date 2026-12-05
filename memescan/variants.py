"""MS-X1 (exit variant) and MS-R1 (red-market overlay): NEW EXPERIMENTS. PAPER ONLY.

Rules are frozen in paper_tests/new_2026_12/MS-PREREG/PREREGISTRATION.md
(sha256 10e9d5eca889ce1caa9a49b40d9c03b434437f4e47753de58a34223e437888d9). No tuning.
Same entries as the memescan grade plan (every card in cards.jsonl, price_t0), same costs, same
price path (grade.points_for). Free public data only (DexScreener snapshots already saved,
Coinbase Exchange public candles, alternative.me). No keys, wallets, sessions, orders, leverage.
Reads existing memescan records and never edits them. Writes only variants_* files.
"""

import json
import statistics
from datetime import datetime, timedelta, timezone

import grade
import plan
import public_http
import store

PREREG_SHA = "10e9d5eca889ce1caa9a49b40d9c03b434437f4e47753de58a34223e437888d9"
LABEL = "New experiment, started December 5, 2026"
FORWARD_START = "2026-12-06T00:00:00Z"
CATEGORY = "Memecoin Bot Strategy"
BOOK = 10_000.0
TICKET = 100.0
RED_TICKET = 50.0
MIN_FORWARD_TRADES = 30
DD_LIMIT = -0.10

# MS-X1 (frozen)
X1_TRAIL = 0.40
X1_DEAD_AFTER_S = 3 * 3600
LIQ_DROP_TO = 0.20          # liquidity at or below 20% of the previous value = a drop of 80% or more
LIQ_MAX_GAP_S = 2 * 3600    # the previous liquidity value may be at most 2 hours old

# MS-R1 (frozen)
BTC_1H_RED = -0.025
SOL_1H_RED = -0.04
H4_RED = -0.07
FNG_RED = 20

COINBASE = "https://api.exchange.coinbase.com/products/%s/candles?granularity=3600&start=%s&end=%s"
FNG_URL = "https://api.alternative.me/fng/?limit=200"

QUIET_NOTE = (
    "Quiet mode (fewer than 15 graduations an hour: max 1 open) is NOT IMPLEMENTED. It needs an hourly "
    "count of pump.fun graduations. memescan does not record that: its feed is DexScreener pairs up to "
    "48 hours old, capped at 60 and filtered to $25,000+ liquidity, so counting rows would be a made-up "
    "proxy. No proxy is used."
)
CAVEATS = [
    "Small, short, correlated sample: one falling market, many overlapping entries. The historical replay is descriptive only (baseline outcomes were already visible); the forward set is the one that counts.",
    "15-minute granularity: stops, trails and dead-money exits are decided on saved prints, not ticks. Real fills in an illiquid coin would be worse than the 1.5% slippage assumption.",
    "A 40% trail and a 3-hour dead-money cutoff only matter when a coin sits near flat or runs; most memecoins do neither, so differences can be small and mostly noise.",
    "The liquidity-pull exit is forward only: snapshots saved before Dec 5, 2026 carry no liquidity. A rug usually also drops the price, so the stop may fire first.",
    "Fear and Greed has been 19 or lower every day since Nov 22, 2026, so that trigger alone marks every entry in the historical sample RED; the price-only secondary view shows the other triggers by themselves.",
    "A card is scored once it is 24h old and has a print past 23h, but its path keeps 2 more hours of prints (elapsed capped at 24h); a very recent card can shift slightly when late prints arrive. Two baseline-graded cards already differ from graded.jsonl for exactly this reason (see replication_check).",
    "The baseline plan itself loses money on almost every entry in this sample, so any rule that trades less or exits sooner will look better; compare per-trade results, not only total P&L.",
    "Paper only. Nothing here is a signal or financial advice.",
]


# --------------------------------------------------------------------------- simulation

def simulate(entry, points, trail, dead_after_s, liq_exit):
    """grade.simulate with the exit knobs exposed. With baseline knobs it must match grade.simulate.

    Returns net_return, exit_reason, exit_elapsed_s, fill_mid, liq_points (snapshots that carried liquidity).
    """
    if entry is None or entry <= 0:
        return None
    rows = []
    for point in points or []:
        price = point.get("price")
        elapsed = point.get("elapsed_s")
        if price is None or elapsed is None:
            continue
        price = float(price)
        elapsed = float(elapsed)
        if price <= 0 or elapsed < 0:
            continue
        liq = point.get("liquidity_usd")
        rows.append((elapsed, price, None if liq is None else float(liq)))
    if not rows:
        return None
    rows.sort(key=lambda item: item[0])
    stop = entry * (1 - plan.STOP_PCT)
    target = entry * (1 + plan.TP1_PCT)
    units = (1.0 * (1 - plan.FEE)) / (entry * (1 + plan.SLIPPAGE))
    state = {"remaining": units, "proceeds": 0.0, "reason": None, "fill_mid": None, "exit_elapsed": 0.0}
    tp_done = False
    peak = entry
    cur = 0.0

    def sell(amount, mid, reason):
        take = min(state["remaining"], amount)
        if take <= 0:
            return
        fill = mid * (1 - plan.SLIPPAGE)
        state["proceeds"] += take * fill * (1 - plan.FEE)
        state["remaining"] -= take
        state["reason"] = reason
        state["fill_mid"] = mid
        state["exit_elapsed"] = cur

    prev_liq = None  # (value, elapsed)
    liq_points = 0
    for elapsed, price, liq in rows:
        cur = elapsed
        if state["remaining"] <= 1e-12:
            break
        if liq is not None:
            liq_points += 1
        if elapsed <= 0:
            if liq is not None:
                prev_liq = (liq, elapsed)
            continue
        if not tp_done and price >= target:
            sell(units * plan.TP1_FRACTION, target, "tp1")
            tp_done = True
            peak = max(peak, price)
        if state["remaining"] <= 1e-12:
            break
        if not tp_done and price <= stop:
            sell(state["remaining"], price if price < stop else stop, "stop_gap" if price < stop else "stop")
            break
        if tp_done:
            peak = max(peak, price)
            level = peak * (1 - trail)
            if price <= level:
                sell(state["remaining"], price if price < level else level, "trail_gap" if price < level else "trail")
                break
        if (not tp_done) and elapsed >= dead_after_s and price < entry * (1 + plan.DEAD_BELOW_GAIN):
            sell(state["remaining"], price, "dead")
            break
        if liq_exit and liq is not None and prev_liq is not None and prev_liq[0] > 0 \
                and (elapsed - prev_liq[1]) <= LIQ_MAX_GAP_S and liq <= LIQ_DROP_TO * prev_liq[0]:
            sell(state["remaining"], price, "liq_pull")
            break
        if liq is not None:
            prev_liq = (liq, elapsed)
    if state["remaining"] > 1e-12:
        cur = rows[-1][0]
        sell(state["remaining"], rows[-1][1], "horizon")
    return {
        "net_return": state["proceeds"] - 1.0,
        "exit_reason": state["reason"],
        "exit_elapsed_s": state["exit_elapsed"],
        "fill_mid": state["fill_mid"],
        "liq_points": liq_points,
    }


def baseline_sim(entry, points):
    return simulate(entry, points, plan.TRAIL, plan.DEAD_AFTER_S, False)


def x1_sim(entry, points):
    return simulate(entry, points, X1_TRAIL, X1_DEAD_AFTER_S, True)


# --------------------------------------------------------------------------- regime

def red_reasons(btc_1h, btc_4h, sol_1h, sol_4h, fng, use_fng=True):
    """Pure rule. Returns the list of triggers that fired (empty = not red)."""
    out = []
    if btc_1h is not None and btc_1h <= BTC_1H_RED:
        out.append("BTC 1h <= -2.5%")
    if sol_1h is not None and sol_1h <= SOL_1H_RED:
        out.append("SOL 1h <= -4%")
    if btc_4h is not None and btc_4h <= H4_RED:
        out.append("BTC 4h <= -7%")
    if sol_4h is not None and sol_4h <= H4_RED:
        out.append("SOL 4h <= -7%")
    if use_fng and fng is not None and fng <= FNG_RED:
        out.append("Fear & Greed <= 20")
    return out


def hour_floor(moment):
    return int(moment.timestamp()) // 3600 * 3600


def price_changes(candles, t_hour):
    """candles: {start_epoch: (open, close)}. Uses only candles that start at or before T-1h."""
    last = candles.get(t_hour - 3600)
    first4 = candles.get(t_hour - 4 * 3600)
    if last is None or first4 is None or not last[0] or not first4[0]:
        return None, None
    return last[1] / last[0] - 1.0, last[1] / first4[0] - 1.0


def fetch_candles(product, start, end):
    out = {}
    cur = start
    while cur < end:
        nxt = min(cur + timedelta(hours=280), end)
        url = COINBASE % (product, cur.strftime("%Y-%m-%dT%H:%M:%SZ"), nxt.strftime("%Y-%m-%dT%H:%M:%SZ"))
        rows = public_http.fetch_json(url, timeout=15, attempts=2)
        for row in rows if isinstance(rows, list) else []:
            try:
                out[int(row[0])] = (float(row[3]), float(row[4]))
            except (TypeError, ValueError, IndexError):
                continue
        cur = nxt
    return out


def fetch_fng():
    payload = public_http.fetch_json(FNG_URL, timeout=15, attempts=2)
    out = {}
    for row in (payload or {}).get("data") or []:
        try:
            day = datetime.fromtimestamp(int(row["timestamp"]), timezone.utc).strftime("%Y-%m-%d")
            out[day] = int(row["value"])
        except (KeyError, TypeError, ValueError):
            continue
    return out


def compute_regimes(cards, cache_rows):
    """Regime per card, written once to variants_regime.jsonl and never changed."""
    cache = {(r.get("mint"), r.get("t0")): r for r in cache_rows}
    need = [c for c in cards if (c.get("mint"), c.get("t0")) not in cache]
    if need:
        times = [_parse(c["t0"]) for c in need]
        start = min(times) - timedelta(hours=6)
        end = max(times) + timedelta(hours=1)
        btc = sol = fng = None
        try:
            btc = fetch_candles("BTC-USD", start, end)
            sol = fetch_candles("SOL-USD", start, end)
        except public_http.SourceUnavailable as err:
            print("memescan variants: candles unavailable (%s); regime unknown, treated as RED this run." % err)
        try:
            fng = fetch_fng()
        except public_http.SourceUnavailable as err:
            print("memescan variants: Fear & Greed unavailable (%s)." % err)
        for card, moment in zip(need, times):
            t_hour = hour_floor(moment)
            if btc is None or sol is None:
                continue
            b1, b4 = price_changes(btc, t_hour)
            s1, s4 = price_changes(sol, t_hour)
            if b1 is None or s1 is None:
                continue  # price data missing: stays unknown, retried next run
            day = moment.strftime("%Y-%m-%d")
            f = None if fng is None else fng.get(day)
            if f is None:
                continue  # Fear & Greed missing: unknown (treated as RED), retried next run
            row = {
                "mint": card.get("mint"), "t0": card.get("t0"), "ref_hour": datetime.fromtimestamp(t_hour, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "btc_1h": b1, "btc_4h": b4, "sol_1h": s1, "sol_4h": s4, "fng": f, "fng_date": day,
                "red_reasons": red_reasons(b1, b4, s1, s4, f, True),
                "red_reasons_price_only": red_reasons(b1, b4, s1, s4, f, False),
                "computed_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            }
            store.append_jsonl("variants_regime.jsonl", row)
            cache[(row["mint"], row["t0"])] = row
    return cache


def _parse(text):
    return datetime.fromisoformat(str(text).replace("Z", "+00:00"))


# --------------------------------------------------------------------------- overlay + metrics

def overlay(items, red_key):
    """items sorted by t0: dicts with t0_s, exit_s (absolute epoch), red (dict of flags). Returns decisions."""
    open_exits = []
    out = []
    for it in items:
        open_exits = [e for e in open_exits if e > it["t0_s"]]
        red = it[red_key]
        if red and open_exits:
            out.append({"action": "skipped", "ticket": 0.0})
            continue
        ticket = RED_TICKET if red else TICKET
        out.append({"action": "half" if red else "full", "ticket": ticket})
        open_exits.append(it["exit_s"])
    return out


def metrics(trades):
    """trades: list of dicts net, ticket, exit_s, reason. Equity = book + realized P&L by exit time."""
    n = len(trades)
    if n == 0:
        return {"n": 0, "note": "no completed trades yet"}
    ordered = sorted(trades, key=lambda t: t["exit_s"])
    equity = BOOK
    peak = BOOK
    max_dd = 0.0
    total = 0.0
    for t in ordered:
        pnl = t["ticket"] * t["net"]
        total += pnl
        equity += pnl
        peak = max(peak, equity)
        max_dd = min(max_dd, equity / peak - 1.0)
    nets = [t["net"] for t in trades]
    reasons = {}
    for t in trades:
        reasons[t["reason"]] = reasons.get(t["reason"], 0) + 1
    return {
        "n": n,
        "note": "too few to trust" if n < MIN_FORWARD_TRADES else "",
        "win_rate": sum(1 for x in nets if x > 0) / n,
        "median_net": statistics.median(nets),
        "mean_net": sum(nets) / n,
        "worst_net": min(nets),
        "best_net": max(nets),
        "total_pnl_usd": total,
        "book_return": total / BOOK,
        "max_drawdown": max_dd,
        "exit_reasons": reasons,
    }


def equity_curve(trades):
    by_day = {}
    for t in sorted(trades, key=lambda t: t["exit_s"]):
        day = datetime.fromtimestamp(t["exit_s"], timezone.utc).strftime("%Y-%m-%d")
        by_day[day] = by_day.get(day, 0.0) + t["ticket"] * t["net"]
    out = []
    equity = BOOK
    for day in sorted(by_day):
        equity += by_day[day]
        out.append({"date": day, "equity": round(equity, 2)})
    return out


def eligibility(m):
    if not m or m.get("n", 0) < MIN_FORWARD_TRADES:
        return "research-only", "%d forward trades so far, 30 needed; historical replay cannot make it eligible" % (m or {}).get("n", 0)
    if m["max_drawdown"] < DD_LIMIT:
        return "research-only", "forward max drawdown %.1f%% is worse than the -10%% limit" % (100 * m["max_drawdown"])
    if m["total_pnl_usd"] <= 0:
        return "research-only", "forward net P&L is not above 0"
    return "eligible", "forward: %d trades, max drawdown %.1f%%, P&L positive" % (m["n"], 100 * m["max_drawdown"])


# --------------------------------------------------------------------------- run

def build(now=None, regimes=None, cards=None, snaps=None):
    now = now or datetime.now(timezone.utc)
    cards = cards if cards is not None else store.read_jsonl("cards.jsonl")
    snaps = snaps if snaps is not None else store.read_jsonl("snapshots.jsonl")
    graded = {(r.get("mint"), r.get("t0")): r for r in store.read_jsonl("graded.jsonl")}

    liq = {}
    for s in snaps:
        if s.get("liquidity_usd") is not None:
            liq[(s.get("mint"), s.get("t"), s.get("price_usd"))] = s.get("liquidity_usd")

    scored = []
    for card in sorted(cards, key=lambda c: (c.get("t0") or "")):
        points = grade.points_for(card, snaps, now)
        if points is None:
            continue
        for p in points:
            v = liq.get((card.get("mint"), p.get("fetched_at"), p.get("price")))
            if v is not None:
                p["liquidity_usd"] = v
        entry = card.get("price_t0")
        base = baseline_sim(entry, points)
        x1 = x1_sim(entry, points)
        if base is None or x1 is None:
            continue
        scored.append({"card": card, "points": points, "base": base, "x1": x1})

    if regimes is None:
        regimes = compute_regimes([s["card"] for s in scored], store.read_jsonl("variants_regime.jsonl"))

    rows = []
    mismatches = []
    checked = 0
    max_diff = 0.0
    for s in scored:
        card = s["card"]
        key = (card.get("mint"), card.get("t0"))
        t0 = _parse(card["t0"])
        t0_s = t0.timestamp()
        g = graded.get(key)
        if g is not None and isinstance(g.get("net_return"), (int, float)):
            checked += 1
            diff = abs(g["net_return"] - s["base"]["net_return"])
            max_diff = max(max_diff, diff)
            if diff > 1e-9:
                # graded.jsonl may have been written before the last 24-26h prints existed. Re-run the
                # baseline on only the snapshots saved up to graded_at to see whether that explains it.
                explained = False
                cut = _parse(g["graded_at"]) if g.get("graded_at") else None
                if cut is not None:
                    early = [x for x in snaps if x.get("t") and _parse(x["t"]) <= cut]
                    early_pts = grade.points_for(card, early, cut)
                    if early_pts:
                        redo = baseline_sim(card.get("price_t0"), early_pts)
                        explained = redo is not None and abs(redo["net_return"] - g["net_return"]) <= 1e-9
                mismatches.append({"mint": key[0], "t0": key[1], "graded": g["net_return"],
                                   "replicated": s["base"]["net_return"],
                                   "explained_by_later_snapshots": explained})
        reg = regimes.get(key)
        known = reg is not None
        red = True if not known else bool(reg["red_reasons"])
        price_known = known
        red_price = True if not price_known else bool(reg["red_reasons_price_only"])
        rows.append({
            "mint": card.get("mint"), "symbol": card.get("symbol"), "t0": card.get("t0"),
            "verdict": card.get("verdict"), "rule_version": card.get("rule_version") or "v1",
            "set": "forward" if card["t0"] >= FORWARD_START else "historical",
            "t0_s": t0_s,
            "base_net": s["base"]["net_return"], "base_reason": s["base"]["exit_reason"],
            "base_exit_s": t0_s + s["base"]["exit_elapsed_s"], "base_fill_mid": s["base"]["fill_mid"],
            "x1_net": s["x1"]["net_return"], "x1_reason": s["x1"]["exit_reason"],
            "x1_exit_s": t0_s + s["x1"]["exit_elapsed_s"], "x1_fill_mid": s["x1"]["fill_mid"],
            "x1_liq_points": s["x1"]["liq_points"],
            "regime_known": known, "red": red, "red_price_only": red_price,
            "red_reasons": (reg or {}).get("red_reasons"), "red_reasons_price_only": (reg or {}).get("red_reasons_price_only"),
            "btc_1h": (reg or {}).get("btc_1h"), "btc_4h": (reg or {}).get("btc_4h"),
            "sol_1h": (reg or {}).get("sol_1h"), "sol_4h": (reg or {}).get("sol_4h"), "fng": (reg or {}).get("fng"),
            "symbol_price_t0": card.get("price_t0"),
        })

    sets = {}
    curves = {}
    r1_trades = {}
    for name in ("historical", "forward"):
        sub = [r for r in rows if r["set"] == name]
        base_tr = [{"net": r["base_net"], "ticket": TICKET, "exit_s": r["base_exit_s"], "reason": r["base_reason"]} for r in sub]
        x1_tr = [{"net": r["x1_net"], "ticket": TICKET, "exit_s": r["x1_exit_s"], "reason": r["x1_reason"]} for r in sub]
        entry = {"cards": len(sub), "baseline": metrics(base_tr), "ms_x1": metrics(x1_tr)}
        entry["x1_vs_baseline"] = {
            "cards_with_different_result": sum(1 for r in sub if abs(r["x1_net"] - r["base_net"]) > 1e-12),
            "pnl_difference_usd": sum(TICKET * (r["x1_net"] - r["base_net"]) for r in sub),
            "liq_pull_exits": sum(1 for r in sub if r["x1_reason"] == "liq_pull"),
            "cards_with_liquidity_data": sum(1 for r in sub if r["x1_liq_points"] > 0),
        }
        # MS-R1 primary (Fear & Greed included) and secondary (price triggers only)
        ordered = sorted(sub, key=lambda r: r["t0_s"])
        for label, flag in (("ms_r1", "red"), ("ms_r1_price_only", "red_price_only")):
            items = [{"t0_s": r["t0_s"], "exit_s": r["base_exit_s"], "red": r[flag], "red_price_only": r[flag]} for r in ordered]
            dec = overlay(items, "red")
            trades = []
            skipped_base_pnl = 0.0
            skipped = half = full = 0
            for r, d in zip(ordered, dec):
                r["r1_action" if flag == "red" else "r1_price_only_action"] = d["action"]
                if d["action"] == "skipped":
                    skipped += 1
                    skipped_base_pnl += TICKET * r["base_net"]
                    continue
                half += d["action"] == "half"
                full += d["action"] == "full"
                trades.append({"net": r["base_net"], "ticket": d["ticket"], "exit_s": r["base_exit_s"], "reason": r["base_reason"]})
            m = metrics(trades)
            m.update({"entered_full_size": full, "entered_half_size": half, "skipped": skipped,
                      "baseline_pnl_on_skipped_usd": skipped_base_pnl,
                      "red_cards": sum(1 for r in ordered if r[flag]), "unknown_regime_cards": sum(1 for r in ordered if not r["regime_known"])})
            entry[label] = m
            r1_trades[(name, label)] = trades
        sets[name] = entry
        curves[name] = {
            "baseline": equity_curve(base_tr), "ms_x1": equity_curve(x1_tr),
            "ms_r1": equity_curve(r1_trades[(name, "ms_r1")]),
        }

    snaps_with_liq = sum(1 for s in snaps if s.get("liquidity_usd") is not None)
    fwd_x1 = sets["forward"]["ms_x1"]
    fwd_r1 = sets["forward"]["ms_r1"]
    x_status = eligibility(fwd_x1)
    r_status = eligibility(fwd_r1)
    summary = {
        "label": LABEL, "category": CATEGORY, "preregistration_sha256": PREREG_SHA,
        "preregistration_path": "paper_tests/new_2026_12/MS-PREREG/PREREGISTRATION.md",
        "generated_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "paper_only": True,
        "forward_start": FORWARD_START, "book": BOOK, "ticket": TICKET, "red_ticket": RED_TICKET,
        "data": {
            "cards_total": len(cards), "cards_scored": len(rows),
            "snapshots_total": len(snaps), "snapshots_with_liquidity": snaps_with_liq,
            "unknown_regime_cards": sum(1 for r in rows if not r["regime_known"]),
        },
        "replication_check": {"graded_cards_checked": checked, "mismatches": len(mismatches),
                               "max_abs_diff": max_diff,
                               "mismatches_explained_by_later_snapshots": sum(1 for m in mismatches if m["explained_by_later_snapshots"]),
                               "mismatch_examples": mismatches[:5]},
        "sets": sets, "curves": curves,
        "eligibility": {"ms_x1": {"status": x_status[0], "reason": x_status[1]},
                         "ms_r1": {"status": r_status[0], "reason": r_status[1]}},
        "quiet_mode": QUIET_NOTE, "caveats": CAVEATS,
    }
    return summary, rows


def main():
    summary, rows = build()
    for r in rows:
        r.pop("symbol_price_t0", None)
    store.write_json("variants_summary.json", summary)
    new_text = json.dumps(rows, separators=(",", ":"))
    target = store.path("variants_trades.json")
    if not target.exists() or target.read_text(encoding="utf-8") != new_text + "\n":
        target.write_text(new_text + "\n", encoding="utf-8", newline="\n")
    d = summary["sets"]
    print("memescan variants: scored %d cards; replication mismatches %d; forward cards %d; historical baseline n=%d"
          % (len(rows), summary["replication_check"]["mismatches"], d["forward"]["cards"], d["historical"]["cards"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
