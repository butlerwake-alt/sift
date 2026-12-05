"""Fixture tests for MS-X1 / MS-R1 (memescan/variants.py). No network."""

import random
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import grade  # noqa: E402
import plan  # noqa: E402
import variants as v  # noqa: E402


def pts(*rows):
    """rows: (minutes, price[, liquidity])"""
    out = []
    for r in rows:
        p = {"elapsed_s": r[0] * 60.0, "price": r[1]}
        if len(r) > 2:
            p["liquidity_usd"] = r[2]
        out.append(p)
    return out


class BaselineReplication(unittest.TestCase):
    def test_matches_grade_simulate_on_random_paths(self):
        rng = random.Random(7)
        for _ in range(300):
            price = 1.0
            path = []
            for i in range(1, 97):
                price *= max(0.2, 1 + rng.gauss(0, 0.06))
                path.append((i * 15, price))
            ref = grade.simulate(1.0, pts(*path))
            got = v.baseline_sim(1.0, pts(*path))
            self.assertAlmostEqual(ref["net_return"], got["net_return"], places=12)
            self.assertEqual(ref["exit_reason"], got["exit_reason"])


class ExitVariant(unittest.TestCase):
    def test_dead_money_waits_3h(self):
        flat = pts((15, 1.0), (45, 1.0), (60, 1.0), (120, 1.0), (180, 1.0), (240, 1.0))
        b = v.baseline_sim(1.0, flat)
        x = v.x1_sim(1.0, flat)
        self.assertEqual(b["exit_reason"], "dead")
        self.assertEqual(b["exit_elapsed_s"], 45 * 60)
        self.assertEqual(x["exit_reason"], "dead")
        self.assertEqual(x["exit_elapsed_s"], 180 * 60)

    def test_trail_is_40_percent(self):
        # +100% at 30 min sells half; peak 3.0; baseline trail 35% = 1.95, x1 trail 40% = 1.80
        path = pts((15, 1.2), (30, 2.0), (45, 3.0), (60, 1.90), (75, 1.7), (90, 1.7))
        b = v.baseline_sim(1.0, path)
        x = v.x1_sim(1.0, path)
        self.assertEqual(b["exit_elapsed_s"], 60 * 60)
        self.assertEqual(x["exit_elapsed_s"], 75 * 60)
        self.assertTrue(b["exit_reason"].startswith("trail"))

    def test_stop_and_take_profit_unchanged(self):
        path = pts((15, 0.9), (30, 0.7))
        self.assertAlmostEqual(v.baseline_sim(1.0, path)["net_return"], v.x1_sim(1.0, path)["net_return"], places=12)
        self.assertEqual(v.x1_sim(1.0, path)["exit_reason"], "stop_gap")

    def test_liquidity_pull_fires_on_80pct_drop(self):
        path = pts((15, 1.0, 100000), (30, 0.95, 18000), (45, 0.95, 18000))
        x = v.x1_sim(1.0, path)
        self.assertEqual(x["exit_reason"], "liq_pull")
        self.assertEqual(x["exit_elapsed_s"], 30 * 60)
        self.assertAlmostEqual(x["fill_mid"], 0.95)

    def test_liquidity_zero_counts_and_exactly_20pct_counts(self):
        self.assertEqual(v.x1_sim(1.0, pts((15, 1.0, 50000), (30, 1.0, 0)))["exit_reason"], "liq_pull")
        self.assertEqual(v.x1_sim(1.0, pts((15, 1.0, 50000), (30, 1.0, 10000)))["exit_reason"], "liq_pull")
        self.assertNotEqual(v.x1_sim(1.0, pts((15, 1.0, 50000), (30, 1.0, 10500), (45, 1.0, 10500)))["exit_reason"], "liq_pull")

    def test_liquidity_rule_needs_data_and_fresh_previous(self):
        no_data = pts((15, 1.0), (30, 1.0), (45, 1.0))
        self.assertNotEqual(v.x1_sim(1.0, no_data)["exit_reason"], "liq_pull")
        stale = pts((15, 1.0, 100000), (200, 1.0, 5000))  # previous value 185 minutes old
        self.assertNotEqual(v.x1_sim(1.0, stale)["exit_reason"], "liq_pull")
        # baseline never uses liquidity
        drop = pts((15, 1.0, 100000), (30, 1.0, 100), (45, 1.0, 100))
        self.assertNotEqual(v.baseline_sim(1.0, drop)["exit_reason"], "liq_pull")

    def test_liquidity_rule_off_after_take_profit_sell_half_still_exits_rest(self):
        path = pts((15, 2.0, 100000), (30, 2.1, 5000))
        x = v.x1_sim(1.0, path)
        self.assertEqual(x["exit_reason"], "liq_pull")
        self.assertGreater(x["net_return"], 0.5)


