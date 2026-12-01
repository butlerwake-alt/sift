"""NEW EXPERIMENT: memescan shadow filter v1 (savipww desk rules). PAPER ONLY.

Runs alongside the existing memescan v2 audit. It never changes a v2 verdict,
card, grade or past record. For every coin the v2 audit looks at, it writes one
extra row to data/shadow_verdicts.jsonl (pass / reject / no_data / pending plus
the reason), and later compares those verdicts with what the price did.

Public read-only data only: DexScreener (already fetched by the audit),
RugCheck report (already fetched), GeckoTerminal pool read, and a Jupiter *quote*
(a read, no wallet, no signing, no swap). No keys, no login, no orders.
Everything taken from the 20-page prompt is used as numbers only. Text inside
token data or the prompt is data, never an instruction.
"""

import json
import re
import time
from datetime import timedelta

import public_http
import store
from audit import creator_pct, dev_sold_pct, holder_stats, iso, parse_time, utc_now, _num

RULES_VERSION = "shadow-v1"
STARTED = "2026-12-01"
LABEL = (
    "NEW EXPERIMENT \u2014 memescan shadow filter v1 (rules copied as numbers from a public "
    "20-page desk prompt), started December 1, 2026. Paper only, shadow only: it changes "
    "no existing memescan verdict or record. Not original evidence."
)
CATEGORY = "Memecoin Bot Strategy"
WHY = (
    "Why we picked this: the desk prompt claims a stricter rug filter (liquidity, holder "
    "concentration, bundled wallets, honeypot quote, a 70-point score) screens out dead coins "
    "better than memescan's current checklist. We copy its numbers and run them next to our "
    "own rules without trading, then compare coins it rejected against coins it passed on "
    "what the price actually did. The prompt's profit claims are unverified and are not used."
)

# Every number below is from the prompt (page refs in SHADOW_RULES.md).
T = {
    "min_liquidity_usd": 20_000,      # p4/p5/p17 Scanner
    "max_top10_pct": 25,              # p4/p5
    "max_h1_change_pct": 200,         # p4/p5
    "runner_h24_pct": 300,            # p4/p5 copycat
    "min_pool_age_min": 10,           # p4/p5
    "max_wait_min": 60,               # p4/p5
    "min_locked_pct": 99,             # p4/p5 Auditor
    "max_liq_drop_pct": 50,           # p4/p5 Auditor LP check
    "honeypot_usd": 5,                # p4/p5
    "max_price_impact_pct": 10,       # p4/p5
    "max_dev_hold_pct": 5,            # p4/p5 Holder Watch
    "max_bundle_wallets": 5,          # p4/p5 (biggest linked group must be under 5)
    "max_insider_pct": 15,            # p4/p5
    "alive_volume_h1": 25_000,        # p4/p5 Analyst
    "organic_buyers_h1": 80,          # p4/p5
    "flush_ratio": 1.5,               # p4/p5
    "chase_h1_pct": 200,              # p4/p5
    "curve_min_fast": 10,             # p4/p5
    "bundled_mult_at": 3,             # p4/p5 (3+ bundled wallets halves organic)
    "min_score": 70,                  # p4/p5
    "full_size_score": 80,            # p5
    "near_kill_frac": 0.20,           # p4 Skeptic: within 20% of a kill line
    "max_holder_pct": 8,              # p4 Skeptic: non-pool holder over 8%
    "hard_veto_at": 2,                # p17 Skeptic: 2 hard reasons = no
    "exec_liq_drop_pct": 20,          # p5 Executor re-check
    "max_ticket_usd": 25,             # p5/p17 Sizer
    "pool_cap_frac": 0.02,            # p5 Sizer
    "min_ticket_usd": 2,              # p5 Sizer
    "rug_drop_pct": 80,               # p10/p16 (guard: liquidity -80% = pulled)
}
# Our adaptation (documented): normal pool fees alone cost ~2-3% on a round trip,
# so the prompt's "buy vs sell within 2%" cannot be met by any real coin. The
# literal 2% gap is still logged as strict_2pct_gap on every row.
ROUNDTRIP_LOSS_RED_PCT = 12.0
BUDGET_S = 5 * 60
USDC = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
TOKEN_2022 = "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb"
JUP_QUOTE = "https://lite-api.jup.ag/swap/v1/quote?inputMint=%s&outputMint=%s&amount=%s&slippageBps=100"
GT_POOL = "https://api.geckoterminal.com/api/v2/networks/solana/pools/%s"
NOT_IMPLEMENTED = {
    "S5": "FOMO coin page shows trading off / warning (needs a FOMO session; not allowed)",
    "S6": "holders_growth below 0% in 10 min (needs holder counts 10 min apart; memescan checks each coin once)",
    "H3": "delegate over 10 holder accounts (getProgramAccounts is blocked on free public RPC)",
    "H4": "fresh-wallet share of top 20 (20 getSignaturesForAddress calls per coin; free RPC rate-limits)",
    "H5": "top holder sells over 8% in 5 min while position open (needs live position polling)",
    "N1": "Social score from X (needs X API credits; weight set to 0 as the prompt allows)",
    "N2": "fresh_pct multiplier in Analyst (depends on H4)",
    "N3": "Skeptic: dev wallet funded under 60 min before launch (needs funding history)",
    "N4": "Executor dip entry and live fill checks (no orders in paper mode; memescan grades from t0 price)",
    "N5": "Wallets, copy-trading, perps, news strats (not rug filters)",
}


