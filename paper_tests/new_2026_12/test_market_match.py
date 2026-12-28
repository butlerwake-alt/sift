"""Run with python paper_tests/new_2026_12/test_market_match.py."""
from datetime import datetime, timezone
import unittest
import pandas as pd
from market_match import calendar, reading, YAHOO, BACKUP


class TestMatch(unittest.TestCase):
    now = datetime(2026,12,28,23,tzinfo=timezone.utc)

    def test_exchange_calendar(self):
        for stamp, expected in [('2026-12-24T18:15','2026-12-23'),
                                ('2026-12-25T22:00','2026-12-24'),
                                ('2026-12-27T14:00','2026-12-24'),
                                ('2026-12-28T21:31','2026-12-28')]:
            dates, due = calendar(pd.Timestamp(stamp, tz='UTC'))
            self.assertEqual(str(dates[-1].date()), expected)
            self.assertGreater(due, pd.Timestamp(stamp, tz='UTC'))

    def test_backup(self):
        dates, _ = calendar(self.now)
        rows = [{"t":str(d.date()),"a":i+1} for i,d in enumerate(dates)]
        def get(url):
            if url == YAHOO:
                raise OSError("simulated outage")
            self.assertEqual(url, BACKUP)
            return {"data": rows}
        self.assertEqual(reading("SPY", self.now, get)["condition"], "Uptrend")
        rows.pop(15)
        self.assertIsNone(reading("SPY", self.now, get))

    def test_btc_excludes_unfinished_day(self):
        rows = [[int(d.timestamp()),0,0,0,100] for d in pd.date_range("2026-05-01","2026-12-28",tz="UTC")]
        self.assertEqual(reading("BTC", self.now, lambda _:rows)["asof"],"2026-12-27")


if __name__ == "__main__":
    unittest.main()