class Regime(unittest.TestCase):
    def test_thresholds(self):
        self.assertEqual(v.red_reasons(-0.0249, -0.0, -0.0399, -0.0699, 21), [])
        self.assertEqual(v.red_reasons(-0.025, 0, 0, 0, 50), ["BTC 1h <= -2.5%"])
        self.assertEqual(v.red_reasons(0, 0, -0.04, 0, 50), ["SOL 1h <= -4%"])
        self.assertEqual(v.red_reasons(0, -0.07, 0, 0, 50), ["BTC 4h <= -7%"])
        self.assertEqual(v.red_reasons(0, 0, 0, -0.07, 50), ["SOL 4h <= -7%"])
        self.assertEqual(v.red_reasons(0, 0, 0, 0, 20), ["Fear & Greed <= 20"])
        self.assertEqual(v.red_reasons(0, 0, 0, 0, 20, use_fng=False), [])

    def test_price_changes_use_only_closed_candles(self):
        t = 1_800_000_000 // 3600 * 3600
        candles = {t - 3600: (100.0, 97.0), t - 2 * 3600: (101.0, 100.0), t - 3 * 3600: (102.0, 101.0), t - 4 * 3600: (103.0, 102.0),
                   t: (97.0, 50.0)}  # the candle starting at T is still open and must be ignored
        h1, h4 = v.price_changes(candles, t)
        self.assertAlmostEqual(h1, 97.0 / 100.0 - 1)
        self.assertAlmostEqual(h4, 97.0 / 103.0 - 1)
        self.assertEqual(v.price_changes({t - 3600: (1.0, 1.0)}, t), (None, None))

    def test_hour_floor(self):
        m = datetime(2026, 12, 5, 17, 46, 42, tzinfo=timezone.utc)
        self.assertEqual(datetime.fromtimestamp(v.hour_floor(m), timezone.utc).hour, 17)


class Overlay(unittest.TestCase):
    def item(self, t0, exit_s, red):
        return {"t0_s": t0, "exit_s": exit_s, "red": red}

    def test_red_half_size_and_cap(self):
        items = [self.item(0, 100, True), self.item(50, 120, True), self.item(100, 200, True), self.item(110, 300, False)]
        out = v.overlay(items, "red")
        self.assertEqual([d["action"] for d in out], ["half", "skipped", "half", "full"])
        self.assertEqual([d["ticket"] for d in out], [50.0, 0.0, 50.0, 100.0])

    def test_open_nonred_trade_blocks_red_entry(self):
        out = v.overlay([self.item(0, 500, False), self.item(10, 600, True)], "red")
        self.assertEqual([d["action"] for d in out], ["full", "skipped"])

    def test_not_red_never_capped(self):
        out = v.overlay([self.item(i, 1000, False) for i in range(5)], "red")
        self.assertTrue(all(d["action"] == "full" for d in out))


class Metrics(unittest.TestCase):
    def test_drawdown_and_total(self):
        trades = [
            {"net": 0.5, "ticket": 100.0, "exit_s": 1, "reason": "tp"},
            {"net": -0.5, "ticket": 100.0, "exit_s": 2, "reason": "stop"},
            {"net": -0.5, "ticket": 100.0, "exit_s": 3, "reason": "stop"},
        ]
        m = v.metrics(trades)
        self.assertAlmostEqual(m["total_pnl_usd"], -50.0)
        self.assertAlmostEqual(m["max_drawdown"], (10000 + 50 - 100) / 10050 - 1)
        self.assertEqual(m["note"], "too few to trust")

    def test_eligibility_needs_forward_sample_drawdown_and_profit(self):
        self.assertEqual(v.eligibility({"n": 5})[0], "research-only")
        good = {"n": 30, "max_drawdown": -0.05, "total_pnl_usd": 10.0}
        self.assertEqual(v.eligibility(good)[0], "eligible")
        self.assertEqual(v.eligibility(dict(good, max_drawdown=-0.11))[0], "research-only")
        self.assertEqual(v.eligibility(dict(good, total_pnl_usd=0.0))[0], "research-only")


class BuildIntegration(unittest.TestCase):
    def test_liquidity_flows_from_snapshots_into_x1_only(self):
        from datetime import timedelta
        t0 = datetime(2026, 12, 7, 0, 0, 0, tzinfo=timezone.utc)  # forward set
        iso = lambda d: d.strftime("%Y-%m-%dT%H:%M:%SZ")  # noqa: E731
        card = {"mint": "TESTMINT", "symbol": "TST", "t0": iso(t0), "price_t0": 1.0, "verdict": "CLEAN"}
        snaps = []
        for i in range(0, 25 * 4 + 1):
            when = t0 + timedelta(minutes=15 * i)
            price = 1.0 if i < 8 else 0.99
            liquidity = 100000.0 if i < 4 else 5000.0
            snaps.append({"mint": "TESTMINT", "t": iso(when), "price_usd": price, "source": "x",
                          "fetched_at": iso(when), "liquidity_usd": liquidity})
        now = t0 + timedelta(hours=27)
        regimes = {("TESTMINT", iso(t0)): {"red_reasons": [], "red_reasons_price_only": []}}
        summary, rows = v.build(now=now, regimes=regimes, cards=[card], snaps=snaps)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["set"], "forward")
        self.assertEqual(rows[0]["x1_reason"], "liq_pull")
        self.assertNotEqual(rows[0]["base_reason"], "liq_pull")
        self.assertEqual(summary["data"]["snapshots_with_liquidity"], len(snaps))
        self.assertEqual(summary["sets"]["forward"]["ms_r1"]["entered_full_size"], 1)
        self.assertEqual(summary["eligibility"]["ms_x1"]["status"], "research-only")


if __name__ == "__main__":
    unittest.main()
