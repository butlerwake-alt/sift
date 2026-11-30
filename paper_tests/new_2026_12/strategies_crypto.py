#!/usr/bin/env python3
"""B-NEW-5 Trend Rider; B-NEW-6 Bitcoin Pinch. Paper only."""
from __future__ import annotations

from datetime import date

import numpy as np
import pandas as pd

from common import (
    CAPITAL,
    CRYPTO_FEE,
    EXPERIMENT_LABEL,
    FORWARD_START,
    HERE,
    StrategyMeta,
    cagr,
    fetch_coinbase_daily,
    max_drawdown,
    sharpe_ratio,
    summarize_backtest,
    write_csv,
    write_json,
)
from b_new_6 import (  # noqa: E402
    is_month_open_bar,
    rebalance_btc_cash,
    run_b_new_6,
    target_btc_fraction,
)

BACKTEST_START = date(2020, 6, 1)
BACKTEST_END = date(2026, 11, 27)
DATA_START = date(2019, 1, 1)  # warm-up for 200-SMA / ATR
HOLDOUT_START = date(2023, 1, 1)
FEE = CRYPTO_FEE  # 0.375% — same as B-NEW-1
ATR_LEN = 14
BREAKOUT = 20
EXIT_LOW = 10
SMA_LEN = 200
STOP_MULT = 3.0
MAX_POS = 2
SLOT = 0.50


def _atr(df: pd.DataFrame, length: int = ATR_LEN) -> pd.Series:
    """Wilder ATR."""
    high, low, close = df["High"], df["Low"], df["Close"]
    prev = close.shift(1)
    tr = pd.concat([(high - low), (high - prev).abs(), (low - prev).abs()], axis=1).max(axis=1)
    atr = tr.copy()
    atr.iloc[: length - 1] = np.nan
    if len(tr) >= length:
        atr.iloc[length - 1] = tr.iloc[:length].mean()
        for i in range(length, len(tr)):
            atr.iloc[i] = (atr.iloc[i - 1] * (length - 1) + tr.iloc[i]) / length
    return atr


def _prepare(btc: pd.DataFrame, eth: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, pd.DatetimeIndex]:
    idx = btc.index.intersection(eth.index)
    btc = btc.loc[idx].copy()
    eth = eth.loc[idx].copy()
    for df in (btc, eth):
        df["SMA200"] = df["Close"].rolling(SMA_LEN).mean()
        df["HH20"] = df["High"].shift(1).rolling(BREAKOUT).max()
        df["LL10"] = df["Low"].shift(1).rolling(EXIT_LOW).min()
        df["ATR14"] = _atr(df, ATR_LEN)
    return btc, eth, idx


def _entry_signal(row: pd.Series) -> bool:
    if pd.isna(row["SMA200"]) or pd.isna(row["HH20"]):
        return False
    return bool(row["Close"] > row["HH20"] and row["Close"] > row["SMA200"])


def _exit_signal(row: pd.Series, stop: float | None) -> tuple[bool, str]:
    if pd.isna(row["LL10"]):
        return False, ""
    if row["Close"] < row["LL10"]:
        return True, "close below prior-10-day low"
    if stop is not None and row["Close"] < stop:
        return True, "trailing stop (HH close − 3×ATR14)"
    return False, ""