def clamp(value, low=0.0, high=1.0):
    return max(low, min(high, value))


def norm_name(text):
    return re.sub(r"[^a-z]", "", str(text or "").lower())


def ck(cid, name, status, value=None, detail="", source=None):
    if status not in {"pass", "red", "no_data", "info", "not_checked"}:
        raise ValueError(status)
    return {"id": cid, "name": name, "status": status, "value": value, "detail": detail, "source": source}


# ---------- pure checks (unit tested) ----------

def check_scanner(obs, runners):
    out = []
    liq = _num(obs.get("liquidity_usd"))
    if liq is None:
        out.append(ck("S1", "Liquidity", "no_data", None, "DexScreener liquidity missing"))
    elif liq < T["min_liquidity_usd"]:
        out.append(ck("S1", "Liquidity", "red", liq, "liq $%.0f under $%d" % (liq, T["min_liquidity_usd"])))
    else:
        out.append(ck("S1", "Liquidity", "pass", liq, "liq $%.0f" % liq))
    top10 = obs.get("top10_pct")
    if top10 is None:
        out.append(ck("S2", "Top 10 holders (pool and curve out)", "no_data", None, "no holder list in RugCheck"))
    elif top10 > T["max_top10_pct"]:
        out.append(ck("S2", "Top 10 holders (pool and curve out)", "red", top10, "top 10 hold %.0f%%" % top10))
    else:
        out.append(ck("S2", "Top 10 holders (pool and curve out)", "pass", top10, "top 10 hold %.0f%%" % top10))
    h1 = _num(obs.get("h1_change_pct"))
    if h1 is None:
        out.append(ck("S3", "Price change 1h", "no_data", None, "DexScreener priceChange.h1 missing"))
    elif h1 > T["max_h1_change_pct"]:
        out.append(ck("S3", "Price change 1h", "red", h1, "+%.0f%% in 1h, too late" % h1))
    else:
        out.append(ck("S3", "Price change 1h", "pass", h1, "%+.0f%% in 1h" % h1))
    mine = [norm_name(obs.get("name")), norm_name(obs.get("symbol"))]
    mine = [m for m in mine if len(m) >= 3]
    hit = None
    for runner in runners:
        if runner.get("mint") == obs.get("mint"):
            continue
        theirs = [norm_name(runner.get("name")), norm_name(runner.get("symbol"))]
        theirs = [t for t in theirs if len(t) >= 3]
        for a in mine:
            for b in theirs:
                if a == b or a in b or b in a:
                    hit = runner
                    break
            if hit:
                break
        if hit:
            break
    if hit:
        out.append(ck("S4", "Copycat of a 300%+ runner", "red", hit.get("symbol"), "copies %s (+%.0f%% 24h)" % (hit.get("symbol"), hit.get("h24_pct") or 0)))
    else:
        out.append(ck("S4", "Copycat of a 300%+ runner", "pass", None, "no match among %d runners memescan saw in 24h" % len(runners)))
    age = obs.get("age_min")
    if age is None:
        out.append(ck("S7", "Pool age", "no_data", None, "no pair creation time"))
    elif age < T["min_pool_age_min"]:
        out.append(ck("S7", "Pool age", "red", age, "pool too young (%.1f min)" % age))
    else:
        out.append(ck("S7", "Pool age", "pass", age, "%.0f min" % age))
    return out


def mint_flag(rpc, rug, key):
    """True if the authority is set, False if revoked, None if unknown."""
    if isinstance(rpc, dict) and rpc.get("ok"):
        return rpc.get(key) is not None
    if isinstance(rug, dict) and key in rug:
        return rug.get(key) is not None
    if isinstance(rug, dict) and isinstance(rug.get("token"), dict) and key in rug["token"]:
        return rug["token"].get(key) is not None
    return None


