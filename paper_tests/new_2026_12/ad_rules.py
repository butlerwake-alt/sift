"""AD-1 / AD-2 Alpha Doctrine-inspired BTC paper experiments. PAPER ONLY. No keys, no orders.

Rules are frozen in AD-PREREG/PREREGISTRATION.md (sha256 9bcfd72a...aea8). No tuning.
  AD-1  : enter at the next open after a daily close >= 30% below the trailing 90-close high; exit on
          close >= 50-day SMA, a 15% close-basis stop, or a 365-day max hold. One entry per drop episode.
  AD-2A-D: enter at the next Monday open after the 7th consecutive red weekly candle; hold 4/13/26/52 weeks.
  AD-2E : same entry; exit at the Monday open after the first weekly close above the streak's start level
          (52-week cap).
  All: BTC-USD Coinbase daily (UTC), long-only spot, 100% of equity, $10,000, cash earns 0,
       0.375% fee+slippage per side, 15% stop (close basis, fill at next open).

`python3 ad_rules.py --backtest` writes the frozen backtest panel ONCE (refuses to overwrite).
`run_ad(sid)` (used by update_daily.py) replays the forward book from 2026-12-05 on completed bars only.
"""
from __future__ import annotations

import json
import statistics
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from common import (
    CAPITAL,
    CRYPTO_FEE,
    cagr,
    fetch_coinbase_daily,
    max_drawdown,
    sharpe_ratio,
    summarize_backtest,
    write_csv,
    write_json,
)

HERE = Path(__file__).resolve().parent
PREREG_SHA = "9bcfd72a7d71153bad56ec776d08422f5d8fc5347a8ec48abe6391293417aea8"

FEE = CRYPTO_FEE  # 0.375% per side
STOP = 0.15
DIST_TRIGGER = -0.30
HIGH_WIN = 90
SMA_WIN = 50
DATA_START = date(2015, 7, 20)
BACKTEST_END = date(2026, 12, 4)
FORWARD_START = date(2026, 12, 5)
EXPERIMENT_LABEL = "New experiment, started December 5, 2026"
SRC_1 = "https://x.com/AlphaDoctrine_x/status/2125550953457746195"
SRC_2 = "https://x.com/AlphaDoctrine_x/status/2125896033615954426"
INSPIRED = "Inspired by public commentary from Alpha Doctrine on X; not endorsed by them. Their posts give no exit, size or stop, so those are SIFT's own frozen rules."

VARIANTS = {
    "AD-1": dict(kind="ad1", hold_days=365, name="30% Off the 3-Month High (BTC)", display="30% Off the 3-Month High"),
    "AD-2A": dict(kind="ad2", hold_days=28, name="7 Red Weeks, hold 4 weeks (BTC)", display="7 Red Weeks · 4-week hold"),
    "AD-2B": dict(kind="ad2", hold_days=91, name="7 Red Weeks, hold 13 weeks (BTC)", display="7 Red Weeks · 13-week hold"),
    "AD-2C": dict(kind="ad2", hold_days=182, name="7 Red Weeks, hold 26 weeks (BTC)", display="7 Red Weeks · 26-week hold"),
    "AD-2D": dict(kind="ad2", hold_days=364, name="7 Red Weeks, hold 52 weeks (BTC)", display="7 Red Weeks · 52-week hold"),
    "AD-2E": dict(kind="ad2", hold_days=364, reclaim=True, name="7 Red Weeks, exit on reclaim (BTC)", display="7 Red Weeks · exit on reclaim"),
}


