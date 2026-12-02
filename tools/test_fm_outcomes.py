#!/usr/bin/env python3
"""Unit tests for Follow the Money outcome scoring (no network)."""

from __future__ import annotations

import datetime as dt
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import fm_outcomes as fo  # noqa: E402

D = dt.date


def sessions(start: dt.date, n: int, px: float = 100.0, step: float = 1.0) -> dict:
    """n weekday sessions starting on `start` (must be a weekday), price rising by `step` each day."""
    out, d, p = {}, start, px
    while len(out) < n:
        if d.weekday() < 5:
            out[d] = p
            p += step
        d += dt.timedelta(days=1)
    return out


def card(cid, who, what, action, trade, public, section_csv=None):
    return {
        "id": cid, "who": who, "entity": who, "what": what, "action": action,
        "trade_date": trade, "public_date": public, "tickers": [what],
        "source_url": f"https://example.test/{cid}", "csv": section_csv or {},
    }


def doc_with(sections: dict) -> dict:
    return {"sections": [{"id": sid, "cards": cards} for sid, cards in sections.items()]}


class WindowMath(unittest.TestCase):
    def setUp(self):
        # Mon 2026-11-02 .. 30 sessions, close = 100, 101, 102 ...
        self.series = fo.Series(sessions(D(2026, 11, 2), 30))

    def test_reported_entry_is_first_session_on_or_after_trade_date(self):
        cells = fo.score_windows(self.series, D(2026, 11, 7), D(2026, 11, 12), None)  # Saturday trade
        rep = cells["5"]["reported"]
        self.assertEqual(rep["entry_date"], "2026-11-09")
        self.assertEqual(rep["entry_px"], 105.0)
        self.assertEqual(rep["exit_date"], "2026-11-16")
        self.assertAlmostEqual(rep["ret"], 110.0 / 105.0 - 1, places=5)

    def test_modeled_entry_is_next_session_strictly_after_filing(self):
        cells = fo.score_windows(self.series, D(2026, 11, 3), D(2026, 11, 6), None)  # filed on a Friday
        mod = cells["5"]["modeled"]
        self.assertEqual(mod["entry_date"], "2026-11-09")  # Monday, not the filing day itself
        self.assertNotEqual(mod["entry_date"], "2026-11-06")
        self.assertEqual(mod["exit_date"], "2026-11-16")

    def test_filing_on_weekend_uses_next_monday(self):
        cells = fo.score_windows(self.series, D(2026, 11, 3), D(2026, 11, 7), None)
        self.assertEqual(cells["5"]["modeled"]["entry_date"], "2026-11-09")

    def test_net_return_applies_fee_both_sides(self):
        cells = fo.score_windows(self.series, D(2026, 11, 3), D(2026, 11, 4), None)
        mod = cells["5"]["modeled"]
        gross = mod["ret_gross"]
        expected = (mod["exit_px"] * (1 - fo.FEE_PER_SIDE)) / (mod["entry_px"] * (1 + fo.FEE_PER_SIDE)) - 1
        self.assertAlmostEqual(mod["ret_net"], expected, places=5)
        self.assertLess(mod["ret_net"], gross)

    def test_insufficient_when_window_not_complete(self):
        short = fo.Series(sessions(D(2026, 11, 2), 8))
        cells = fo.score_windows(short, D(2026, 11, 3), D(2026, 11, 4), None)
        self.assertEqual(cells["5"]["status"], "scored")
        self.assertEqual(cells["20"]["status"], "insufficient")
        self.assertIn("20 sessions", cells["20"]["reason"])
        self.assertEqual(cells["20"]["sessions_available"], 6)

    def test_modeled_unavailable_but_reported_scored(self):
        cells = fo.score_windows(self.series, D(2026, 11, 3), D(2026, 11, 20), None)
        # modeled entry 11/23 + 5 sessions fits; use window 20 where it does not
        self.assertEqual(cells["20"]["status"], "scored")
        self.assertNotIn("modeled", cells["20"])
        self.assertIn("modeled_reason", cells["20"])

    def test_trade_before_price_history_is_not_scored(self):
        cells = fo.score_windows(self.series, D(2026, 10, 1), D(2026, 11, 4), None)
        self.assertEqual(cells["5"]["status"], "insufficient")

    def test_excluded_reason_wins(self):
        cells = fo.score_windows(self.series, D(2026, 11, 3), D(2026, 11, 4), "bad record")
        self.assertTrue(all(c["status"] == "excluded" for c in cells.values()))

    def test_same_day_bar_dropped_before_close(self):
        et = fo.now_et(dt.datetime(2026, 12, 1, 12, 0))
        closes = {D(2026, 11, 30): 10.0, D(2026, 12, 1): 11.0}
        self.assertNotIn(D(2026, 12, 1), fo.completed_closes(closes, et))
        late = fo.now_et(dt.datetime(2026, 12, 1, 18, 0))
        self.assertIn(D(2026, 12, 1), fo.completed_closes(closes, late))