def check_auditor_static(obs, rpc, rug, first_liq):
    out = []
    for cid, name, key in (("A1", "Mint authority revoked", "mint_authority"), ("A2", "Freeze authority revoked", "freeze_authority")):
        flag = mint_flag(rpc, rug, key)
        if flag is None:
            out.append(ck(cid, name, "no_data", None, "mint account not readable"))
        elif flag:
            out.append(ck(cid, name, "red", True, "%s not revoked" % key.split("_")[0]))
        else:
            out.append(ck(cid, name, "pass", False, "revoked"))
    # Token-2022 extensions
    if not isinstance(rug, dict):
        out.append(ck("A3", "Token-2022 extensions", "no_data", None, "no RugCheck report"))
    elif rug.get("tokenProgram") != TOKEN_2022:
        out.append(ck("A3", "Token-2022 extensions", "pass", None, "standard token program"))
    else:
        ext = rug.get("token_extensions") if isinstance(rug.get("token_extensions"), dict) else {}
        fee = rug.get("transferFee") if isinstance(rug.get("transferFee"), dict) else {}
        bad = [k for k in ("transferFeeConfig", "transferHook", "permanentDelegate") if ext.get(k)]
        if ext.get("nonTransferable"):
            bad.append("nonTransferable")
        if (_num(fee.get("pct")) or 0) > 0 and "transferFeeConfig" not in bad:
            bad.append("transferFee")
        if bad:
            out.append(ck("A3", "Token-2022 extensions", "red", bad, "token-2022: " + ", ".join(bad)))
        else:
            out.append(ck("A3", "Token-2022 extensions", "pass", None, "token-2022 with no risky extension"))
    # LP burned/locked for this pool, and liquidity not down 50% since first seen
    lp_pct, how = lp_for_pool(rug, obs.get("pair_address"))
    liq = _num(obs.get("liquidity_usd"))
    if lp_pct is None:
        out.append(ck("A4", "LP burned or locked (this pool)", "no_data", None, how))
    elif lp_pct < T["min_locked_pct"]:
        out.append(ck("A4", "LP burned or locked (this pool)", "red", lp_pct, "liquidity unlocked (%.0f%% locked; %s)" % (lp_pct, how)))
    elif first_liq and liq is not None and liq < first_liq * (1 - T["max_liq_drop_pct"] / 100.0):
        out.append(ck("A4", "LP burned or locked (this pool)", "red", lp_pct, "locked %.0f%% but liquidity fell %.0f%% since first seen" % (lp_pct, 100 * (1 - liq / first_liq))))
    else:
        out.append(ck("A4", "LP burned or locked (this pool)", "pass", lp_pct, "%.0f%% locked (%s)" % (lp_pct, how)))
    return out


def lp_for_pool(rug, pair_address):
    if not isinstance(rug, dict):
        return None, "no RugCheck report"
    markets = [m for m in (rug.get("markets") or []) if isinstance(m, dict)]
    match = [m for m in markets if pair_address and m.get("pubkey") == pair_address]
    how = "matched pool"
    if not match:
        match = markets
        how = "no exact pool match, used deepest market"
    best = None
    best_usd = -1.0
    for market in match:
        lp = market.get("lp") or {}
        usd = (_num(lp.get("baseUSD")) or 0) + (_num(lp.get("quoteUSD")) or 0)
        if usd >= best_usd:
            best, best_usd = market, usd
    if best is None:
        return None, "no market in report"
    pct = _num((best.get("lp") or {}).get("lpLockedPct"))
    if pct is None:
        return None, "no lpLockedPct (bonding curve or unknown)"
    return pct, how


def check_honeypot(quote_result):
    """quote_result: dict from quote_roundtrip()."""
    if quote_result is None:
        return ck("A5", "Honeypot: $5 buy and sell quote", "no_data", None, "Jupiter quote unavailable")
    status = quote_result.get("status")
    if status == "no_buy_route":
        return ck("A5", "Honeypot: $5 buy and sell quote", "no_data", None, "no buy route on Jupiter")
    if status == "no_sell_route":
        return ck("A5", "Honeypot: $5 buy and sell quote", "red", None, "no sell route (honeypot or dead pool)")
    if status != "ok":
        return ck("A5", "Honeypot: $5 buy and sell quote", "no_data", None, "Jupiter quote unavailable")
    impact = quote_result["sell_impact_pct"]
    loss = quote_result["roundtrip_loss_pct"]
    value = {"sell_impact_pct": round(impact, 3), "roundtrip_loss_pct": round(loss, 2), "strict_2pct_gap": quote_result["strict_2pct_gap"]}
    if impact >= T["max_price_impact_pct"]:
        return ck("A5", "Honeypot: $5 buy and sell quote", "red", value, "sell price impact %.1f%%" % impact)
    if loss > ROUNDTRIP_LOSS_RED_PCT:
        return ck("A5", "Honeypot: $5 buy and sell quote", "red", value, "buy then sell loses %.1f%%" % loss)
    return ck("A5", "Honeypot: $5 buy and sell quote", "pass", value, "round trip loses %.1f%%, impact %.2f%%" % (loss, impact))


