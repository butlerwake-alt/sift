#!/usr/bin/env python3
"""Unit tests for Paper Trail return math (no network)."""

from __future__ import annotations

import datetime as dt
import math
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import fm_performance as fm  # noqa: E402


class ReturnMathTests(unittest.TestCase):
    def test_pct_change(self):
        self.assertAlmostEqual(fm.pct_change(100, 123), 0.23)
        self.assertAlmostEqual(fm.pct_change(100, 59), -0.41)
        self.assertIsNone(fm.pct_change(0, 10))
        self.assertIsNone(fm.pct_change(-1, 10))

    def test_first_on_or_after(self):
        series = {
            dt.date(2026, 11, 20): 10.0,
            dt.date(2026, 11, 21): 11.0,  # Friday
            dt.date(2026, 11, 24): 12.0,  # Monday
        }
        d, px = fm.first_on_or_after(series, dt.date(2026, 11, 22))
        self.assertEqual(d, dt.date(2026, 11, 24))
        self.assertEqual(px, 12.0)
        self.assertIsNone(fm.first_on_or_after(series, dt.date(2026, 12, 1)))

    def test_win_score_buy_and_sell(self):
        # Buy that rose is a win; sell before a drop is a win (loss avoided).
        self.assertAlmostEqual(fm.win_score("buy", 0.23), 0.23)
        self.assertAlmostEqual(fm.win_score("sell", -0.41), 0.41)
        self.assertAlmostEqual(fm.win_score("sell", 0.10), -0.10)
        self.assertIsNone(fm.win_score("buy", None))

    def test_result_line_sell_down(self):
        line = fm.result_line("sell", -0.41, dt.date(2026, 10, 28), "sell")
        self.assertIn("Down", line)
        self.assertIn("~41%", line)
        self.assertIn("Oct 28", line)
        self.assertIn("sale", line)

    def test_result_line_buy_up(self):
        line = fm.result_line("buy", 0.23, dt.date(2026, 11, 1), "buy")
        self.assertIn("Up", line)
        self.assertIn("~23%", line)
        self.assertIn("buy", line)

    def test_copy_line_uses_disclosure_date(self):
        line = fm.copy_line(-0.032, dt.date(2026, 11, 24))
        self.assertIn("Nov 24", line)
        self.assertIn("−3.2%", line)
        self.assertIn("disclosure", line.lower())

    def test_enrich_card_dual_clock(self):
        trade = dt.date(2026, 10, 28)
        filed = dt.date(2026, 11, 5)
        closes = {}
        d = trade
        px = 100.0
        while d <= dt.date(2026, 11, 20):
            if d.weekday() < 5:
                closes[d] = px
                px *= 0.99  # grind lower after the sale
            d += dt.timedelta(days=1)
        # Force known points
        closes[trade] = 100.0
        closes[filed] = 95.0
        closes[dt.date(2026, 11, 20)] = 59.0

        card = {
            "id": "t1",
            "who": "Rep. Jane Doe (CA-01)",
            "entity": "Rep. Jane Doe (CA-01)",
            "what": "AAAA",
            "action": "sell",
            "trade_date": trade.isoformat(),
            "public_date": filed.isoformat(),
            "tickers": ["AAAA"],
        }
        out = fm.enrich_card(card, "congress", {"AAAA": closes})
        perf = out["performance"]
        self.assertFalse(perf["price_missing"])
        self.assertAlmostEqual(perf["return_from_trade"], (59 - 100) / 100)
        self.assertAlmostEqual(perf["return_from_disclosure"], (59 - 95) / 95)
        self.assertGreater(perf["win_score_trade"], 0)  # sale before drop = win
        self.assertEqual(perf["disclosure_lag_days"], (filed - trade).days)

    def test_enrich_card_missing_price(self):
        card = {
            "id": "t2", "who": "X", "entity": "X", "what": "ZZZZ",
            "action": "buy", "trade_date": "2026-11-01", "public_date": "2026-11-02",
            "tickers": ["ZZZZ"],
        }
        out = fm.enrich_card(card, "congress", {})
        self.assertTrue(out["performance"]["price_missing"])

    def test_parse_date_range(self):
        self.assertEqual(fm.parse_date("2026-11-23 to 2026-11-24"), dt.date(2026, 11, 24))
        self.assertIsNone(fm.parse_date("—"))
        self.assertIsNone(fm.parse_date("sample"))

    def test_inconsistent_trade_year_skipped(self):
        card = {
            "id": "bad", "who": "Y", "entity": "Y", "what": "AAPL",
            "action": "open-market buy", "trade_date": "2006-11-25",
            "public_date": "2026-11-25", "tickers": ["AAPL"],
        }
        closes = {dt.date(2026, 11, 25): 200.0, dt.date(2026, 11, 26): 201.0}
        out = fm.enrich_card(card, "insiders", {"AAPL": closes})
        self.assertTrue(out["performance"]["price_missing"])
        self.assertIn("inconsistent", out["performance"]["note"].lower())

    def test_leaderboard_min_trade_filter(self):
        doc = {
            "sections": [{
                "id": "congress",
                "cards": [
                    _priced("a1", "Alice", "buy", 0.10, "AAA"),
                    _priced("a2", "Alice", "buy", 0.20, "BBB"),
                    _priced("a3", "Alice", "buy", -0.05, "CCC"),
                    _priced("b1", "Bob", "buy", 0.90, "DDD"),  # one lucky trade
                ],
            }, {"id": "funds", "cards": []}, {"id": "insiders", "cards": []},
               {"id": "crypto", "cards": []}, {"id": "social", "cards": []}],
        }
        board = fm.build_leaderboard(doc)
        ids = {t["id"] for t in board["traders"] if t.get("eligible")}
        self.assertTrue(any("alice" in i for i in ids))
        self.assertFalse(any("bob" in i for i in ids))
        self.assertEqual(board["min_trades"], 3)

    def test_annotate_fresh_fast_cluster_and_leaderboard(self):
        alice_buys = [
            _priced("i1", "Alice Insider", "open-market buy", 0.10, "AAA",
                    section_trade="2026-12-10", public="2026-12-12", days=2, lag=2),
            _priced("i2", "Bob Insider", "open-market buy", 0.04, "AAA",
                    section_trade="2026-12-14", public="2026-12-16", days=4, lag=2),
            _priced("i3", "Cara Insider", "open-market buy", 0.02, "BBB",
                    section_trade="2026-12-01", public="2026-12-20", days=6, lag=19),
        ]
        congress = [
            _priced("c1", "Rep. Dana", "buy", 0.08, "AAA",
                    section_trade="2026-12-11", public="2026-12-12", days=2, lag=1),
        ]
        doc = {
            "sections": [
                {"id": "congress", "cards": congress},
                {"id": "funds", "cards": []},
                {"id": "insiders", "cards": alice_buys},
                {"id": "crypto", "cards": []},
                {"id": "social", "cards": []},
            ],
        }
        # Give Alice enough scored trades to land on the leaderboard.
        doc["sections"][2]["cards"].extend([
            _priced("i4", "Alice Insider", "open-market buy", 0.05, "CCC",
                    section_trade="2026-11-01", public="2026-11-03", days=20, lag=2),
            _priced("i5", "Alice Insider", "open-market buy", 0.07, "DDD",
                    section_trade="2026-10-01", public="2026-10-03", days=40, lag=2),
        ])
        board = fm.build_leaderboard(doc)
        fm.annotate_buy_signals(doc, board)
        by_id = {c["id"]: c for s in doc["sections"] for c in s["cards"]}
        self.assertTrue(by_id["i1"]["is_fresh_buy"])
        self.assertTrue(by_id["i1"]["is_fast_filer"])
        self.assertTrue(by_id["i1"]["is_cluster_buy"])
        self.assertEqual(by_id["i1"]["cluster_count"], 2)
        self.assertTrue(by_id["i2"]["is_cluster_buy"])
        self.assertFalse(by_id["i3"]["is_fresh_buy"])
        self.assertFalse(by_id["i3"]["is_fast_filer"])
        self.assertFalse(by_id["i3"]["is_cluster_buy"])
        self.assertTrue(by_id["c1"]["is_fresh_buy"])
        self.assertTrue(by_id["c1"]["is_fast_filer"])
        self.assertFalse(by_id["c1"]["is_cluster_buy"])
        future = _priced("bad-date", "Rep. Dana", "buy", 0.01, "EEE",
                         section_trade="2028-02-23", public="2026-12-22", days=2, lag=0)
        doc["sections"][0]["cards"].append(future)
        fm.annotate_buy_signals(doc, board)
        self.assertFalse(future["is_fresh_buy"])
        self.assertFalse(future["is_fast_filer"])
        stats = by_id["i1"].get("leaderboard_stats") or {}
        self.assertIsNotNone(stats.get("avg_return"))
        self.assertIsNotNone(stats.get("win_rate"))
        self.assertGreaterEqual(stats.get("trade_count") or 0, 3)

    def test_paper_trail_page_copy(self):
        html = (ROOT / "follow_money.html").read_text(encoding="utf-8")
        self.assertIn("<h1>Paper Trail</h1>", html)
        self.assertIn("Freshly Disclosed Buys", html)
        self.assertIn("Paper Trail tracks public stock buys filed by members of Congress", html)
        self.assertNotIn("Follow the Money", html)


def _priced(cid, who, action, ret, ticker, section_trade="2026-11-01", public="2026-11-05", days=6, lag=None):
    """Minimal card already carrying performance for leaderboard tests."""
    kind = "buy" if action == "buy" or str(action).startswith("open-market buy") or str(action).startswith("buy") else "sell"
    score = ret if kind == "buy" else -ret
    return {
        "id": cid,
        "who": who,
        "entity": who,
        "what": ticker,
        "action": action,
        "trade_date": section_trade,
        "public_date": public,
        "tickers": [ticker],
        "source_url": "https://example.com",
        "performance": {
            "ticker": ticker,
            "action_kind": kind,
            "price_missing": False,
            "return_from_trade": ret,
            "return_from_disclosure": ret,
            "win_score_trade": score,
            "win_score_disclosure": score,
            "days_since_trade": 10,
            "days_since_disclosure": days,
            "disclosure_lag_days": lag if lag is not None else 4,
        },
    }


if __name__ == "__main__":
    unittest.main()