def _simulate(
    btc: pd.DataFrame,
    eth: pd.DataFrame,
    idx: pd.DatetimeIndex,
    *,
    start: date,
    end: date | None,
    capital: float = CAPITAL,
    forward: bool = False,
) -> tuple[list[dict], list[dict], dict]:
    """Signal on close i → fill at open i+1. Max 2 slots @ 50% equity. Cash earns 0."""
    coins = {"BTC": btc, "ETH": eth}
    cash = capital
    # pos[sym] = {units, entry_basis, stop, hi_close, entry_date}
    pos: dict[str, dict] = {}
    pending_buys: list[str] = []
    pending_sells: dict[str, str] = {}  # sym -> reason
    equity_rows: list[dict] = []
    trades: list[dict] = []
    idle_cash_income = 0.0

    dates = [d for d in idx if d.date() >= start and (end is None or d.date() <= end)]
    if not dates:
        state = {
            "cash": capital,
            "positions": {},
            "as_of": start.isoformat(),
            "experiment_label": EXPERIMENT_LABEL,
            "id": "B-NEW-5",
            "last_signal": "cash",
            "exposure": 0.0,
        }
        return (
            [{"date": start.isoformat(), "equity": capital, "benchmark_btc": capital, "benchmark_50_50": capital}],
            [],
            state,
        )

    first = dates[0]
    b0 = float(btc["Close"].loc[first])
    e0 = float(eth["Close"].loc[first])

    for i, d in enumerate(dates):
        # --- fills at today's open from prior close signals ---
        open_btc = float(btc["Open"].loc[d])
        open_eth = float(eth["Open"].loc[d])
        opens = {"BTC": open_btc, "ETH": open_eth}

        for sym, reason in list(pending_sells.items()):
            if sym not in pos:
                continue
            p = pos.pop(sym)
            px = opens[sym]
            proceeds = p["units"] * px
            fee = proceeds * FEE
            cash += proceeds - fee
            pnl = (proceeds - fee) - p["entry_basis"]
            row = {
                "date" if not forward else "timestamp": (str(d.date()) if not forward else d.isoformat() + "Z"),
                "side": "SELL",
                "symbol": sym,
                "price": round(px, 6),
                "qty": p["units"],
                "fees": round(fee, 4),
                "pnl": round(pnl, 2),
                "reason": reason,
            }
            trades.append(row)
        pending_sells.clear()

        # Mark equity before new buys so slot size uses current equity
        def mark_equity() -> float:
            eq = cash
            for s, p in pos.items():
                eq += p["units"] * float(coins[s]["Close"].loc[d])
            return eq

        # Pending buys: fill at open, 50% of equity per slot, max 2
        for sym in pending_buys:
            if sym in pos or len(pos) >= MAX_POS:
                continue
            eq_now = cash
            for s, p in pos.items():
                # use open for sizing mark of existing names
                eq_now += p["units"] * opens[s]
            slot_notional = eq_now * SLOT
            if slot_notional <= 0 or cash <= 0:
                continue
            spend_cap = min(cash, slot_notional)
            fee = spend_cap * FEE
            spend = spend_cap - fee
            px = opens[sym]
            if spend <= 0 or px <= 0:
                continue
            units = spend / px
            cash -= spend_cap
            # seed stop from prior bar ATR/close if available
            loc = idx.get_loc(d)
            prev = idx[loc - 1] if isinstance(loc, int) and loc >= 1 else d
            prev_close = float(coins[sym]["Close"].loc[prev])
            prev_atr = float(coins[sym]["ATR14"].loc[prev]) if not pd.isna(coins[sym]["ATR14"].loc[prev]) else 0.0
            stop = prev_close - STOP_MULT * prev_atr if prev_atr > 0 else None
            pos[sym] = {
                "units": units,
                "entry_basis": spend_cap,
                "stop": stop,
                "hi_close": prev_close,
                "entry_date": str(d.date()),
            }
            trades.append(
                {
                    "date" if not forward else "timestamp": (str(d.date()) if not forward else d.isoformat() + "Z"),
                    "side": "BUY",
                    "symbol": sym,
                    "price": round(px, 6),
                    "qty": units,
                    "fees": round(fee, 4),
                    "pnl": None if not forward else "",
                    "reason": "20-day high breakout above 200-SMA",
                }
            )
        pending_buys = []

        # --- end-of-day marks, stop ratchet, next-day signals ---
        close_btc = float(btc["Close"].loc[d])
        close_eth = float(eth["Close"].loc[d])
        closes = {"BTC": close_btc, "ETH": close_eth}
        eq = cash
        for sym, p in pos.items():
            eq += p["units"] * closes[sym]
            # ratchet trailing stop using today's close + ATR
            atr = coins[sym]["ATR14"].loc[d]
            if not pd.isna(atr) and atr > 0:
                p["hi_close"] = max(p["hi_close"], closes[sym])
                new_stop = p["hi_close"] - STOP_MULT * float(atr)
                if p["stop"] is None:
                    p["stop"] = new_stop
                else:
                    p["stop"] = max(p["stop"], new_stop)

        # Exit signals (for next open)
        for sym, p in list(pos.items()):
            row = coins[sym].loc[d]
            hit, reason = _exit_signal(row, p["stop"])
            if hit:
                pending_sells[sym] = reason

        # Entry signals for coins not held and not exiting (for next open)
        free_slots = MAX_POS - len(pos) + len(pending_sells)
        # After exits fill tomorrow, slots free then; for pending buys today we count current free after exits
        free_after = MAX_POS - (len(pos) - len(pending_sells))
        candidates = []
        for sym in ("BTC", "ETH"):
            if sym in pos and sym not in pending_sells:
                continue
            if _entry_signal(coins[sym].loc[d]):
                candidates.append(sym)
        for sym in candidates[:free_after]:
            if sym not in pending_buys:
                pending_buys.append(sym)

        equity_rows.append(
            {
                "date": str(d.date()),
                "equity": round(eq, 2),
                "benchmark_btc": round(capital * close_btc / b0, 2),
                "benchmark_50_50": round(
                    capital * (0.5 * close_btc / b0 + 0.5 * close_eth / e0), 2
                ),
                "holding": ",".join(sorted(pos.keys())) or "CASH",
            }
        )

    exposure = 0.0
    if equity_rows and equity_rows[-1]["equity"] > 0:
        exposure = max(0.0, 1.0 - cash / equity_rows[-1]["equity"])
    state = {
        "id": "B-NEW-5",
        "cash": round(cash, 2),
        "positions": {
            s: {
                "units": p["units"],
                "stop": p["stop"],
                "hi_close": p["hi_close"],
                "entry_date": p["entry_date"],
            }
            for s, p in pos.items()
        },
        "btc": pos["BTC"]["units"] if "BTC" in pos else 0.0,
        "eth": pos["ETH"]["units"] if "ETH" in pos else 0.0,
        "as_of": equity_rows[-1]["date"] if equity_rows else start.isoformat(),
        "experiment_label": EXPERIMENT_LABEL,
        "last_signal": "invested" if pos else "cash",
        "exposure": round(exposure, 4),
        "pending_buys": pending_buys,
        "pending_sells": pending_sells,
        "idle_cash_income": idle_cash_income,
        "last_decision": {
            "holding": sorted(pos.keys()) or ["CASH"],
            "cash": round(cash, 2),
            "pending_buys": pending_buys,
            "pending_sells": pending_sells,
            "note": "Signals on prior close; fills next open. Spot long-only.",
        },
    }
    return equity_rows, trades, state