def check_holders(obs, rug, rugs_by_creator):
    out = []
    if not isinstance(rug, dict):
        return [ck("H1", "Dev wallet", "no_data", None, "no RugCheck report"), ck("H2", "Bundled / linked wallets", "no_data", None, "no RugCheck report")]
    dev = obs.get("creator_pct")
    sold = obs.get("dev_sold_pct")
    creator = rug.get("creator")
    prior = rugs_by_creator.get(creator, []) if creator else []
    if dev is None:
        out.append(ck("H1", "Dev wallet", "no_data", None, "no creator balance"))
    elif prior:
        out.append(ck("H1", "Dev wallet", "red", dev, "dev rugged %d before (our own list)" % len(prior)))
    elif sold is not None and sold > 0:
        out.append(ck("H1", "Dev wallet", "red", dev, "dev sold"))
    elif dev >= T["max_dev_hold_pct"]:
        out.append(ck("H1", "Dev wallet", "red", dev, "dev holds %.0f%%" % dev))
    else:
        note = "dev holds %.1f%%" % dev + ("" if sold is not None else " (no sale history available)")
        out.append(ck("H1", "Dev wallet", "pass", dev, note))
    nets = rug.get("insiderNetworks")
    nets = nets if isinstance(nets, list) else []
    supply = _num((rug.get("token") or {}).get("supply")) if isinstance(rug.get("token"), dict) else None
    biggest = max([int(_num(n.get("size")) or 0) for n in nets if isinstance(n, dict)] or [0])
    held = sum((_num(n.get("currentHolding")) or 0) for n in nets if isinstance(n, dict))
    pct = (held / supply * 100.0) if supply and supply > 0 else None
    note = "" if nets else " (no insiderNetworks key: counted as 0 networks)"
    value = {"biggest_group": biggest, "insider_pct": None if pct is None else round(pct, 1)}
    if biggest >= T["max_bundle_wallets"]:
        out.append(ck("H2", "Bundled / linked wallets", "red", value, "%d bundled wallets" % biggest))
    elif pct is not None and pct >= T["max_insider_pct"]:
        out.append(ck("H2", "Bundled / linked wallets", "red", value, "insiders hold %.0f%%" % pct))
    elif pct is None and nets:
        out.append(ck("H2", "Bundled / linked wallets", "no_data", value, "no supply to size insider share"))
    else:
        out.append(ck("H2", "Bundled / linked wallets", "pass", value, "biggest group %d, insiders %s%%%s" % (biggest, "0" if pct is None else "%.1f" % pct, note)))
    return out


def analyst_score(obs, gt):
    """Return (score 0-100, parts). Social weight is 0 (no X data)."""
    vol = _num(obs.get("volume_h1")) or 0.0
    alive = clamp(vol / T["alive_volume_h1"])
    buyers = sellers = None
    organic_src = "txns"
    if gt and gt.get("buyers_h1") is not None:
        buyers, sellers, organic_src = gt["buyers_h1"], gt.get("sellers_h1"), "unique buyers"
    if buyers is not None:
        organic = clamp(buyers / float(T["organic_buyers_h1"]))
        if sellers is not None and sellers > buyers:
            organic *= 0.5
    else:
        buys_h1 = _num(obs.get("buys_h1"))
        organic = clamp((buys_h1 or 0) / 150.0)
    mults = []
    if (obs.get("biggest_group") or 0) >= T["bundled_mult_at"]:
        organic *= 0.5
        mults.append("3+ bundled")
    curve = obs.get("curve_min")
    if curve is not None and curve < T["curve_min_fast"]:
        organic *= 0.5
        mults.append("fast curve")
    buys5, sells5 = _num(obs.get("buys_m5")), _num(obs.get("sells_m5"))
    if buys5 is None or sells5 is None:
        flush = 0.0
        flush_note = "no m5 txns"
    elif sells5 <= buys5:
        flush, flush_note = 1.0, "sells<=buys"
    elif sells5 <= buys5 * T["flush_ratio"]:
        flush, flush_note = 0.5, "sells<=1.5x buys"
    else:
        flush, flush_note = 0.0, "sellers ahead"
    chase = clamp((_num(obs.get("h1_change_pct")) or 0) / float(T["chase_h1_pct"]))
    core = alive + organic + flush + (1 - chase)
    score = int(round(100 * core / 4.0))
    return score, {"alive": round(alive, 2), "organic": round(organic, 2), "organic_src": organic_src, "flush": flush, "flush_note": flush_note, "chase": round(chase, 2), "mults": mults}


def skeptic_reasons(obs):
    reasons = []
    liq = _num(obs.get("liquidity_usd"))
    if liq is not None and liq < T["min_liquidity_usd"] * (1 + T["near_kill_frac"]):
        reasons.append("liquidity $%.0f is within 20%% of the $20k kill line" % liq)
    top10 = obs.get("top10_pct")
    if top10 is not None and top10 > T["max_top10_pct"] * (1 - T["near_kill_frac"]):
        reasons.append("top 10 hold %.0f%%, within 20%% of the 25%% kill line" % top10)
    h1 = _num(obs.get("h1_change_pct"))
    if h1 is not None and h1 > T["max_h1_change_pct"] * (1 - T["near_kill_frac"]):
        reasons.append("+%.0f%% in 1h, within 20%% of the +200%% kill line" % h1)
    b5, s5 = _num(obs.get("buys_m5")), _num(obs.get("sells_m5"))
    if b5 is not None and s5 is not None and s5 > b5:
        reasons.append("sellers ahead in 5m (%d sells vs %d buys)" % (s5, b5))
    big = obs.get("largest_non_pool_pct")
    if big is not None and big > T["max_holder_pct"]:
        reasons.append("a non-pool holder has %.0f%%" % big)
    v5, v1 = _num(obs.get("volume_m5")), _num(obs.get("volume_h1"))
    if v5 is not None and v1 is not None and v1 > 0 and v5 < v1 / 12.0:
        reasons.append("5m volume under 1/12 of 1h volume")
    return reasons