class Grouping(unittest.TestCase):
    def test_congress_duplicates_group_and_keep_links(self):
        doc = doc_with({"congress": [
            card("h1", "Rep. A (CA-01)", "XYZ", "buy", "2026-11-02", "2026-11-10"),
            card("h2", "Rep. A (CA-01)", "XYZ", "buy", "2026-11-02", "2026-11-12"),
            card("h3", "Rep. B (TX-02)", "XYZ", "buy", "2026-11-02", "2026-11-10"),
        ]})
        events = fo.extract_events(doc)
        self.assertEqual(len(events), 2)
        a = [e for e in events if len(e["records"]) == 2][0]
        self.assertEqual({r["source_url"] for r in a["records"]},
                         {"https://example.test/h1", "https://example.test/h2"})
        self.assertEqual(a["public_date"], "2026-11-10")  # earliest filing is when it became public

    def test_story_id_is_stable_across_added_records(self):
        base = [card("f1", "Doe Jane, CEO", "ABC", "open-market buy", "2026-11-02", "2026-11-04",
                     {"shares": 100, "avg_price": 10.0})]
        more = base + [card("f2", "Roe Rich, CFO", "ABC", "open-market buy", "2026-11-02", "2026-11-05",
                            {"shares": 50, "avg_price": 10.0})]
        e1 = fo.extract_events(doc_with({"insiders": base}))[0]
        e2 = fo.extract_events(doc_with({"insiders": more}))
        self.assertEqual(len(e2), 1)
        self.assertEqual(e1["id"], e2[0]["id"])
        self.assertEqual(len(e2[0]["records"]), 2)

    def test_13f_is_a_position_change_with_quarter_end(self):
        doc = doc_with({"funds": [card("13f-1", "Big Fund (Jane Doe)", "ABC", "added", "2026-09-30", "2026-11-14",
                                       {"quarter_end": "2026-09-30", "shares": 5})]})
        ev = fo.extract_events(doc)[0]
        out = fo.finalize_event(ev, fo.Series(sessions(D(2026, 9, 28), 60)))
        self.assertTrue(out["is_position_change"])
        self.assertEqual(out["action_label"], "Added to position")
        self.assertEqual(out["trade_date_label"], "Quarter-end")
        self.assertEqual(out["lag_days"], 45)

    def test_non_trades_and_bad_dates_are_skipped(self):
        doc = doc_with({"funds": [card("u", "Fund", "ABC", "unchanged", "2026-09-30", "2026-11-14")],
                        "congress": [card("m", "Rep. C", "ABC", "buy", "—", "2026-11-14")]})
        self.assertEqual(fo.extract_events(doc), [])


