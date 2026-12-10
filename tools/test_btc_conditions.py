#!/usr/bin/env python3
"""Bitcoin conditions board: data schema, analyst staleness rule, no-leak guard, page wiring. Paper / educational only."""
from __future__ import annotations

import importlib.util
import json
import os
import re
import sys
import tempfile
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
# Forbidden in anything the board serves (built from parts so this file does not itself contain them).
FORBIDDEN = [re.compile(p, re.I) for p in (
    "alpha" + r"\W?" + "doct" + "rine", "alej" + "andro", "trade" + r"\W?" + "grade", r"x\.com", r"twitter\.com", r"status/\d{6,}")]
SERVED = ["conditions.html", "conditions.js", "conditions.css", "data/btc_conditions.json",
          "tools/btc_conditions.py", "tools/set_analyst_read.py"]


def read(name):
    return (HERE / name).read_text(encoding="utf-8")


def load_tool(analyst_path):
    os.environ["SIFT_ANALYST_FILE"] = str(analyst_path)
    spec = importlib.util.spec_from_file_location("btc_conditions_under_test", HERE / "tools" / "btc_conditions.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_json_schema_and_ranges():
    d = json.loads(read("data/btc_conditions.json"))
    for k in ("builtAt", "as_of_date", "as_of_label", "composite", "band", "n_inputs", "n_sift", "n_extreme",
              "btc", "direction", "groups", "chart", "stale_feeds"):
        assert k in d, k
    assert 0 <= d["composite"] <= 100
    assert d["band"] in ("Calm", "Elevated", "High", "Extreme")
    assert d["direction"]["label"] in ("Bullish", "Neutral", "Bearish")
    assert d["direction"]["caption"] == "A guide, not a forecast."
    assert d["direction"]["rule"] == "possible_direction_v1"
    votes = d["direction"]["votes"]
    assert sum(votes.values()) == d["direction"]["vote_sum"]
    s = d["direction"]["vote_sum"]
    assert d["direction"]["label"] == ("Bullish" if s >= 2 else "Bearish" if s <= -2 else "Neutral")
    ch = d["chart"]
    assert len(ch["dates"]) == len(ch["score"]) == len(ch["price"]) >= 300
    ids = [r["id"] for g in d["groups"] for r in g["rows"]]
    assert "analyst_read" in ids and len(ids) == len(set(ids))
    for g in d["groups"]:
        for r in g["rows"]:
            assert r["status"] in ("ok", "stale", "n/a")
            if r["status"] == "ok":
                assert 0 <= r["percentile"] <= 100
    labels = [r["label"] for g in d["groups"] for r in g["rows"]]
    assert "Analyst stress read" in labels


def test_composite_is_equal_weight_mean():
    d = json.loads(read("data/btc_conditions.json"))
    ok = [r["percentile"] for g in d["groups"] for r in g["rows"] if r["status"] == "ok"]
    assert len(ok) == d["n_inputs"]
    assert abs(sum(ok) / len(ok) - d["composite"]) <= 0.15


def test_analyst_staleness_rule():
    with tempfile.TemporaryDirectory() as td:
        f = Path(td) / "a.json"
        f.write_text(json.dumps({"stress_score": 85, "stress_post_date": "2026-12-06T12:00:00Z", "lean": "bearish",
                                 "lean_date": "2026-12-06T12:00:00Z"}))
        tool = load_tool(f)
        fresh = tool.read_analyst(date(2026, 12, 20))       # 14 days: still fresh
        assert fresh["score_fresh"] and fresh["lean_fresh"] and fresh["lean_vote"] == -1
        stale = tool.read_analyst(date(2026, 12, 21))       # 15 days: stale, dropped
        assert not stale["score_fresh"] and not stale["lean_fresh"]
        f.write_text(json.dumps({"stress_score": 140, "lean": "sideways"}))   # invalid values are ignored
        bad = tool.read_analyst(date(2026, 12, 6))
        assert bad["score"] is None and bad["lean_vote"] is None
        f.write_text("not json")
        assert tool.read_analyst(date(2026, 12, 6))["score"] is None
        (Path(td) / "a.json").unlink()
        assert tool.read_analyst(date(2026, 12, 6))["score"] is None   # missing file never raises


def test_no_forbidden_names_or_urls_in_served_files():
    for name in SERVED:
        text = read(name)
        for rx in FORBIDDEN:
            assert not rx.search(text), f"{name} matches {rx.pattern}"
    assert not re.search(r"https?://", read("data/btc_conditions.json"))


def test_page_wiring():
    html = read("conditions.html")
    assert "Bitcoin conditions board" in html and "Research-only" in html and "What this is / isn't" in html
    assert "Why we picked this" in html and "Public market commentary" in html
    assert 'id="cond-board"' in html and "conditions.js" in html and "conditions.css" in html
    assert 'class="tabbar"' in html and "site-chrome.js" in html and "not financial advice" in html.lower()
    js = read("conditions.js")
    assert "Possible direction" in js and "A guide, not a forecast." in js and "data/btc_conditions.json" in js
    idx = read("index.html")
    assert 'id="conditions-home"' in idx and "conditions.js" in idx
    assert idx.index('id="more-desk"') < idx.index('id="conditions-home"') < idx.index('id="markets"')
    chrome = read("site-chrome.js")
    assert chrome.count("conditions.html") >= 2
    pub = read("publish.sh")
    assert "btc_conditions.py" in pub and "--btc-conditions-only" in pub and "conditions.html" in pub


def main():
    failed = 0
    for fn in (test_json_schema_and_ranges, test_composite_is_equal_weight_mean, test_analyst_staleness_rule,
               test_no_forbidden_names_or_urls_in_served_files, test_page_wiring):
        try:
            fn()
            print("PASS", fn.__name__)
        except Exception as exc:  # noqa: BLE001
            failed += 1
            print("FAIL", fn.__name__, exc)
    if failed:
        sys.exit(1)
    print("All btc_conditions tests passed.")


if __name__ == "__main__":
    main()