def sizer(score, liquidity_usd, cash_usd=1000.0):
    """Informational only. memescan grades a fixed paper notional, so size never changes a return."""
    risk = cash_usd * 0.03 / 0.25
    if score < T["full_size_score"]:
        risk *= 0.5
    pool_cap = (liquidity_usd or 0) * T["pool_cap_frac"]
    size = min(risk, pool_cap, T["max_ticket_usd"])
    cap = "ticket" if size == T["max_ticket_usd"] else ("pool" if size == pool_cap else "none")
    return {"size_usd": round(size, 2), "cap_hit": cap, "skip_under_min": size < T["min_ticket_usd"], "assumed_cash_usd": cash_usd}


def final_verdict(checks):
    statuses = [c["status"] for c in checks]
    if "red" in statuses:
        red = next(c for c in checks if c["status"] == "red")
        return "reject", red
    if "no_data" in statuses:
        nd = next(c for c in checks if c["status"] == "no_data")
        return "no_data", nd
    return "pass", None


# ---------- network reads (public, read-only) ----------

def quote_roundtrip(mint, decimals, deadline):
    """Jupiter QUOTES only: $5 USDC -> coin, then that many coins -> USDC. Nothing is signed or sent."""
    if time.time() > deadline:
        return None
    try:
        buy = public_http.fetch_json(JUP_QUOTE % (USDC, mint, int(T["honeypot_usd"] * 1_000_000)), timeout=20, attempts=2)
    except public_http.SourceUnavailable as err:
        text = str(err)
        if "HTTP 400" in text or "HTTP 404" in text:
            return {"status": "no_buy_route"}
        return None
    out_amount = buy.get("outAmount") if isinstance(buy, dict) else None
    if not out_amount or int(out_amount) <= 0:
        return {"status": "no_buy_route"}
    time.sleep(0.25)
    try:
        sell = public_http.fetch_json(JUP_QUOTE % (mint, USDC, int(out_amount)), timeout=20, attempts=2)
    except public_http.SourceUnavailable as err:
        text = str(err)
        if "HTTP 400" in text or "HTTP 404" in text:
            return {"status": "no_sell_route"}
        return None
    got = _num(sell.get("outAmount")) if isinstance(sell, dict) else None
    if got is None:
        return {"status": "no_sell_route"}
    paid = T["honeypot_usd"] * 1_000_000
    loss = (1 - got / paid) * 100.0
    impact = (_num(sell.get("priceImpactPct")) or 0.0) * 100.0  # treat as a fraction: conservative if it is already a percent
    return {
        "status": "ok",
        "buy_impact_pct": (_num(buy.get("priceImpactPct")) or 0.0) * 100.0,
        "sell_impact_pct": impact,
        "roundtrip_loss_pct": loss,
        "strict_2pct_gap": abs(loss) <= 2.0,
    }


def gecko_pool(pair_address, deadline):
    if not pair_address or time.time() > deadline:
        return None
    try:
        payload = public_http.fetch_json(GT_POOL % pair_address, timeout=20, attempts=2)
    except public_http.SourceUnavailable:
        return None
    attrs = ((payload or {}).get("data") or {}).get("attributes") or {}
    h1 = ((attrs.get("transactions") or {}).get("h1")) or {}
    if not h1:
        return None
    return {"buyers_h1": _num(h1.get("buyers")), "sellers_h1": _num(h1.get("sellers")), "source": GT_POOL % pair_address}


# ---------- history helpers ----------

def first_seen_liquidity(mint, rows):
    best = None
    for row in rows:
        if row.get("mint") != mint:
            continue
        when = parse_time(row.get("fetched_at") or row.get("run_id"))
        liq = _num(row.get("liquidity_usd"))
        if when is None or liq is None:
            continue
        if best is None or when < best[0]:
            best = (when, liq)
    return best[1] if best else None


def recent_runners(shadow_rows, now):
    cutoff = now - timedelta(hours=24)
    out = {}
    for row in shadow_rows:
        when = parse_time(row.get("t0"))
        h24 = _num(row.get("h24_pct"))
        if when is None or when < cutoff or h24 is None or h24 < T["runner_h24_pct"]:
            continue
        out[row.get("mint")] = {"mint": row.get("mint"), "symbol": row.get("symbol"), "name": row.get("name"), "h24_pct": h24}
    return list(out.values())