# ------------------------------------------------------------------ indicators
def prepare(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df["high90"] = df["Close"].rolling(HIGH_WIN).max()
    df["dist"] = df["Close"] / df["high90"] - 1.0
    df["sma50"] = df["Close"].rolling(SMA_WIN).mean()
    return df


def weekly_events(df: pd.DataFrame) -> dict[str, dict]:
    """Per completed Sunday: {streak, start_level, week_open, week_close, red}. Weeks are Mon..Sun UTC."""
    idx = pd.DatetimeIndex(df.index)
    wk = idx - pd.to_timedelta(idx.dayofweek, unit="D")
    g = df.assign(_wk=wk).groupby("_wk")
    out: dict[str, dict] = {}
    streak, start_level = 0, None
    for wstart, grp in g:
        if len(grp) < 7 or pd.Timestamp(grp.index[-1]).dayofweek != 6 or pd.Timestamp(grp.index[0]).dayofweek != 0:
            continue
        wopen = float(grp["Open"].iloc[0])
        wclose = float(grp["Close"].iloc[-1])
        red = wclose < wopen
        if red:
            if streak == 0:
                start_level = wopen
            streak += 1
        else:
            streak, start_level = 0, None
        out[str(pd.Timestamp(grp.index[-1]).date())] = {
            "streak": streak, "start_level": start_level, "week_open": wopen, "week_close": wclose, "red": red,
        }
    return out


# ------------------------------------------------------------------ engine
def simulate(
    df: pd.DataFrame,
    wk: dict[str, dict],
    sid: str,
    *,
    eval_start: date,
    eval_end: date,
    stop: bool = True,
    capital: float = CAPITAL,
) -> tuple[list[dict], list[dict], dict]:
    """Signal on close t -> fill at open t+1. Marks at closes. Returns (equity rows, trades, state)."""
    v = VARIANTS[sid]
    dates = [d for d in df.index if eval_start <= d.date() <= eval_end]
    O = df["Open"]; C = df["Close"]
    cash = capital
    units = 0.0
    entry_px = entry_day = None
    entry_basis = 0.0
    start_level = None
    pending_buy = False
    pending_sell: str | None = None
    pending_meta: dict = {}
    armed = True
    rows: list[dict] = []
    trades: list[dict] = []
    trade_returns: list[float] = []
    fees_paid = 0.0
    b_units = 0.0
    b0_close = None
    last_signal_note = ""

    for i, d in enumerate(dates):
        dd = d.date()
        op = float(O.loc[d]); cl = float(C.loc[d])
        # --- fills at today's open ---
        if pending_sell and units > 0:
            proceeds = units * op
            fee = proceeds * FEE
            cash += proceeds - fee
            fees_paid += fee
            pnl = proceeds - fee - entry_basis
            trades.append({"date": str(dd), "side": "SELL", "symbol": "BTC", "price": round(op, 2), "qty": units,
                           "fees": round(fee, 4), "pnl": round(pnl, 2), "reason": pending_sell})
            trade_returns.append(pnl / entry_basis)
            units = 0.0; entry_px = entry_day = None; start_level = None
            armed = False
        pending_sell = None
        if pending_buy and units == 0 and cash > 0:
            fee = cash * FEE
            units = (cash - fee) / op
            entry_basis = cash
            fees_paid += fee
            trades.append({"date": str(dd), "side": "BUY", "symbol": "BTC", "price": round(op, 2), "qty": units,
                           "fees": round(fee, 4), "pnl": None, "reason": pending_meta.get("reason", "")})
            cash = 0.0
            entry_px = op; entry_day = dd; start_level = pending_meta.get("start_level")
        pending_buy = False
        # benchmark: buy-and-hold bought at the open after the first date
        if i == 1:
            b_units = capital * (1 - FEE) / op
        bench = capital if i == 0 else b_units * cl
        eq = cash + units * cl
        rows.append({"date": str(dd), "equity": round(eq, 2), "benchmark_btc": round(bench, 2),
                     "holding": "BTC" if units > 0 else "CASH"})

        # --- signals on today's close (for next open) ---
        r = df.loc[d]
        dist = float(r["dist"]) if not pd.isna(r["dist"]) else None
        if v["kind"] == "ad1" and dist is not None and dist > DIST_TRIGGER:
            armed = True
        if units > 0:
            reason = None
            if stop and cl <= entry_px * (1 - STOP):
                reason = "15% stop (close at or below 85% of entry)"
            elif v["kind"] == "ad1" and not pd.isna(r["sma50"]) and cl >= float(r["sma50"]):
                reason = "close back at or above the 50-day SMA"
            elif v.get("reclaim") and str(dd) in wk and dd >= entry_day and start_level is not None \
                    and wk[str(dd)]["week_close"] > start_level:
                reason = "weekly close back above the streak start level"
            elif (dd - entry_day).days >= v["hold_days"] - 1:
                reason = f"{v['hold_days']}-day time exit"
            if reason:
                pending_sell = reason
        elif not pending_sell:
            if v["kind"] == "ad1":
                if armed and dist is not None and dist <= DIST_TRIGGER and not pd.isna(r["high90"]):
                    pending_buy = True
                    pending_meta = {"reason": "close 30% or more below the 90-day high close"}
            else:
                w = wk.get(str(dd))
                if w and w["streak"] == 7:
                    pending_buy = True
                    pending_meta = {"reason": "7th consecutive red weekly candle", "start_level": w["start_level"]}

    last = df.loc[dates[-1]] if dates else None
    state = {
        "cash": round(cash, 2), "units": units, "entry_price": entry_px,
        "entry_date": str(entry_day) if entry_day else None, "start_level": start_level, "armed": armed,
        "pending_buy": pending_buy, "pending_sell": pending_sell, "fees_paid": round(fees_paid, 2),
    }
    return rows, trades, {"state": state, "trade_returns": trade_returns, "fees_paid": fees_paid}


def live_snapshot(df: pd.DataFrame, wk: dict[str, dict]) -> dict:
    r = df.iloc[-1]
    sundays = sorted(wk)
    lw = wk[sundays[-1]] if sundays else {}
    return {
        "last_bar": str(pd.Timestamp(df.index[-1]).date()),
        "close": float(r["Close"]),
        "high90_close": float(r["high90"]),
        "dist_from_90d_high": float(r["dist"]),
        "sma50": float(r["sma50"]),
        "last_complete_week": sundays[-1] if sundays else None,
        "red_streak": int(lw.get("streak", 0)),
        "streak_start_level": lw.get("start_level"),
    }


# ------------------------------------------------------------------ stats
def _bench_stats(rows: list[dict]) -> dict:
    s = pd.Series({pd.Timestamp(r["date"]): r["benchmark_btc"] for r in rows})
    return {
        "benchmark_btc_total_return": float(s.iloc[-1] / s.iloc[0] - 1),
        "benchmark_btc_cagr": cagr(s, 365),
        "benchmark_btc_max_drawdown": max_drawdown(s),
        "benchmark_btc_sharpe": sharpe_ratio(s.pct_change().fillna(0), 365),
    }


def make_stats(rows, trades, extra, *, end: date) -> dict:
    eq = pd.Series({pd.Timestamp(r["date"]): r["equity"] for r in rows})
    closed = [t for t in trades if t.get("pnl") is not None]
    st = summarize_backtest(eq, closed, periods_per_year=365)
    tr = extra["trade_returns"]
    st.update(_bench_stats(rows))
    held = sum(1 for r in rows if r["holding"] != "CASH")
    st["time_in_market"] = held / len(rows) if rows else None
    st["fill_count"] = len(trades)
    st["turnover"] = float(sum(abs(float(t["price"]) * float(t["qty"])) for t in trades) / CAPITAL / 2.0) if trades else 0.0
    st["avg_trade_return"] = float(np.mean(tr)) if tr else None
    st["median_trade_return"] = float(statistics.median(tr)) if tr else None
    st["worst_trade_return"] = float(min(tr)) if tr else None
    st["best_trade_return"] = float(max(tr)) if tr else None
    st["fees_paid"] = round(extra["fees_paid"], 2)
    st["benchmark_gap"] = (st["total_return"] - st["benchmark_btc_total_return"]) if st.get("total_return") is not None else None
    st["data_source"] = "Coinbase Exchange public daily candles (BTC-USD)"
    st["end"] = end.isoformat()
    st["frozen"] = True
    st["preregistration_sha256"] = PREREG_SHA
    n = st["trades"]
    dd_ok = st["max_drawdown"] >= -0.10
    st["eligibility"] = "eligible" if (dd_ok and n >= 20) else "research-only"
    st["eligibility_reason"] = (
        f"max drawdown {st['max_drawdown']*100:.1f}% vs the 10% limit ({'within' if dd_ok else 'breached'}); "
        f"{n} closed trade{'s' if n != 1 else ''} vs 20 needed"
    )
    return st


# ------------------------------------------------------------------ data
def load_df() -> pd.DataFrame:
    return prepare(fetch_coinbase_daily("BTC-USD", DATA_START))


# ------------------------------------------------------------------ event study (diagnostic)
def event_study(df: pd.DataFrame, wk: dict[str, dict], eval_start: date, eval_end: date) -> dict:
    O = df["Open"]
    idxs = [d for d in df.index]
    pos = {d.date(): i for i, d in enumerate(idxs)}
    out: dict = {}

    def horizon_rets(fill_day: date) -> dict:
        res = {}
        i0 = pos.get(fill_day)
        if i0 is None:
            return res
        p0 = float(O.iloc[i0])
        for h in (30, 90, 180, 365):
            j = pos.get(fill_day + timedelta(days=h))
            if j is not None and idxs[j].date() <= eval_end:
                res[h] = float(O.iloc[j]) / p0 - 1
        return res

    ev1 = []
    dist_prev = df["dist"].shift(1)
    for d in idxs:
        dd = d.date()
        dist = df.loc[d, "dist"]
        if eval_start <= dd <= eval_end and not pd.isna(dist):
            pdist = dist_prev.loc[d]
            if dist <= DIST_TRIGGER and (not pd.isna(pdist)) and pdist > DIST_TRIGGER:
                fill = dd + timedelta(days=1)
                if fill <= eval_end:
                    ev1.append((str(dd), horizon_rets(fill)))
    ev2 = []
    for sun, w in sorted(wk.items()):
        sd = date.fromisoformat(sun)
        if eval_start <= sd <= eval_end and w["streak"] == 7:
            fill = sd + timedelta(days=1)
            if fill <= eval_end:
                ev2.append((sun, horizon_rets(fill)))

    def summarize(ev):
        s = {"events": len(ev), "dates": [e[0] for e in ev]}
        for h in (30, 90, 180, 365):
            vals = [e[1][h] for e in ev if h in e[1]]
            s[f"h{h}"] = {
                "n": len(vals),
                "share_higher": (sum(1 for x in vals if x > 0) / len(vals)) if vals else None,
                "median": float(statistics.median(vals)) if vals else None,
                "mean": float(np.mean(vals)) if vals else None,
                "worst": float(min(vals)) if vals else None,
            }
        return s

    out["AD-1_episode_starts"] = summarize(ev1)
    out["AD-2_seventh_red_week"] = summarize(ev2)
    return out


# ------------------------------------------------------------------ frozen backtest (run once)
def backtest_all(force: bool = False) -> dict:
    df = load_df()
    df = df[[d.date() <= BACKTEST_END for d in df.index]]
    wk = weekly_events(df)
    eval_start = df.index[HIGH_WIN - 1].date()
    results = {}
    nostop = {}
    for sid in VARIANTS:
        folder = HERE / sid
        if (folder / "backtest_stats.json").exists() and not force:
            raise SystemExit(f"{sid}: frozen backtest already exists; refusing to overwrite (use --force only for a new, labeled run).")
    for sid in VARIANTS:
        rows, trades, extra = simulate(df, wk, sid, eval_start=eval_start, eval_end=BACKTEST_END)
        st = make_stats(rows, trades, extra, end=BACKTEST_END)
        st["start"] = rows[0]["date"]
        results[sid] = (rows, trades, st)
        r2, t2, e2 = simulate(df, wk, sid, eval_start=eval_start, eval_end=BACKTEST_END, stop=False)
        nostop[sid] = make_stats(r2, t2, e2, end=BACKTEST_END)
        nostop[sid]["start"] = r2[0]["date"]
    ev = event_study(df, wk, eval_start, BACKTEST_END)
    snap = live_snapshot(df, wk)
    return {"results": results, "nostop": nostop, "events": ev, "snapshot": snap, "eval_start": str(eval_start)}


def _pct(x, d=1):
    return "n/a" if x is None else f"{x*100:+.{d}f}%"


def meta_for(sid: str, st: dict) -> dict:
    v = VARIANTS[sid]
    label = st["eligibility"]
    dd = st["max_drawdown"]
    if v["kind"] == "ad1":
        rules = [
            "Data: BTC-USD daily candles (Coinbase Exchange public API, UTC days). Long-only spot, 100% of a $10,000 paper book, cash earns 0. Paper only.",
            "Entry: when a daily close is at least 30% below the highest close of the last 90 days (including today), buy at the next day's open. One entry per drop episode: after an exit, wait for a close above the -30% line before re-arming.",
            "Exit (SIFT's own, frozen before results; Alpha Doctrine states none), first to happen on a close, fill at the next open: close at or above the 50-day SMA; or a fixed 15% stop (close at or below 85% of entry); or a 365-day maximum hold.",
            f"Costs: {FEE*100:.3f}% fee+slippage per side (SIFT's new-test standard). No leverage, no volatility sizing.",
            "Forward start 2026-12-05, book starts in cash; no backfilled history.",
        ]
        why = ("Alpha Doctrine's public X study of Bitcoin 30% below its 3-month high (" + SRC_1 + ") shows it has happened about two dozen times, "
               "a year later only about half were higher, the median return was negative, and price often fell much further first. "
               "We picked it to test the dip-buy idea with exact rules, fixed sizing, costs and the 10% drawdown limit instead of taking the chart on trust. " + INSPIRED)
    else:
        if v.get("reclaim"):
            ex = "Exit at the Monday open after the first weekly close strictly above the streak's starting level (the open of its first red week), with a 52-week safety cap."
        else:
            ex = f"Exit at the open {v['hold_days']//7} weeks ({v['hold_days']} days) after entry."
        rules = [
            "Data: BTC-USD daily candles (Coinbase Exchange, UTC), grouped into Monday-to-Sunday weekly candles. Red = weekly close below weekly open. Long-only spot, 100% of a $10,000 paper book, cash earns 0. Paper only.",
            "Entry: when the 7th consecutive red weekly candle completes (exactly the 7th, once per streak), buy at the next Monday's open. Triggers while holding are ignored.",
            ex + " Plus a fixed 15% stop on any daily close at or below 85% of entry (fill at the next open).",
            f"Costs: {FEE*100:.3f}% fee+slippage per side (SIFT's new-test standard). No leverage, no volatility sizing.",
            "This is one of five pre-registered hold variants of the same entry (4, 13, 26, 52 weeks and exit-on-reclaim); the cards are not ranked against each other. Forward start 2026-12-05, book starts in cash.",
        ]
        why = ("Alpha Doctrine's public X comparison of long losing streaks in Bitcoin (" + SRC_2 + ") shows seven red weekly candles in a row is not a bottom by itself. "
               "We picked it to put exact, pre-registered hold rules around the 'buy after 7 red weeks' idea and see how often it works after costs and a stop. " + INSPIRED)
    why_fail = (
        f"Historical backtest {st['start']} to {st['end']}: {st['trades']} closed trade{'s' if st['trades'] != 1 else ''}, win rate {('n/a' if st['win_rate'] is None else format(st['win_rate']*100,'.0f')+'%')}, "
        f"total return {_pct(st['total_return'],0)}, max drawdown {_pct(dd)} versus BTC buy-and-hold {_pct(st['benchmark_btc_total_return'],0)} / {_pct(st['benchmark_btc_max_drawdown'])}. "
        f"Label: {label} ({st['eligibility_reason']}). Few trades means little evidence, and a 15% stop on a volatile asset gets hit often. Tracker only, not a candidate for real money."
    )
    if v["kind"] == "ad2":
        why_fail += (" Only two 7-red-week streaks exist in SIFT's data (completed May 15, 2022 and Nov 22, 2026). The Nov 2026 trade is still open in the backtest, "
                     "marked at the Dec 4 close with its stop already triggered; the forward book started Dec 5 and did not take it, so it waits for the next streak "
                     "(a long wait is likely). Five hold variants look alike here because the 15% stop ended the 2022 trade at about four weeks.")
    else:
        why_fail += (" The drawdown is large even with the 15% stop because stops fill at the next open after crashes and each trade uses 100% of the book.")
    note = (f"{label.capitalize()} under SIFT's 10% drawdown rule (backtest max drawdown {_pct(dd)}, {st['trades']} closed trade{'s' if st['trades'] != 1 else ''}). "
            "Historical numbers are a new experiment, not original evidence. " + INSPIRED)
    return {
        "id": sid, "name": v["name"], "display_name": v["display"], "category": "Bot Strategy",
        "source": SRC_1 if v["kind"] == "ad1" else SRC_2,
        "sources": [SRC_1, SRC_2],
        "why": why, "why_fail": why_fail, "rules": rules,
        "benchmarks": ["BTC buy-and-hold"], "fee_per_side": FEE, "comparisons_note": "comparison only, not a pick",
        "family": "Bot Strategy", "experiment_label": EXPERIMENT_LABEL, "forward_start": FORWARD_START.isoformat(),
        "capital": CAPITAL, "desk_dd_limit": 0.10, "viral_prompt_check": False, "viral_claim_check": False,
        "badge": "New experiment", "note": note, "eligibility": label,
        "claims_vs_reality": None,
    }


def write_frozen(bt: dict) -> None:
    for sid, (rows, trades, st) in bt["results"].items():
        folder = HERE / sid
        write_json(folder / "META.json", meta_for(sid, st))
        write_json(folder / "backtest_stats.json", st)
        write_csv(folder / "equity_backtest.csv", rows, fieldnames=["date", "equity", "benchmark_btc", "holding"])
        write_csv(folder / "trades_backtest.csv", trades, fieldnames=["date", "side", "symbol", "price", "qty", "fees", "pnl", "reason"])


# ------------------------------------------------------------------ forward (daily, idempotent replay)
def run_ad(sid: str) -> dict:
    folder = HERE / sid
    meta = json.loads((folder / "META.json").read_text())
    stats = json.loads((folder / "backtest_stats.json").read_text())
    df = load_df()
    wk = weekly_events(df)
    last_complete = df.index[-1].date()
    snap = live_snapshot(df, wk)
    if last_complete < FORWARD_START:
        rows = [{"date": FORWARD_START.isoformat(), "equity": CAPITAL, "benchmark_btc": CAPITAL, "holding": "CASH"}]
        trades: list[dict] = []
        sim_state = {"cash": CAPITAL, "units": 0.0, "entry_price": None, "entry_date": None, "start_level": None,
                     "armed": True, "pending_buy": False, "pending_sell": None, "fees_paid": 0.0}
        as_of = FORWARD_START.isoformat()
    else:
        rows, trades, extra = simulate(df, wk, sid, eval_start=FORWARD_START, eval_end=last_complete)
        sim_state = extra["state"]
        as_of = rows[-1]["date"]
    for t in trades:
        t["timestamp"] = t.pop("date") + "T00:00:00Z"
    holding = sim_state["units"] > 0
    equity = rows[-1]["equity"]
    exposure = 0.0 if not holding else min(1.0, (equity - sim_state["cash"]) / equity) if equity else 0.0
    v = VARIANTS[sid]
    if v["kind"] == "ad1":
        live = (f"BTC close {snap['close']:,.0f} on {snap['last_bar']} is {snap['dist_from_90d_high']*100:.1f}% from its 90-day high close "
                f"({snap['high90_close']:,.0f}); the trigger is -30%.")
    else:
        n = snap["red_streak"]
        live = (f"Red weekly streak is {n} as of the week ending {snap['last_complete_week']}"
                + (" (already past the 7th candle, so no new entry until a green week resets the count)." if n >= 7 else f" ({7 - n} more red weeks in a row needed)."))
    if sim_state["pending_buy"]:
        decision = "Entry signal fired on the last close; the paper fill is recorded once the next daily bar completes."
    elif sim_state["pending_sell"]:
        decision = f"Exit signal ({sim_state['pending_sell']}); the paper fill is recorded once the next daily bar completes."
    elif holding:
        decision = f"Holding BTC since {sim_state['entry_date']}."
    else:
        decision = "No signal; in cash."
    state = {
        "id": sid, "cash": sim_state["cash"], "btc": sim_state["units"],
        "positions": ({"BTC": {"units": sim_state["units"], "entry_price": sim_state["entry_price"], "entry_date": sim_state["entry_date"]}} if holding else {}),
        "as_of": as_of, "experiment_label": EXPERIMENT_LABEL,
        "last_signal": "invested" if holding else "cash", "exposure": round(exposure, 4),
        "pending_buys": ["BTC"] if sim_state["pending_buy"] else [], "pending_sells": ({"BTC": sim_state["pending_sell"]} if sim_state["pending_sell"] else {}),
        "idle_cash_income": 0.0, "armed": sim_state["armed"], "start_level": sim_state["start_level"],
        "live_snapshot": snap,
        "last_decision": {"holding": ["BTC"] if holding else ["CASH"], "cash": sim_state["cash"], "note": f"{decision} {live}"},
    }
    write_csv(folder / "forward" / "equity.csv", rows, fieldnames=["date", "equity", "benchmark_btc", "holding"])
    write_csv(folder / "forward" / "trades.csv", trades,
              fieldnames=["timestamp", "side", "symbol", "price", "qty", "fees", "pnl", "reason"])
    write_json(folder / "forward" / "state.json", state)
    return {"meta": meta, "stats": stats, "forward": rows[-1], "state": state}


if __name__ == "__main__":
    if "--backtest" in sys.argv:
        bt = backtest_all(force="--force" in sys.argv)
        write_frozen(bt)
        out = HERE / "AD-PREREG"
        write_json(out / "diagnostics.json", {"no_stop": bt["nostop"], "event_study": bt["events"],
                                               "live_snapshot_at_backtest_end": bt["snapshot"], "eval_start": bt["eval_start"]})
        for sid, (_, _, st) in bt["results"].items():
            print(sid, st["trades"], st["win_rate"], round(st["total_return"], 3), round(st["max_drawdown"], 3), round(st["sharpe"], 2), st["eligibility"])
        print(json.dumps(bt["snapshot"], indent=1))