class Flags(unittest.TestCase):
    def test_insider_price_far_from_close_is_excluded(self):
        doc = doc_with({"insiders": [card("f1", "Doe Jane, CEO", "ABC", "open-market buy", "2026-11-03",
                                          "2026-11-05", {"shares": 100, "avg_price": 50.0})]})
        ev = fo.extract_events(doc)[0]
        out = fo.finalize_event(ev, fo.Series(sessions(D(2026, 11, 2), 40)))
        self.assertIn("reported_price_mismatch", out["flags"])
        self.assertEqual(out["windows"]["5"]["status"], "excluded")

    def test_insider_price_near_close_is_scored(self):
        doc = doc_with({"insiders": [card("f1", "Doe Jane, CEO", "ABC", "open-market buy", "2026-11-03",
                                          "2026-11-05", {"shares": 100, "avg_price": 101.0})]})
        ev = fo.extract_events(doc)[0]
        out = fo.finalize_event(ev, fo.Series(sessions(D(2026, 11, 2), 40)))
        self.assertEqual(out["windows"]["5"]["status"], "scored")

    def test_implausible_trade_year_is_excluded(self):
        doc = doc_with({"insiders": [card("f1", "Doe Jane, CEO", "ABC", "open-market buy", "2006-11-25",
                                          "2026-11-25", {"shares": 1, "avg_price": 1.0})]})
        out = fo.finalize_event(fo.extract_events(doc)[0], fo.Series(sessions(D(2026, 11, 2), 40)))
        self.assertEqual(out["windows"]["20"]["status"], "excluded")

    def test_trade_after_filing_is_excluded(self):
        doc = doc_with({"congress": [card("h1", "Rep. A", "ABC", "buy", "2026-11-20", "2026-11-10")]})
        out = fo.finalize_event(fo.extract_events(doc)[0], fo.Series(sessions(D(2026, 11, 2), 40)))
        self.assertEqual(out["windows"]["5"]["status"], "excluded")


class VerifiedExits(unittest.TestCase):
    def buy(self, **kw):
        row = {"person_id": "cik-1", "ticker": "ABC", "date": "2026-01-10", "shares": 100, "price": 10.0, "link": "b"}
        row.update(kw)
        return row

    def sale(self, **kw):
        row = {"person_id": "cik-1", "ticker": "ABC", "date": "2026-06-10", "shares": 100, "price": 15.0, "link": "s"}
        row.update(kw)
        return row

    def test_exact_records_qualify(self):
        exits, audit = fo.verified_exits([self.sale()], [self.buy()])
        self.assertEqual(len(exits), 1)
        self.assertEqual(exits[0]["realized_gain"], 500.0)
        self.assertEqual(audit["qualifying_exits"], 1)

    def test_ticker_and_person_alone_is_not_enough(self):
        exits, _ = fo.verified_exits([self.sale()], [])
        self.assertEqual(exits, [])
        exits, _ = fo.verified_exits([self.sale(shares=500)], [self.buy()])  # lots cover only 100 of 500
        self.assertEqual(exits, [])

    def test_missing_price_or_id_disqualifies(self):
        self.assertEqual(fo.verified_exits([self.sale(price=None)], [self.buy()])[0], [])
        self.assertEqual(fo.verified_exits([self.sale(person_id=None)], [self.buy()])[0], [])
        self.assertEqual(fo.verified_exits([self.sale()], [self.buy(price=None)])[0], [])

    def test_lot_after_sale_does_not_match(self):
        self.assertEqual(fo.verified_exits([self.sale()], [self.buy(date="2026-07-01")])[0], [])

    def test_fifo_lots_are_consumed_once(self):
        buys = [self.buy(date="2026-01-01", shares=60, price=10.0), self.buy(date="2026-02-01", shares=60, price=20.0)]
        exits, _ = fo.verified_exits([self.sale(shares=100, date="2026-05-01"),
                                      self.sale(shares=100, date="2026-06-01")], buys)
        self.assertEqual(len(exits), 1)  # only 120 shares existed; second sale cannot be fully matched
        self.assertEqual(exits[0]["cost_basis"], 60 * 10.0 + 40 * 20.0)

    def test_current_feed_has_no_qualifying_exits(self):
        fm = ROOT / "data" / "follow_money.json"
        if not fm.is_file():
            self.skipTest("no feed")
        sales, buys = fo.collect_exit_inputs(json.loads(fm.read_text()))
        exits, audit = fo.verified_exits(sales, buys)
        self.assertEqual(exits, [])
        self.assertEqual(audit["sales_with_exact_proceeds"], 0)