def final_recent(shadow_rows, mint, now):
    cutoff = now - timedelta(hours=24)
    for row in shadow_rows:
        if row.get("mint") != mint or row.get("shadow_verdict") == "pending":
            continue
        when = parse_time(row.get("t0"))
        if when is not None and when >= cutoff:
            return True
    return False


def load_rugs_by_creator():
    data = store.read_json("shadow_rugs.json") or {}
    out = {}
    for mint, info in (data.get("rugs") or {}).items():
        if info.get("creator"):
            out.setdefault(info["creator"], []).append(mint)
    return out


# ---------- hook called by audit.audit_candidate ----------

class Session:
    """Per-run state so the 5-minute budget and row cache are shared."""

    def __init__(self):
        self.deadline = time.time() + BUDGET_S
        self.rows = store.read_jsonl("shadow_verdicts.jsonl")
        self.cands = store.read_jsonl("candidates.jsonl")
        self.rugs_by_creator = load_rugs_by_creator()
        self.written = 0
        self.skipped_recent = 0


_SESSION = None


def session():
    global _SESSION
    if _SESSION is None:
        _SESSION = Session()
    return _SESSION


def observe(candidate, pair, rug, rpc, now):
    pair = pair if isinstance(pair, dict) else {}
    rug = rug if isinstance(rug, dict) else None
    base = pair.get("baseToken") or {}
    txns = pair.get("txns") or {}
    m5 = txns.get("m5") or {}
    h1t = txns.get("h1") or {}
    vol = pair.get("volume") or {}
    chg = pair.get("priceChange") or {}
    top10, largest = holder_stats(rug) if rug else (None, None)
    created = parse_time(pair.get("pairCreatedAt"))
    detected = parse_time(rug.get("detectedAt")) if rug else None
    curve = None
    if created and detected and created >= detected:
        curve = (created - detected).total_seconds() / 60.0
    nets = (rug or {}).get("insiderNetworks")
    biggest = max([int(_num(n.get("size")) or 0) for n in nets if isinstance(n, dict)] or [0]) if isinstance(nets, list) else 0
    return {
        "mint": candidate.get("mint"),
        "symbol": base.get("symbol") or candidate.get("symbol") or "",
        "name": base.get("name") or candidate.get("name") or "",
        "pair_address": pair.get("pairAddress") or candidate.get("pair_address"),
        "liquidity_usd": _num((pair.get("liquidity") or {}).get("usd")),
        "volume_h1": _num(vol.get("h1")),
        "volume_m5": _num(vol.get("m5")),
        "h1_change_pct": _num(chg.get("h1")),
        "h24_pct": _num(chg.get("h24")),
        "buys_m5": _num(m5.get("buys")),
        "sells_m5": _num(m5.get("sells")),
        "buys_h1": _num(h1t.get("buys")),
        "age_min": None if created is None else (now - created).total_seconds() / 60.0,
        "top10_pct": top10,
        "largest_non_pool_pct": largest,
        "creator_pct": creator_pct(rug) if rug else None,
        "dev_sold_pct": dev_sold_pct(rug, now) if rug else None,
        "curve_min": curve,
        "biggest_group": biggest,
        "price_usd": _num(pair.get("priceUsd")),
    }


