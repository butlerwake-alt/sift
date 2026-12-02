#!/usr/bin/env python3
"""Tests for the Bot Trade Replay and Experiment Journal builders and their data files (no network)."""

from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import build_journal as bj  # noqa: E402
import build_replay as br  # noqa: E402


class ReplayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.spec = br.REPLAYS[0]
        cls.replay = br.build_replay(cls.spec)
        cls.d = ROOT / cls.spec["dir"]

    def test_both_tabs_exist_with_matching_series_lengths(self):
        for key in ("forward", "backtest"):
            tab = self.replay["tabs"][key]
            s = tab["series"]
            self.assertTrue(s["dates"])
            self.assertEqual(len(s["dates"]), len(s["strategy"]))
            self.assertEqual(len(s["dates"]), len(s["benchmark"]))
            self.assertEqual(s["dates"], sorted(s["dates"]))

    def test_every_recorded_fill_is_in_exactly_one_event(self):
        fwd = br.read_csv(self.d / "forward" / "trades.csv")
        bt = br.read_csv(self.d / "trades_backtest.csv")
        self.assertEqual(sum(len(e["fills"]) for e in self.replay["tabs"]["forward"]["events"]), len(fwd))
        self.assertEqual(sum(len(e["fills"]) for e in self.replay["tabs"]["backtest"]["events"]), len(bt))

    def test_backtest_max_drawdown_matches_recorded_stats(self):
        tab = self.replay["tabs"]["backtest"]
        self.assertAlmostEqual(tab["stats"]["max_drawdown"], tab["recorded_max_drawdown"], places=4)

    def test_rebalance_triggers_use_a_recorded_weight_outside_the_band(self):
        lo, hi = self.spec["band"]
        for e in self.replay["tabs"]["backtest"]["events"]:
            if e["kind"] != "rebalance":
                continue
            w = e["trigger"]["weight"]
            self.assertIsNotNone(w, e["date"])
            self.assertTrue(w < lo or w > hi, (e["date"], w))
            self.assertLess(e["trigger"]["weight_date"], e["date"])

    def test_missing_detail_is_stated_not_invented(self):
        fwd = self.replay["tabs"]["forward"]
        self.assertTrue(any("not measured" in g or "not recorded" in g.lower() for g in fwd["gaps"]))
        for e in self.replay["tabs"]["backtest"]["events"]:
            self.assertIsNone(e["timestamp"])
            self.assertIn("no time of day", e["timestamp_note"])

    def test_forward_stats_use_start_capital(self):
        st = self.replay["tabs"]["forward"]["stats"]
        last = self.replay["tabs"]["forward"]["series"]["strategy"][-1]
        self.assertAlmostEqual(st["return"], last / 10000.0 - 1.0, places=6)
        self.assertEqual(st["days_tracked"], 4)

    def test_both_sides_are_present_in_backtest(self):
        sides = {f["side"] for e in self.replay["tabs"]["backtest"]["events"] for f in e["fills"]}
        self.assertEqual(sides, {"BUY", "SELL"})

    def test_committed_file_is_current(self):
        p = ROOT / "data" / "replay" / "B-NEW-4.json"
        if not p.is_file():
            self.skipTest("not generated")
        on_disk = json.loads(p.read_text())
        self.assertEqual(on_disk["tabs"]["forward"]["end"], self.replay["tabs"]["forward"]["end"])
        self.assertEqual(on_disk["tabs"]["backtest"]["fill_count"], self.replay["tabs"]["backtest"]["fill_count"])


class JournalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = bj.build()

    def test_ids_unique_and_every_entry_has_why_and_freeze_fields(self):
        ids = [e["id"] for e in self.doc["entries"]]
        self.assertEqual(len(ids), len(set(ids)))
        for e in self.doc["entries"]:
            self.assertIn("frozen", e)
            self.assertIn("flags", e)
            self.assertIn(e["status"], ("active", "ended", "halted", "historical", "planned", "stale"))
            if e["kind"] in ("desk", "paper_bot", "research"):
                self.assertTrue(e["why"], e["id"])

    def test_failed_and_ended_experiments_are_included(self):
        flags = {f["id"] for e in self.doc["entries"] for f in e["flags"]}
        self.assertIn("failed", flags)
        self.assertIn("fwd_breach", flags)
        self.assertTrue(any(e["status"] == "ended" for e in self.doc["entries"]))

    def test_halted_only_when_recorded(self):
        self.assertEqual(self.doc["halted_recorded"], sum(1 for e in self.doc["entries"] if e["status"] == "halted"))
        flags = bj.flags_for(-0.2, None, True, False)
        self.assertIn("halted", {f["id"] for f in flags})
        self.assertNotIn("halted", {f["id"] for f in bj.flags_for(-0.2, None, False, False)})

    def test_forward_breach_flag_matches_data(self):
        for e in self.doc["entries"]:
            has = any(f["id"] == "fwd_breach" for f in e["flags"])
            self.assertEqual(has, e["fwd_max_dd"] is not None and e["fwd_max_dd"] < -bj.DD_LIMIT, e["id"])
            hist = any(f["id"] == "hist_breach" for f in e["flags"])
            self.assertEqual(hist, e["hist_max_dd"] is not None and e["hist_max_dd"] < -bj.DD_LIMIT, e["id"])

    def test_nasdaq_social_five_matches_the_leaderboard_figure(self):
        e = [x for x in self.doc["entries"] if x["id"] == "desk-9"][0]
        self.assertAlmostEqual(e["fwd_max_dd"], -0.1240, places=3)
        self.assertIn("fwd_breach", {f["id"] for f in e["flags"]})

    def test_ai_label_requires_a_source_record(self):
        self.assertEqual(self.doc["ai_proposed_recorded"], 0)
        self.assertEqual(bj.detect_ai({"why": "x"}, ["Backtested the viral prompt strategy."]), (False, None))
        self.assertTrue(bj.detect_ai({"proposed_by": "AI assistant"}, [])[0])
        self.assertTrue(bj.detect_ai({"ai_proposed": True}, [])[0])
        self.assertTrue(bj.detect_ai({}, ["This idea was proposed by an AI model."])[0])

    def test_research_entries_carry_their_run_date(self):
        research = [e for e in self.doc["entries"] if e["kind"] == "research"]
        self.assertEqual(len(research), 20)
        self.assertTrue(all(e["frozen"]["date"] in ("2026-11-10", "2026-11-13") for e in research))


class FrontEndWiring(unittest.TestCase):
    def test_pages_reference_their_scripts_and_data(self):
        replay = (ROOT / "replay.js").read_text()
        journal = (ROOT / "journal.js").read_text()
        self.assertIn("data/replay/", replay)
        self.assertIn("data/journal.json", journal)
        self.assertIn("Forward Paper Test", replay)
        self.assertIn("Historical Backtest", replay)
        self.assertIn("Why we picked this", replay)
        for page, og in (("replay.html", "assets/og/replay.png"), ("journal.html", "assets/og/journal.png"),
                         ("follow_money.html", "assets/og/follow_money.png")):
            html = (ROOT / page).read_text()
            self.assertIn(og, html)
            self.assertTrue((ROOT / og).is_file(), og)
            self.assertIn('property="og:title"', html)
            self.assertIn('rel="canonical"', html)

    def test_js_files_parse(self):
        for name in ("fm_outcomes.js", "replay.js", "journal.js", "home_changes.js", "follow_money.js", "app.js"):
            proc = subprocess.run(["node", "--check", str(ROOT / name)], capture_output=True, text=True)
            self.assertEqual(proc.returncode, 0, name + ": " + proc.stderr)


if __name__ == "__main__":
    unittest.main()