def _split_stats(eq_s: pd.Series, trades: list[dict], start: date, end: date | None, label: str) -> dict:
    sl = eq_s.loc[str(start) : (str(end) if end else None)]
    if len(sl) < 5:
        return {"label": label, "n_days": int(len(sl))}
    closed = [
        t
        for t in trades
        if t.get("pnl") is not None
        and t.get("pnl") != ""
        and start.isoformat() <= str(t.get("date") or t.get("timestamp", ""))[:10] <= (end.isoformat() if end else "9999")
    ]
    st = summarize_backtest(sl, closed, periods_per_year=365)
    st["label"] = label
    return {
        "label": label,
        "start": str(sl.index[0].date()),
        "end": str(sl.index[-1].date()),
        "cagr": st["cagr"],
        "sharpe": st["sharpe"],
        "max_drawdown": st["max_drawdown"],
        "trades": st["trades"],
        "win_rate": st["win_rate"],
        "total_return": st["total_return"],
    }


def run_b_new_5() -> dict:
    meta = StrategyMeta(
        id="B-NEW-5",
        name="Trend Rider (daily, BTC+ETH)",
        display_name="Trend Rider",
        category="Bot Strategy",
        source="https://x.com/RohOnChain/status/2126660422359269434",
        why="Roan's viral 5-bot prompt claims a 'money printer' but gives no results. This tests its most rule-defined bot honestly on free data.",
        why_fail="Backtest max drawdown is about -32% (over the 10% limit). Out-of-sample 2023+ CAGR is only about 2% with Sharpe 0.2, versus BTC buy-and-hold at about 39%. Breakout rules whipsaw in ranges. Tracker only, not a candidate for real money.",
        rules=[
            "Universe: BTC-USD and ETH-USD spot only (Coinbase daily UTC bars).",
            "On each daily close: enter long a coin when close > highest high of the prior 20 days AND close > 200-day SMA of close.",
            "Exit when close < lowest low of the prior 10 days OR close < trailing stop at (highest close since entry − 3×ATR14); stop only ratchets up.",
            "Max 2 positions. Each new slot uses 50% of current equity (equal weight). No volatility sizing.",
            "Signals use the closed daily bar; paper fills at the next daily open.",
            f"Fee {FEE*100:.3f}% per side (same as B-NEW-1). Cash earns 0. Spot, long-only, no leverage. Paper only.",
        ],
        benchmarks=["BTC buy-and-hold", "50/50 BTC/ETH"],
        fee_per_side=FEE,
    )
    meta_public = meta.to_public()
    meta_public["claims_vs_reality"] = (
        "Claim: viral 'money printer' Trend Rider. Reality: recomputed daily BTC/ETH backtest "
        "lags BTC buy-and-hold out of sample and breaches the 10% drawdown limit."
    )

    btc = fetch_coinbase_daily("BTC-USD", DATA_START)
    eth = fetch_coinbase_daily("ETH-USD", DATA_START)
    btc, eth, idx = _prepare(btc, eth)

    equity, trades, _ = _simulate(btc, eth, idx, start=BACKTEST_START, end=BACKTEST_END, forward=False)
    eq_s = pd.Series({pd.Timestamp(r["date"]): r["equity"] for r in equity})
    closed = [t for t in trades if t.get("pnl") is not None]
    stats = summarize_backtest(eq_s, closed, periods_per_year=365)
    stats["start"] = BACKTEST_START.isoformat()
    stats["end"] = BACKTEST_END.isoformat()
    stats["data_source"] = "Coinbase Exchange public daily candles (BTC-USD, ETH-USD)"
    stats["holdout_start"] = HOLDOUT_START.isoformat()
    stats["holdout_end"] = BACKTEST_END.isoformat()
    held = sum(1 for r in equity if r.get("holding") not in (None, "CASH", ""))
    stats["time_in_market"] = held / len(equity) if equity else None
    stats["fill_count"] = len(trades)
    stats["turnover"] = float(
        sum(abs(float(t["price"]) * float(t["qty"])) for t in trades) / CAPITAL / 2.0
    ) if trades else 0.0

    # Benchmarks over same window
    btc_w = btc.loc[str(BACKTEST_START) : str(BACKTEST_END)]
    eth_w = eth.loc[str(BACKTEST_START) : str(BACKTEST_END)]
    btc_bh = CAPITAL * btc_w["Close"] / float(btc_w["Close"].iloc[0])
    mix = CAPITAL * (
        0.5 * btc_w["Close"] / float(btc_w["Close"].iloc[0])
        + 0.5 * eth_w["Close"] / float(eth_w["Close"].iloc[0])
    )
    stats["benchmark_btc_cagr"] = cagr(btc_bh, 365)
    stats["benchmark_btc_total_return"] = float(btc_bh.iloc[-1] / CAPITAL - 1)
    stats["benchmark_btc_max_drawdown"] = max_drawdown(btc_bh)
    stats["benchmark_btc_sharpe"] = sharpe_ratio(btc_bh.pct_change().fillna(0), 365)
    stats["benchmark_50_50_cagr"] = cagr(mix, 365)
    stats["benchmark_50_50_total_return"] = float(mix.iloc[-1] / CAPITAL - 1)
    stats["benchmark_50_50_max_drawdown"] = max_drawdown(mix)
    stats["benchmark_gap"] = float(stats["total_return"] - stats["benchmark_btc_total_return"]) if stats.get("total_return") is not None else None

    stats["in_sample"] = _split_stats(eq_s, trades, BACKTEST_START, date(2022, 12, 31), "In-sample before 2023")
    stats["out_of_sample"] = _split_stats(eq_s, trades, HOLDOUT_START, BACKTEST_END, "Out-of-sample from 2023")
    # OOS BTC BH for why_fail context
    btc_oos = btc_bh.loc[str(HOLDOUT_START) :]
    if len(btc_oos) > 5:
        stats["out_of_sample"]["benchmark_btc_cagr"] = cagr(btc_oos, 365)
        stats["out_of_sample"]["benchmark_btc_sharpe"] = sharpe_ratio(btc_oos.pct_change().fillna(0), 365)

    folder = HERE / "B-NEW-5"
    write_json(folder / "META.json", meta_public)
    write_json(folder / "backtest_stats.json", stats)
    write_csv(folder / "equity_backtest.csv", equity)
    write_csv(folder / "trades_backtest.csv", trades)

    # Forward: only completed UTC daily candles (exclude the in-progress day).
    from datetime import datetime, timezone, timedelta

    last_complete = datetime.now(timezone.utc).date() - timedelta(days=1)
    fwd_end = last_complete if last_complete >= FORWARD_START else None
    if fwd_end is None:
        fwd_eq, fwd_tr, state = [], [], {}
    else:
        fwd_eq, fwd_tr, state = _simulate(
            btc, eth, idx, start=FORWARD_START, end=fwd_end, forward=True
        )
    if not fwd_eq:
        last = idx[-1]
        # Confirm still below 200-SMA on last complete bar (expected cash start).
        last_btc = btc.loc[last]
        last_eth = eth.loc[last]
        note = (
            f"Warm start; last complete bar {last.date()}. "
            f"BTC close/SMA200={float(last_btc['Close'])/float(last_btc['SMA200'])-1:.2%}, "
            f"ETH={float(last_eth['Close'])/float(last_eth['SMA200'])-1:.2%} → cash."
            if not pd.isna(last_btc["SMA200"]) and not pd.isna(last_eth["SMA200"])
            else f"Warm start; last bar {last.date()} → cash."
        )
        fwd_eq = [
            {
                "date": FORWARD_START.isoformat(),
                "equity": CAPITAL,
                "benchmark_btc": CAPITAL,
                "benchmark_50_50": CAPITAL,
                "holding": "CASH",
            }
        ]
        fwd_tr = []
        state = {
            "id": "B-NEW-5",
            "cash": CAPITAL,
            "positions": {},
            "btc": 0.0,
            "eth": 0.0,
            "as_of": FORWARD_START.isoformat(),
            "experiment_label": EXPERIMENT_LABEL,
            "last_signal": "cash",
            "exposure": 0.0,
            "idle_cash_income": 0.0,
            "last_decision": {"holding": ["CASH"], "cash": CAPITAL, "note": note},
            "status": "In cash",
        }
    write_csv(
        folder / "forward" / "equity.csv",
        fwd_eq,
        fieldnames=["date", "equity", "benchmark_btc", "benchmark_50_50", "holding"],
    )
    write_csv(
        folder / "forward" / "trades.csv",
        fwd_tr,
        fieldnames=["timestamp", "side", "symbol", "price", "qty", "fees", "pnl", "reason"],
    )
    write_json(folder / "forward" / "state.json", state)
    return {"meta": meta_public, "stats": stats, "forward": fwd_eq[-1], "state": state}