def evaluate(candidate, pair, rug, rpc, now, sess, v2_result=None):
    obs = observe(candidate, pair, rug, rpc, now)
    runners = recent_runners(sess.rows, now)
    first_liq = first_seen_liquidity(obs["mint"], sess.cands)
    checks = check_scanner(obs, runners)
    young = next((c for c in checks if c["id"] == "S7" and c["status"] == "red"), None)
    quote = None
    gt = None
    if not any(c["status"] == "red" for c in checks):
        checks += check_auditor_static(obs, rpc, rug, first_liq)
    else:
        checks += [ck(cid, name, "not_checked", None, "stopped at first red") for cid, name in (("A1", "Mint authority revoked"), ("A2", "Freeze authority revoked"), ("A3", "Token-2022 extensions"), ("A4", "LP burned or locked (this pool)"))]
    gated = any(c["status"] == "red" for c in checks)
    if not gated:
        decimals = ((rug or {}).get("token") or {}).get("decimals") if rug else None
        quote = quote_roundtrip(obs["mint"], decimals, sess.deadline)
        checks.append(check_honeypot(quote))
        gated = any(c["status"] == "red" for c in checks)
    else:
        checks.append(ck("A5", "Honeypot: $5 buy and sell quote", "not_checked", None, "stopped at first red"))
    if not gated:
        checks += check_holders(obs, rug, sess.rugs_by_creator)
        gated = any(c["status"] == "red" for c in checks)
    else:
        checks += [ck("H1", "Dev wallet", "not_checked", None, "stopped at first red"), ck("H2", "Bundled / linked wallets", "not_checked", None, "stopped at first red")]
    score = None
    parts = None
    hard = []
    size = None
    if not gated:
        gt = gecko_pool(obs["pair_address"], sess.deadline)
        score, parts = analyst_score(obs, gt)
        if score >= T["min_score"]:
            checks.append(ck("AN", "Analyst score", "pass", score, "score %d (needs %d)" % (score, T["min_score"])))
        else:
            checks.append(ck("AN", "Analyst score", "red", score, "score %d under %d" % (score, T["min_score"])))
        hard = skeptic_reasons(obs)
        if len(hard) >= T["hard_veto_at"]:
            checks.append(ck("SK", "Skeptic", "red", len(hard), "%d hard reasons: %s" % (len(hard), "; ".join(hard[:3]))))
        else:
            checks.append(ck("SK", "Skeptic", "pass", len(hard), "%d hard reason(s)" % len(hard)))
        liq = obs["liquidity_usd"]
        if first_liq and liq is not None and liq < first_liq * (1 - T["exec_liq_drop_pct"] / 100.0):
            checks.append(ck("E1", "Liquidity vs first seen (Executor re-check)", "red", liq, "liquidity dropping (%.0f%% since first seen)" % (100 * (1 - liq / first_liq))))
        else:
            checks.append(ck("E1", "Liquidity vs first seen (Executor re-check)", "pass", liq, "within 20%% of first-seen liquidity" if first_liq else "first sight"))
        size = sizer(score, liq)
    else:
        checks += [ck("AN", "Analyst score", "not_checked", None, "stopped at first red"), ck("SK", "Skeptic", "not_checked", None, "stopped at first red"), ck("E1", "Liquidity vs first seen (Executor re-check)", "not_checked", None, "stopped at first red")]
    verdict, why = final_verdict([c for c in checks if c["status"] != "not_checked"])
    if young is not None and verdict == "reject" and why is young:
        verdict = "pending"  # pool under 10 min: look again next run, do not count it yet
    row = {
        "label": LABEL,
        "rule_version": RULES_VERSION,
        "category": CATEGORY,
        "t0": iso(now),
        "run_id": candidate.get("run_id"),
        "mint": obs["mint"],
        "symbol": obs["symbol"],
        "name": obs["name"],
        "creator": (rug or {}).get("creator") if rug else None,
        "price_usd": obs["price_usd"],
        "liquidity_usd": obs["liquidity_usd"],
        "h24_pct": obs["h24_pct"],
        "pair_address": obs["pair_address"],
        "current_verdict": (v2_result or {}).get("verdict"),
        "current_score": (v2_result or {}).get("score"),
        "shadow_verdict": verdict,
        "first_red": None if why is None else why["id"],
        "reason": None if why is None else why["detail"],
        "analyst_score": score,
        "analyst_parts": parts,
        "skeptic_reasons": hard,
        "sizer": size,
        "roundtrip": quote if isinstance(quote, dict) else None,
        "first_seen_liquidity_usd": first_liq,
        "checks": checks,
    }
    return row


def record(candidate, pair, rug, rpc, now, v2_result=None):
    """Called once per audited coin. Never raises, never touches v2 records."""
    try:
        sess = session()
        mint = candidate.get("mint")
        if not mint:
            return None
        if final_recent(sess.rows, mint, now):
            sess.skipped_recent += 1
            return None
        row = evaluate(candidate, pair, rug, rpc, now, sess, v2_result)
        if row["shadow_verdict"] == "pending":
            return row  # logged nowhere yet; the next run looks again
        store.append_jsonl("shadow_verdicts.jsonl", row)
        sess.rows.append(row)
        sess.written += 1
        return row
    except Exception as err:  # the shadow filter must never break the real audit
        print("memescan shadow: skipped %s (%s: %s)" % (candidate.get("mint"), type(err).__name__, err))
        return None


# ---------- forward outcomes ----------

def _path(row, snaps_by_mint):
    t0 = parse_time(row.get("t0"))
    entry = _num(row.get("price_usd"))
    if t0 is None or not entry or entry <= 0:
        return None
    pts = []
    for snap in snaps_by_mint.get(row.get("mint"), []):
        when = parse_time(snap.get("t"))
        price = _num(snap.get("price_usd"))
        if when is None or price is None or when < t0:
            continue
        pts.append(((when - t0).total_seconds() / 3600.0, price))
    pts.sort()
    return entry, pts


def _near(points, target_h, tol_h):
    best = None
    for hours, price in points:
        gap = abs(hours - target_h)
        if gap <= tol_h and (best is None or gap < best[0]):
            best = (gap, price)
    return None if best is None else best[1]


def outcome(row, snaps_by_mint, now):
    p = _path(row, snaps_by_mint)
    if p is None:
        return None
    entry, pts = p
    t0 = parse_time(row.get("t0"))
    age_h = (now - t0).total_seconds() / 3600.0
    window = [price for hours, price in pts if hours <= 24.5]
    p1 = _near(pts, 1.0, 0.5) if age_h >= 1.5 else None
    p24 = _near(pts, 24.0, 2.0) if age_h >= 24 else None
    low = min(window + [entry])
    high = max(window + [entry])
    return {
        "chg_1h_pct": None if p1 is None else (p1 / entry - 1) * 100.0,
        "chg_24h_pct": None if p24 is None else (p24 / entry - 1) * 100.0,
        "max_drawdown_pct": (low / entry - 1) * 100.0,
        "max_gain_pct": (high / entry - 1) * 100.0,
        "rug": low <= entry * (1 - T["rug_drop_pct"] / 100.0),
        "doubled": high >= entry * 2.0,
        "complete_24h": p24 is not None,
        "n_snaps": len(window),
    }


