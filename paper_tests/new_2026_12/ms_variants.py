"""MS-X1 / MS-R1 cards (memescan exit variant and red-market overlay). PAPER ONLY.

Rules frozen in MS-PREREG/PREREGISTRATION.md (sha256 10e9d5ec...88d9). The numbers come from
memescan/variants.py, which the memescan box runner runs every cycle and writes to
memescan/data/variants_summary.json and variants_trades.json. This module only READS those files
(no network, never writes memescan/data) and writes the card folders MS-X1 and MS-R1 in the same
shape as the other Dec 2026 experiments (META / backtest_stats / equity_backtest / forward/*).
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from common import CAPITAL, write_csv, write_json

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
DATA = ROOT / "memescan" / "data"
PREREG_SHA = "10e9d5eca889ce1caa9a49b40d9c03b434437f4e47753de58a34223e437888d9"
EXPERIMENT_LABEL = "New experiment, started December 5, 2026"
FORWARD_START = "2026-12-06"
SOURCE = "https://x.com/savipww/status/2129160859343839409"
INSPIRED = ("Numbers copied from a public 18-page X post by @savipww (pages 1 and 11); not endorsed by the author. "
            "The post's profit claims, signup link, fomo login, live trading and perps are not used.")
MS_IDS = ("MS-X1", "MS-R1")
CAVEAT_SHORT = ("Small, correlated, short sample; saved prints about every 15 minutes, not ticks; "
                "memecoin paper results only, never a signal.")


def _pct(x, d=1):
    return "n/a" if x is None else f"{100 * x:+.{d}f}%"


def _usd(x):
    return "n/a" if x is None else f"{'-' if x < 0 else ''}${abs(x):,.0f}"


def _load():
    sp, tp = DATA / "variants_summary.json", DATA / "variants_trades.json"
    if not sp.exists() or not tp.exists():
        return None, []
    return json.loads(sp.read_text()), json.loads(tp.read_text())


META_BASE = {
    "category": "Memecoin Bot Strategy",
    "family": "Memecoin Bot Strategy",
    "source": SOURCE,
    "sources": [SOURCE],
    "benchmarks": ["Current memescan grade plan, same entries and tickets"],
    "fee_per_side": 0.0175,
    "comparisons_note": "comparison only, not a pick",
    "experiment_label": EXPERIMENT_LABEL,
    "forward_start": FORWARD_START,
    "capital": CAPITAL,
    "desk_dd_limit": 0.1,
    "viral_prompt_check": False,
    "viral_claim_check": False,
    "badge": "New experiment",
    "claims_vs_reality": None,
    "preregistration_sha256": PREREG_SHA,
}

COMMON_RULES = [
    "Entries: the same memescan paper cards the current grade plan uses (every card in memescan/data/cards.jsonl, entry at the card's t0 price). No coin is added, dropped or filtered. This does not touch or copy the shadow filter.",
    "Baseline = the current memescan grade plan: stop 25% below entry, sell half at +100%, trail the rest 35% from the peak, sell the rest if still under +5% at 45 minutes, otherwise at the 24h print. Costs 1.5% slippage + 0.25% fee per side. Prints through a level fill at the print.",
    "Ticket: $100 per full-size trade on a notional $10,000 book (1%); no cash limit modeled. Equity = $10,000 + realized trade P&L by UTC exit date. Max drawdown is the worst peak-to-trough of that curve.",
    "Two sets: HISTORICAL REPLAY (cards opened before 2026-12-06 00:00 UTC; descriptive only because baseline outcomes were already visible) and FORWARD (cards opened from 2026-12-06 00:00 UTC, scored once the 24h path is complete). Only the forward set counts.",
    "Status stays research-only until the FORWARD set has at least 30 completed trades, max drawdown no better than -10% of the book, and net P&L above 0. The historical replay can never make it eligible.",
    "Paper only: no keys, wallets, sessions, orders or leverage; no vol-sizing or vol-brake. Free public data only. Rules frozen by sha256 " + PREREG_SHA + " before any scoring (MS-PREREG/PREREGISTRATION.md).",
]

X1_RULES = [
    "MS-X1 changes exactly three exits: (1) trail the remainder 40% from the peak after the +100% sell-half (baseline 35%); (2) dead money at 3 hours: not at +100% and still under +5% on a print at or after 3h means sell the rest (baseline 45 minutes); (3) liquidity pulled: a print whose liquidity is 20% or less of the previous recorded liquidity (a drop of 80% or more; 0 counts; previous value at most 2h old) sells everything left at that print's price.",
    "Unchanged: the 25% stop, sell half at 2x, costs, fills. A missing liquidity value switches rule (3) off for that print; nothing is inferred.",
    "Liquidity limit: snapshots saved before Dec 5, 2026 carry no liquidity, so rule (3) cannot fire in the historical replay and counts only in the forward set.",
]

R1_RULES = [
    "MS-R1 keeps the baseline entries and exits and changes only size and a cap. At each card's t0 the market is RED if BTC 1h <= -2.5%, SOL 1h <= -4%, BTC or SOL 4h <= -7%, or Fear & Greed <= 20. Only candles already closed before t0 are used (Coinbase Exchange public BTC-USD / SOL-USD hourly; alternative.me daily Fear & Greed).",
    "In RED: half-size ticket ($50) and the entry is skipped if any overlay trade is still open. Not RED: full ticket ($100), no cap. Missing regime data counts as RED. Skipped entries are listed in the results with what the baseline made on them.",
    "Secondary view (shown, not the headline): the same overlay without the Fear & Greed trigger, because Fear & Greed has been 19 or lower every day since Nov 22, 2026 and marks every historical entry RED by itself.",
    "Quiet mode (fewer than 15 graduations an hour: max 1 open) is NOT IMPLEMENTED: memescan does not record hourly pump.fun graduations, and no proxy is invented.",
]


def _curve_rows(curves: dict, key: str, start: str | None, end: str | None):
    """Merge a strategy curve and the baseline curve onto one date axis, forward-filling flat equity."""
    a = {r["date"]: r["equity"] for r in curves.get(key, [])}
    b = {r["date"]: r["equity"] for r in curves.get("baseline", [])}
    dates = sorted(set(a) | set(b))
    if start and start not in dates:
        dates = sorted(set(dates) | {start})
    if end and end not in dates:
        dates = sorted(set(dates) | {end})
    rows = []
    ea = eb = CAPITAL
    for d in dates:
        ea = a.get(d, ea)
        eb = b.get(d, eb)
        rows.append({"date": d, "equity": round(ea, 2), "benchmark_baseline": round(eb, 2), "holding": "CASH"})
    return rows


def _hist_stats(summary: dict, key: str, rows_hist: list[dict]) -> dict:
    m = summary["sets"]["historical"][key]
    base = summary["sets"]["historical"]["baseline"]
    n = m.get("n", 0)
    first = min((r["t0"] for r in rows_hist), default=None)
    last = max((r["t0"] for r in rows_hist), default=None)
    stats = {
        "label": "Historical replay on existing memescan snapshots, not forward results",
        "start": first[:10] if first else None, "end": last[:10] if last else None,
        "trades": n, "win_rate": m.get("win_rate"), "average_trade": (m.get("total_pnl_usd") / n) if n else None,
        "avg_trade_return": m.get("mean_net"), "median_trade_return": m.get("median_net"),
        "worst_trade_return": m.get("worst_net"), "best_trade_return": m.get("best_net"),
        "total_return": m.get("book_return"), "max_drawdown": m.get("max_drawdown"),
        "over_10pct_dd": (m.get("max_drawdown") is not None and m["max_drawdown"] < -0.10),
        "cagr": None, "sharpe": None, "deflated_sharpe": None,
        "benchmark_baseline_total_return": base.get("book_return"),
        "benchmark_baseline_max_drawdown": base.get("max_drawdown"),
        "benchmark_gap": (m.get("book_return") - base.get("book_return")) if n and base.get("n") else None,
        "data_source": "memescan snapshots.jsonl (DexScreener prints, about 15 min apart); regime from Coinbase Exchange public hourly candles and alternative.me",
        "frozen": False,
        "preregistration_sha256": PREREG_SHA,
    }
    return stats


def run_ms(sid: str) -> dict:
    folder = HERE / sid
    summary, rows = _load()
    now_day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    key = "ms_x1" if sid == "MS-X1" else "ms_r1"
    is_x = sid == "MS-X1"
    name = ("Memecoin Exit Variant: 40% Trail, 3-Hour Dead Money, Liquidity Pull" if is_x
            else "Memecoin Red-Market Overlay: Half Size, One Open")
    display = "Memecoin Exit Variant" if is_x else "Memecoin Red-Market Overlay"
    why = (
        "A public 18-page Grok Bot trading-desk X post (https://x.com/savipww/status/2129160859343839409) changed three exit numbers from the plan memescan already paper-tests: a 40% trail, a 3-hour dead-money cutoff and a sell when liquidity is pulled. We would rather measure those numbers on SIFT's own paper entries than take a one-night chart on trust. "
        if is_x else
        "The same public 18-page X post (https://x.com/savipww/status/2129160859343839409) halves size and allows one open position when BTC or SOL is falling or Fear & Greed is low. It is a no-leverage risk rule SIFT did not test yet, so we apply it to the same memescan paper entries and compare against the current grade plan. "
    ) + INSPIRED
    if summary is None:
        stats = {"label": "Historical replay not available yet", "trades": 0, "max_drawdown": None, "over_10pct_dd": False,
                 "preregistration_sha256": PREREG_SHA, "eligibility": "research-only"}
        fwd_rows, trades, status = [], [], "Awaiting first mark"
        why_fail = "Waiting for the first memescan runner pass that writes memescan/data/variants_summary.json."
        note = "Research-only. " + CAVEAT_SHORT
        hist_rows: list[dict] = []
        elig = ("research-only", "no data yet")
        fwd_m = {}
    else:
        hist_rows = [r for r in rows if r["set"] == "historical"]
        stats = _hist_stats(summary, key, hist_rows)
        elig = (summary["eligibility"][key]["status"], summary["eligibility"][key]["reason"])
        stats["eligibility"], stats["eligibility_reason"] = elig
        h = summary["sets"]["historical"]
        f = summary["sets"]["forward"]
        hm, hb = h[key], h["baseline"]
        fwd_m = f[key]
        fwd_rows = []
        for r in sorted((r for r in rows if r["set"] == "forward"), key=lambda r: r["x1_exit_s" if is_x else "base_exit_s"]):
            if is_x:
                ticket, net, exit_s, reason, mid = 100.0, r["x1_net"], r["x1_exit_s"], r["x1_reason"], r.get("x1_fill_mid")
            else:
                act = r.get("r1_action")
                if act in (None, "skipped"):
                    continue
                ticket = 50.0 if act == "half" else 100.0
                net, exit_s, reason, mid = r["base_net"], r["base_exit_s"], r["base_reason"], r.get("base_fill_mid")
            fwd_rows.append({
                "timestamp": datetime.fromtimestamp(exit_s, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "side": "SELL", "symbol": r.get("symbol") or r["mint"][:6], "price": mid, "qty": None, "fees": None,
                "pnl": round(ticket * net, 4), "reason": f"{reason}; ${ticket:.0f} ticket; return {net * 100:+.1f}% after costs",
            })
        trades = fwd_rows
        n_fwd = fwd_m.get("n", 0)
        status = "Awaiting first mark" if n_fwd == 0 else "Collecting forward trades"
        if is_x:
            why_fail = (
                f"Historical replay, {hm.get('n', 0)} cards ({stats['start']} to {stats['end']}): MS-X1 {_usd(hm.get('total_pnl_usd'))} "
                f"({_pct(hm.get('book_return'))} of the book, max drawdown {_pct(hm.get('max_drawdown'))}, win rate {100 * (hm.get('win_rate') or 0):.0f}%) versus the current grade plan "
                f"{_usd(hb.get('total_pnl_usd'))} ({_pct(hb.get('book_return'))}, max drawdown {_pct(hb.get('max_drawdown'))}) on the same entries; "
                f"{h['x1_vs_baseline']['cards_with_different_result']} cards differ and the change is {_usd(h['x1_vs_baseline']['pnl_difference_usd'])} in total. "
                f"The liquidity-pull exit could not fire in the replay ({summary['data']['snapshots_with_liquidity']} of {summary['data']['snapshots_total']} saved prints carry liquidity). "
                f"Forward: {n_fwd} completed trades so far (30 needed). Label: research-only ({elig[1]}). {CAVEAT_SHORT}"
            )
        else:
            po = h["ms_r1_price_only"]
            why_fail = (
                f"Historical replay, {hm.get('cards', h['cards'])} cards: Fear & Greed was 19 or lower all period, so every entry was RED; the overlay took {hm.get('n', 0)} trades "
                f"at half size and skipped {hm.get('skipped', 0)} ({_usd(hm.get('total_pnl_usd'))}, {_pct(hm.get('book_return'))} of the book, max drawdown {_pct(hm.get('max_drawdown'))}) versus the current grade plan "
                f"{_usd(hb.get('total_pnl_usd'))} ({_pct(hb.get('book_return'))}, max drawdown {_pct(hb.get('max_drawdown'))}). It mostly loses less by trading less: median trade {_pct(hm.get('median_net'))} "
                f"versus {_pct(hb.get('median_net'))} for the baseline, and the skipped entries made {_usd(hm.get('baseline_pnl_on_skipped_usd'))} under the baseline. "
                f"Price-triggers-only view: RED on {po.get('red_cards', 0)} of {h['cards']} cards, {_usd(po.get('total_pnl_usd'))}, max drawdown {_pct(po.get('max_drawdown'))}. "
                f"Forward: {n_fwd} completed trades so far (30 needed). Label: research-only ({elig[1]}). Quiet mode is not implemented. {CAVEAT_SHORT}"
            )
        note = f"Research-only under SIFT's 10% drawdown rule. {CAVEAT_SHORT} " + INSPIRED

    meta = dict(META_BASE)
    meta.update({
        "id": sid, "name": name, "display_name": display, "why": why, "why_fail": why_fail,
        "rules": (X1_RULES if is_x else R1_RULES) + COMMON_RULES, "note": note, "eligibility": elig[0],
    })
    write_json(folder / "META.json", meta)
    write_json(folder / "backtest_stats.json", stats)

    gen_day = (summary or {}).get("generated_at", now_day)[:10]
    end_day = max(now_day, gen_day, FORWARD_START)
    set_curves = (summary or {}).get("curves", {})
    first_day = (min((r["t0"] for r in hist_rows), default="")[:10]) or None
    hist_curve = [r for r in _curve_rows(set_curves.get("historical", {}), key, first_day, None) if r["date"] < FORWARD_START] if summary else []
    write_csv(folder / "equity_backtest.csv", hist_curve, fieldnames=["date", "equity", "benchmark_baseline", "holding"])
    frows = [r for r in _curve_rows(set_curves.get("forward", {}), key, FORWARD_START, end_day) if FORWARD_START <= r["date"] <= end_day]
    write_csv(folder / "forward" / "equity.csv", frows, fieldnames=["date", "equity", "benchmark_baseline", "holding"])
    write_csv(folder / "forward" / "trades.csv", trades,
              fieldnames=["timestamp", "side", "symbol", "price", "qty", "fees", "pnl", "reason"])
    equity = frows[-1]["equity"] if frows else CAPITAL
    state = {
        "id": sid, "cash": equity, "positions": {}, "as_of": frows[-1]["date"] if frows else FORWARD_START,
        "experiment_label": EXPERIMENT_LABEL, "last_signal": "none", "exposure": 0.0,
        "pending_buys": [], "pending_sells": {}, "idle_cash_income": 0.0, "status": status,
        "forward_trades": len(trades),
        "last_decision": {"holding": ["CASH"], "cash": equity,
                          "note": (f"Scored from memescan prints; {len(trades)} completed forward trades so far (30 needed). "
                                   f"Status {elig[0]}: {elig[1]}.")},
    }
    write_json(folder / "forward" / "state.json", state)
    return {"meta": meta, "stats": stats, "forward": frows[-1] if frows else {"equity": CAPITAL}, "state": state}