class Ranking(unittest.TestCase):
    def test_buys_rank_by_reported_return_and_sales_by_decline(self):
        up = fo.Series(sessions(D(2026, 11, 2), 40, 100, 1.0))
        down = fo.Series(sessions(D(2026, 11, 2), 40, 100, -1.0))
        doc = doc_with({"congress": [
            card("b", "Rep. A", "UPP", "buy", "2026-11-03", "2026-11-05"),
            card("s", "Rep. B", "DWN", "sell", "2026-11-03", "2026-11-05"),
            card("s2", "Rep. C", "UPP", "sell", "2026-11-03", "2026-11-05"),
        ]})
        events = [fo.finalize_event(e, up if e["ticker"] == "UPP" else down) for e in fo.extract_events(doc)]
        buys = fo.rank_events(events, "buys", 5)
        sells = fo.rank_events(events, "sales", 5)
        self.assertEqual([e["ticker"] for e in buys], ["UPP"])
        self.assertEqual([e["ticker"] for e in sells], ["DWN"])  # UPP sale rose, so it is not a "sale before a drop"

    def test_old_filings_not_featured(self):
        up = fo.Series(sessions(D(2026, 1, 2), 200))
        doc = doc_with({"congress": [card("b", "Rep. A", "UPP", "buy", "2026-01-05", "2026-01-12")]})
        events = [fo.finalize_event(e, up) for e in fo.extract_events(doc)]
        self.assertEqual(len(fo.rank_events(events, "buys", 5, as_of=D(2026, 9, 1))), 0)
        self.assertEqual(len(fo.rank_events(events, "buys", 5)), 1)


class Artifacts(unittest.TestCase):
    def test_generated_file_is_self_consistent(self):
        p = ROOT / "data" / "disclosure_outcomes.json"
        if not p.is_file():
            self.skipTest("not generated")
        out = json.loads(p.read_text())
        ids = [e["id"] for e in out["events"]]
        self.assertEqual(len(ids), len(set(ids)))
        for e in out["events"]:
            for n in ("5", "20", "60"):
                self.assertIn(e["windows"][n]["status"], ("scored", "insufficient", "excluded"))
            for r in e["records"]:
                self.assertTrue(r["source_url"].startswith("https://"))
            cell = e["windows"]["20"]
            if cell["status"] == "scored":
                self.assertIn(e["ticker"], out["prices"])
                self.assertLess(cell["reported"]["entry_date"], cell["reported"]["exit_date"])
                if "modeled" in cell:
                    self.assertGreater(cell["modeled"]["entry_date"], e["public_date"])


class JsParity(unittest.TestCase):
    """The page ranks in JavaScript; the share-link builder ranks in Python. They must agree."""

    def run_js(self, doc_path: Path, view: str, window: int, src: str):
        script = r"""
const fs = require('fs'), vm = require('vm');
const ctx = { window: {}, document: {}, location: { search: '' }, console, URLSearchParams, Date, Math, Number, String, Array, Object, JSON, isFinite };
ctx.window = ctx; vm.createContext(ctx);
vm.runInContext(fs.readFileSync(process.argv[1] + '/fm_outcomes.js', 'utf8'), ctx);
const doc = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
ctx.SiftOutcomes.setDoc(doc);
const rows = ctx.SiftOutcomes.rankedFor(process.argv[3], Number(process.argv[4]), process.argv[5], 'all');
process.stdout.write(JSON.stringify(rows.map((e) => e.id)));
"""
        out = __import__("subprocess").run(["node", "-e", script, str(ROOT), str(doc_path), view, str(window), src],
                                           capture_output=True, text=True, check=True).stdout
        return json.loads(out)

    def test_page_ranking_matches_python_ranking(self):
        p = ROOT / "data" / "disclosure_outcomes.json"
        if not p.is_file():
            self.skipTest("not generated")
        doc = json.loads(p.read_text())
        as_of = fo.parse_date(doc.get("latest_price_date") or doc["as_of"])
        events = [e for e in doc["events"] if not e.get("archived")]
        for view in ("buys", "sales"):
            for window in (5, 20, 60):
                for src in ("all", "congress", "insiders", "funds"):
                    js = self.run_js(p, view, window, src)
                    py = [e["id"] for e in fo.rank_events(events, view, window, src, as_of=as_of)]
                    self.assertEqual(js, py, (view, window, src))

    def test_share_link_points_at_the_top_default_story(self):
        p, s = ROOT / "data" / "disclosure_outcomes.json", ROOT / "data" / "share_links.json"
        if not (p.is_file() and s.is_file()):
            self.skipTest("not generated")
        top = self.run_js(p, "buys", 20, "all")
        link = json.loads(s.read_text())["disclosure_story"]
        self.assertEqual(link["id"], top[0])
        self.assertIn("story=" + top[0], link["path"])


if __name__ == "__main__":
    unittest.main()