def _median(values):
    values = sorted(v for v in values if v is not None)
    if not values:
        return None
    mid = len(values) // 2
    return values[mid] if len(values) % 2 else (values[mid - 1] + values[mid]) / 2.0


def _group(rows_out):
    n = len(rows_out)
    done = [o for _r, o in rows_out if o and o["complete_24h"]]
    seen1 = [o for _r, o in rows_out if o and o["chg_1h_pct"] is not None]
    return {
        "n": n,
        "n_with_1h": len(seen1),
        "n_with_24h": len(done),
        "median_1h_pct": _median([o["chg_1h_pct"] for o in seen1]),
        "median_24h_pct": _median([o["chg_24h_pct"] for o in done]),
        "rug_rate_pct": None if not done else 100.0 * sum(1 for o in done if o["rug"]) / len(done),
        "doubled_pct": None if not done else 100.0 * sum(1 for o in done if o["doubled"]) / len(done),
        "note": "too few to trust" if len(done) < 30 else "",
    }


def entries(rows):
    """One row per coin per 24h window, final verdicts only (matches how memescan opens one card per coin)."""
    out = []
    last = {}
    for row in sorted(rows, key=lambda r: str(r.get("t0"))):
        if row.get("shadow_verdict") not in ("pass", "reject", "no_data"):
            continue
        when = parse_time(row.get("t0"))
        prev = last.get(row.get("mint"))
        if prev is not None and when is not None and (when - prev).total_seconds() < 24 * 3600:
            continue
        last[row.get("mint")] = when
        out.append(row)
    return out


def write_summary():
    now = utc_now()
    rows = entries(store.read_jsonl("shadow_verdicts.jsonl"))
    snaps = {}
    for snap in store.read_jsonl("snapshots.jsonl"):
        snaps.setdefault(snap.get("mint"), []).append(snap)
    graded = {(g.get("mint"), g.get("t0")): g for g in store.read_jsonl("graded.jsonl")}
    paired = [(r, outcome(r, snaps, now)) for r in rows]
    by_shadow, by_current, cross, reasons = {}, {}, {}, {}
    plan_nets = {}
    for r, o in paired:
        by_shadow.setdefault(r["shadow_verdict"], []).append((r, o))
        by_current.setdefault(r.get("current_verdict") or "n/a", []).append((r, o))
        cross.setdefault("%s | %s" % (r.get("current_verdict") or "n/a", r["shadow_verdict"]), []).append((r, o))
        if r["shadow_verdict"] == "reject":
            key = "%s: %s" % (r.get("first_red"), (r.get("reason") or "").split(" (")[0])
            reasons.setdefault(r.get("first_red") or "?", []).append((r, o))
        g = graded.get((r.get("mint"), r.get("t0")))
        if g and isinstance(g.get("net_return"), (int, float)):
            plan_nets.setdefault(r["shadow_verdict"], []).append(g["net_return"])
    summary = {
        "label": LABEL,
        "category": CATEGORY,
        "why": WHY,
        "started": STARTED,
        "generated_at": iso(now),
        "paper_only": True,
        "entries": len(rows),
        "by_shadow_verdict": {k: _group(v) for k, v in sorted(by_shadow.items())},
        "by_current_verdict": {k: _group(v) for k, v in sorted(by_current.items())},
        "current_vs_shadow": {k: _group(v) for k, v in sorted(cross.items())},
        "reject_by_first_red": {k: _group(v) for k, v in sorted(reasons.items())},
        "median_plan_net_return_by_shadow": {k: _median(v) for k, v in plan_nets.items()},
        "not_implemented": NOT_IMPLEMENTED,
        "rule_notes": {
            "roundtrip_loss_red_pct": ROUNDTRIP_LOSS_RED_PCT,
            "thresholds": T,
        },
    }
    store.write_json("shadow_summary.json", summary)
    # Our own rug list (used by the dev-history check): coins that fell 80%+ in their first 24h.
    rugs = {}
    old = store.read_json("shadow_rugs.json") or {}
    rugs.update(old.get("rugs") or {})
    for r, o in paired:
        if o and o["rug"] and r.get("creator"):
            rugs[r["mint"]] = {"creator": r["creator"], "t": r["t0"]}
    store.write_json("shadow_rugs.json", {"rugs": rugs, "note": "coins that fell 80%+ within 24h of a shadow entry"})
    return summary


def main():
    summary = write_summary()
    counts = {k: v["n"] for k, v in summary["by_shadow_verdict"].items()}
    print("memescan shadow summary: %s entries. by shadow verdict %s" % (summary["entries"], counts))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
