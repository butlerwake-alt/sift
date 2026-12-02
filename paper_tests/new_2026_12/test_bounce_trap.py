#!/usr/bin/env python3
"""Tests for B-NEW-7 Bounce Trap (experiment). Offline rule tests + one live idempotency replay
(skipped if the public Hyperliquid API is unreachable). Paper only."""
from __future__ import annotations

import hashlib
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import b_new_7 as bt  # noqa: E402

H = bt.HOUR


def bar(i, o, h, l, c):
    return {"t": i * H, "o": o, "h": h, "l": l, "c": c}


def flat_hist(n=24, px=100.0):
    return [bar(i, px, px * 1.005, px * 0.995, px) for i in range(n)]


def test_add_cover_and_costs():
    S = bt.new_state(0)
    hist = flat_hist()
    # close near the top of the range -> b > 0.8 -> add a slice of 0.5% * (1 + 5*(b-0.8)) of equity
    t, row = bt.process_bar(S, hist, bar(24, 100, 100.6, 99.9, 100.5), 0.0)
    assert row["event"] == "add" and S["q"] > 0, row
    notional = S["q"] * S["pbar"]
    want = 0.005 * bt.CAPITAL * (1 + 5 * max(0.0, row["b"] - 0.8))
    assert abs(notional - want) < 1.0, (notional, want, row["b"])
    # price falls to the bottom of the range, in profit -> cover a slice
    hist2 = hist[1:] + [bar(24, 100, 100.6, 99.9, 100.5)]
    t, row = bt.process_bar(S, hist2, bar(25, 99, 99.2, 98.0, 98.2), 0.0)
    assert row["event"] == "cover" and S["covers"] == 1 and float(t[0]["pnl"]) > 0, (row, t)


def test_hard_cap_one_x():
    S = bt.new_state(0)
    hist = flat_hist()
    for i in range(24, 400):
        px = 100.0
        t, row = bt.process_bar(S, hist[-24:], bar(i, px, px * 1.01, px * 0.99, px * 1.009), 0.0)
        hist.append(bar(i, px, px * 1.01, px * 0.99, px * 1.009))
        eq = bt.equity_of(S, px * 1.009)
        assert S["q"] * px * 1.009 <= 1.0005 * eq, (i, S["q"] * px, eq)
    assert S["adds"] > 10


def test_kill_switch_stops_adds_until_b_below_08():
    S = bt.new_state(0)
    hist = flat_hist()
    # close 3% above the prior 24h high: kill triggers, no add
    t, row = bt.process_bar(S, hist, bar(24, 101, 103.6, 101, 103.5), 0.0)
    assert S["kill"] and S["q"] == 0 and row["event"] == "", row
    # b still > 0.8 but kill stays on
    hist2 = hist[1:] + [bar(24, 101, 103.6, 101, 103.5)]
    t, row = bt.process_bar(S, hist2, bar(25, 103.5, 103.8, 103.0, 103.7), 0.0)
    assert S["kill"] and S["q"] == 0, row
    # price falls to mid range (b < 0.8): kill clears
    hist3 = hist2[1:] + [bar(25, 103.5, 103.8, 103.0, 103.7)]
    t, row = bt.process_bar(S, hist3, bar(26, 103.7, 103.7, 100.0, 101.0), 0.0)
    assert not S["kill"], row


def test_drawdown_flatten_and_cooldown():
    S = bt.new_state(0)
    S.update(q=100.0, pbar=100.0, cash=bt.CAPITAL - 0.0)  # 100 coins short at 100 => 1x
    hist = flat_hist()
    # rally +25%: equity = 10000 - 2500 = 7500 (<80% of peak) -> flatten + cooldown
    t, row = bt.process_bar(S, hist, bar(24, 110, 126, 110, 125), 0.0)
    assert S["q"] == 0 and S["stops"] == 1 and S["cooldown_until"] > 0, (row, S)
    # no new shorts during cooldown even at b=1
    hist2 = hist[1:] + [bar(24, 110, 126, 110, 125)]
    t, row = bt.process_bar(S, hist2, bar(25, 125, 130, 125, 130), 0.0)
    assert S["q"] == 0 and row["event"] == "" and row["cooldown"] == 1


def test_funding_sign():
    S = bt.new_state(0)
    S.update(q=10.0, pbar=100.0)
    before = S["cash"]
    bt.process_bar(S, flat_hist(), bar(24, 100, 100.2, 99.8, 100.0), 0.0001)  # positive rate: short receives
    assert S["cash"] > before


def test_live_idempotent_replay():
    """Start the book 5 days ago, replay forward to now twice; files must not change on the second run."""
    try:
        bt._post({"type": "meta"})
    except Exception as err:  # noqa: BLE001
        print("SKIP live idempotency (API unreachable):", err)
        return
    tmp = Path(tempfile.mkdtemp())
    orig = bt.FOLDER
    bt.FOLDER = tmp / "B-NEW-7"
    try:
        now = int(time.time() * 1000)
        bt.run_b_new_7(now_ms=now - 5 * 24 * H)       # fresh book (start bar 5 days ago)
        bt.run_b_new_7(now_ms=now)                      # catch up
        snap = {p.name: hashlib.md5(p.read_bytes()).hexdigest() for p in (bt.FOLDER / "forward").glob("*")}
        bt.run_b_new_7(now_ms=now)                      # run again: nothing new
        snap2 = {p.name: hashlib.md5(p.read_bytes()).hexdigest() for p in (bt.FOLDER / "forward").glob("*")}
        # state.json embeds nothing time-dependent, so everything must match
        assert snap == snap2, (snap, snap2)
        import csv
        rows = list(csv.DictReader((bt.FOLDER / "forward" / "hourly.csv").open()))
        times = [r["bar_close_utc"] for r in rows]
        assert len(times) == len(set(times)) and len(times) >= 100, len(times)
        print(f"live replay ok: {len(times)} hourly bars, idempotent")
    finally:
        bt.FOLDER = orig


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print("ok", name)
