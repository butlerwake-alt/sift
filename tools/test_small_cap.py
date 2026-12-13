#!/usr/bin/env python3
"""Small-Cap Stock Alerts: schema and policy, ingestion, deduplication, concurrency, malformed input,
producer ledger (delivery and publication retry independently), nightly-build preservation, page structure.
Browser checks live in tools/small_cap/e2e_preview.py."""
from __future__ import annotations

import copy
import http.server
import json
import os
import re
import shutil
import subprocess
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE / "tools"))

from small_cap import feed, gitsync, ingest, preview, producer, schema  # noqa: E402

FIXTURES = HERE / "tools" / "small_cap" / "fixtures"
POLICY = schema.load_policy()


def load_fixture(name="preview_new_catalyst.json") -> dict:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def prod_alert(**over) -> dict:
    """A record that is valid in production: no preview marker, reserved hosts replaced."""
    a = load_fixture()
    a.pop("preview_fixture")
    a["evidence"] = [
        {"kind": "sec_filing", "label": "Form 8-K", "url": "https://www.sec.gov/Archives/edgar/data/1/x-8k.htm", "published_at": "2026-12-03T14:05:00Z"},
        {"kind": "company_ir", "label": "Press release", "url": "https://investors.fixturerobotics.com/news/1", "published_at": "2026-12-03T14:05:00Z"},
    ]
    a["financing"]["source"] = {"label": "Form 10-Q", "url": "https://www.sec.gov/Archives/edgar/data/1/x-10q.htm", "retrieved_at": "2026-12-03T16:15:00Z"}
    a.update(over)
    a["id"] = schema.make_id(a["ticker"], a["alert_type"], a["evidence_public_at"], a["evidence"][0]["url"])
    return a


def errors(a, preview_mode=False):
    return schema.validate_alert(a, POLICY, preview=preview_mode, now=schema.parse_ts("2026-12-04T00:00:00Z"))


# ---------------------------------------------------------------- schema and policy

def test_fixtures_valid_in_preview_only():
    for name in ("preview_new_catalyst.json", "preview_risk_update.json"):
        a = load_fixture(name)
        assert errors(a, True) == []
        assert any("preview_fixture" in e for e in errors(a, False))
        stripped = {k: v for k, v in a.items() if k != "preview_fixture"}
        if name == "preview_new_catalyst.json":
            assert any("reserved" in e for e in errors(stripped, False))


def test_production_ready_record_is_valid():
    assert errors(prod_alert()) == []


def test_policy_exposes_thresholds_and_pending_values():
    assert POLICY["policy_version"] == 1 and POLICY["status"] == "provisional"
    t = POLICY["thresholds"]
    for key in ("market_cap_usd", "already_moved_pct", "min_avg_daily_dollar_volume_usd", "runway_warning_months"):
        assert key in t
    for path in POLICY["values_to_supply"]:
        node = POLICY
        for part in path.split("."):
            node = node[part]
    assert {x["id"] for x in POLICY["alert_types"]} == {"new_catalyst", "follow_up", "risk_update"}


def mutate(fn):
    a = prod_alert()
    fn(a)
    return a


BAD = {
    "social evidence": (lambda a: a["evidence"].append({"kind": "company_ir", "label": "post", "url": "https://x.com/someone/status/1", "published_at": "2026-12-03T14:05:00Z"}), "social or rumor"),
    "social only": (lambda a: a.update(evidence=[{"kind": "other_public", "label": "blog", "url": "https://news.fixturerobotics.com/a", "published_at": "2026-12-03T14:05:00Z"}]), "at least one SEC filing"),
    "rumor kind": (lambda a: a["evidence"][1].update(kind="rumor"), "rumors and social posts"),
    "http url": (lambda a: a["evidence"][1].update(url="http://investors.fixturerobotics.com/n"), "https"),
    "credentials url": (lambda a: a["evidence"][1].update(url="https://user:pw@investors.fixturerobotics.com/n"), "credentials"),
    "ip url": (lambda a: a["evidence"][1].update(url="https://203.0.113.9/n"), "IP address"),
    "localhost url": (lambda a: a["evidence"][1].update(url="https://localhost/n"), "public domain"),
    "javascript url": (lambda a: a["evidence"][1].update(url="javascript:alert(1)"), "https"),
    "custom port": (lambda a: a["evidence"][1].update(url="https://investors.fixturerobotics.com:8443/n"), "port"),
    "fake sec host": (lambda a: a["evidence"][0].update(url="https://sec.gov.evil-site.net/a"), "sec.gov"),
    "html in copy": (lambda a: a.update(what_changed="The company <script>alert(1)</script> won."), "angle brackets"),
    "buy advice": (lambda a: a.update(why_now="You should buy this before the open."), "advice"),
    "return multiple": (lambda a: a.update(already_moved="This could be a 10x return from here."), "advice"),
    "holdings": (lambda a: a.update(headline="My position in FXTR just got bigger"), "advice"),
    "chat content": (lambda a: a.update(why_now="As discussed in the group chat, this looks good."), "advice"),
    "price target": (lambda a: a.update(why_now="Our price target is $9."), "advice"),
    "unknown field": (lambda a: a.update(chat_excerpt="private"), "not a recognised field"),
    "nested unknown": (lambda a: a["market_cap"].update(note="x"), "not a recognised field"),
    "no risks": (lambda a: a.update(risks=[]), "risks"),
    "no invalidation": (lambda a: a.update(invalidation=[]), "invalidation"),
    "otc exchange": (lambda a: a.update(exchange="OTC"), "exchange"),
    "bad sector": (lambda a: a.update(sector="biotech"), "sector"),
    "cap above ceiling": (lambda a: a["market_cap"].update(value_usd=9_000_000_000), "ceiling"),
    "cap unavailable": (lambda a: a["market_cap"].update(value_usd=None, as_of=None, source=None), "verified market cap"),
    "figure without source": (lambda a: a["price_at_alert"].update(source=None), "required whenever"),
    "future publish": (lambda a: a.update(published_at="2026-12-05T00:00:00Z"), "future"),
    "id ticker mismatch": (lambda a: a.update(id="sca_20261203_ZZZZ_e2b69725"), "ticker segment"),
    "id date mismatch": (lambda a: a.update(id="sca_20261201_FXTR_e2b69725"), "date segment"),
    "pct mismatch": (lambda a: a["price_move"].update(pct=40.0), "does not match"),
    "timing lie": (lambda a: a.update(timing="update"), "must be 'early'"),
    "stale new catalyst": (lambda a: a.update(evidence_public_at="2026-11-20T00:00:00Z"), "older than"),
    "bad evidence type for alert": (lambda a: a.update(evidence_type="risk_disclosure"), "cannot support"),
    "negative runway": (lambda a: a["financing"].update(runway_months=-1), "negative"),
    "bool as number": (lambda a: a["market_cap"].update(value_usd=True), "number"),
}


@pytest.mark.parametrize("name", sorted(BAD))
def test_rejects(name):
    fn, needle = BAD[name]
    errs = errors(mutate(fn))
    assert errs, name
    assert any(needle.lower() in e.lower() for e in errs), (name, errs)


def test_already_moved_stock_cannot_be_new_catalyst():
    a = prod_alert()
    a["price_move"].update(pct=31.0, to_price_usd=5.19)
    a["price_at_alert"]["value_usd"] = 5.19
    a["timing"] = "update"
    errs = errors(a)
    assert any("update (follow_up or risk_update)" in e for e in errs)
    a["alert_type"] = "follow_up"
    a["id"] = schema.make_id(a["ticker"], "follow_up", a["evidence_public_at"], a["evidence"][0]["url"])
    assert errors(a) == []


def test_unavailable_figures_are_allowed_but_never_early():
    a = prod_alert(alert_type="follow_up", timing="unconfirmed")
    a["price_at_alert"] = {"value_usd": None, "as_of": None, "source": None}
    a["price_move"] = {"pct": None, "from_price_usd": None, "from_as_of": None, "to_price_usd": None, "to_as_of": None, "as_of": None, "source": None}
    a["volume_liquidity"] = {"avg_daily_volume_shares": None, "avg_daily_dollar_volume_usd": None, "latest_volume_shares": None, "window_days": None, "as_of": None, "source": None}
    a["financing"] = {"cash_usd": None, "quarterly_burn_usd": None, "runway_months": None, "dilution_note": None, "as_of": None, "source": None}
    a["id"] = schema.make_id(a["ticker"], "follow_up", a["evidence_public_at"], a["evidence"][0]["url"])
    assert errors(a) == []
    a["timing"] = "early"
    assert any("must be 'unconfirmed'" in e for e in errors(a))


def test_id_is_stable_for_the_same_evidence():
    a = prod_alert()
    b = prod_alert(published_at="2026-12-03T18:00:00Z")
    assert a["id"] == b["id"]
    assert schema.ID_RE.match(a["id"])


# ---------------------------------------------------------------- ingestion

def new_store(tmp_path) -> Path:
    data = tmp_path / "data"
    feed.reset_check(data)
    feed.rebuild_feed(data)
    return data


def event_file(tmp_path, alert, name="event.json", action="small_cap_alert") -> Path:
    p = tmp_path / name
    p.write_text(json.dumps({"action": action, "client_payload": {"alert": alert}}), encoding="utf-8")
    return p


def test_launch_feed_is_empty_and_has_no_check_time():
    doc = json.loads((HERE / "data/small_cap_alerts/feed.json").read_text())
    assert doc["alerts"] == [] and doc["alert_count"] == 0 and doc["last_alert_published_at"] is None
    check = json.loads((HERE / "data/small_cap_alerts/last_check.json").read_text())
    assert check["checked_at"] is None and check["scanner_id"] is None
    assert list((HERE / "data/small_cap_alerts/alerts").glob("*.json")) == []
    assert feed.verify_store(HERE / "data/small_cap_alerts") == []


def test_add_duplicate_conflict_and_ordering(tmp_path):
    data = new_store(tmp_path)
    a = load_fixture()
    b = load_fixture("preview_risk_update.json")
    r1 = feed.ingest_alert(data, a, policy=POLICY, preview=True)
    assert r1["result"] == "added" and r1["changed"]
    before = (data / "feed.json").read_bytes()
    r2 = feed.ingest_alert(data, a, policy=POLICY, preview=True)
    assert r2["result"] == "duplicate" and not r2["changed"]
    assert (data / "feed.json").read_bytes() == before
    changed = dict(a, headline="A different headline")
    r3 = feed.ingest_alert(data, changed, policy=POLICY, preview=True)
    assert r3["result"] == "rejected" and "already exists" in r3["errors"][0]
    assert feed.ingest_alert(data, b, policy=POLICY, preview=True)["result"] == "added"
    doc = json.loads((data / "feed.json").read_text())
    assert [x["id"] for x in doc["alerts"]] == [b["id"], a["id"]]  # newest first
    assert doc["alert_count"] == 2 and doc["last_alert_published_at"] == b["published_at"]
    assert len(list((data / "alerts").glob("*.json"))) == 2


def test_concurrent_writers_on_one_directory_never_drop_a_card(tmp_path):
    data = new_store(tmp_path)
    alerts = []
    for i in range(10):
        x = load_fixture()
        x["ticker"] = "QA" + "ABCDEFGHIJ"[i]
        x["published_at"] = f"2026-12-03T16:{20 + i}:00Z"
        x["evidence"][0]["url"] = f"https://www.sec.gov/Archives/edgar/data/0/q-{i}.htm"
        x["id"] = schema.make_id(x["ticker"], x["alert_type"], x["evidence_public_at"], x["evidence"][0]["url"])
        alerts.append(x)
    with ThreadPoolExecutor(10) as pool:
        results = list(pool.map(lambda a: feed.ingest_alert(data, a, policy=POLICY, preview=True), alerts))
    assert [r["result"] for r in results] == ["added"] * 10
    doc = json.loads((data / "feed.json").read_text())
    assert sorted(a["id"] for a in doc["alerts"]) == sorted(a["id"] for a in alerts)
    assert [a["published_at"] for a in doc["alerts"]] == sorted((a["published_at"] for a in alerts), reverse=True)


def test_malformed_records_preserve_last_good_feed(tmp_path):
    data = new_store(tmp_path)
    feed.ingest_alert(data, load_fixture(), policy=POLICY, preview=True)
    good = (data / "feed.json").read_bytes()
    files = sorted(p.name for p in (data / "alerts").iterdir())
    for bad in (
        {"id": "nope"}, [], "string", None,
        dict(load_fixture("preview_risk_update.json"), evidence=[]),
        dict(load_fixture("preview_risk_update.json"), evidence=[{"kind": "x"}]),
        {**load_fixture("preview_risk_update.json"), "extra": 1},
    ):
        res = feed.ingest_alert(data, bad, policy=POLICY, preview=True)
        assert res["result"] == "rejected" and res["errors"]
    assert (data / "feed.json").read_bytes() == good
    assert sorted(p.name for p in (data / "alerts").iterdir()) == files


def test_corrupt_record_file_blocks_feed_rebuild_but_keeps_feed(tmp_path):
    data = new_store(tmp_path)
    feed.ingest_alert(data, load_fixture(), policy=POLICY, preview=True)
    good = (data / "feed.json").read_bytes()
    (data / "alerts" / "sca_20261203_BAD_00000000.json").write_text("{not json")
    res = feed.ingest_alert(data, load_fixture("preview_risk_update.json"), policy=POLICY, preview=True)
    assert res["result"] == "rejected"
    assert (data / "feed.json").read_bytes() == good
    assert not (data / "alerts" / f"{load_fixture('preview_risk_update.json')['id']}.json").exists()


def test_ingest_cli_event_shapes(tmp_path):
    data = new_store(tmp_path)
    a = load_fixture()
    ok = event_file(tmp_path, a)
    assert ingest.main(["alert", "--event", str(ok), "--data-dir", str(data), "--mode", "preview"]) == 0
    wrong = event_file(tmp_path, a, "wrong.json", action="other_event")
    assert ingest.main(["alert", "--event", str(wrong), "--data-dir", str(data), "--mode", "preview"]) == 2
    extra = tmp_path / "extra.json"
    extra.write_text(json.dumps({"action": "small_cap_alert", "client_payload": {"alert": a, "token": "x"}}))
    assert ingest.main(["alert", "--event", str(extra), "--data-dir", str(data), "--mode", "preview"]) == 2
    big = tmp_path / "big.json"
    big.write_text("x" * (ingest.MAX_EVENT_BYTES + 1))
    assert ingest.main(["alert", "--event", str(big), "--data-dir", str(data), "--mode", "preview"]) == 2
    notjson = tmp_path / "bad.json"
    notjson.write_text("{")
    assert ingest.main(["alert", "--event", str(notjson), "--data-dir", str(data), "--mode", "preview"]) == 2


def test_production_ingest_refuses_fixtures_and_preview_cannot_touch_production(tmp_path):
    data = new_store(tmp_path)
    ev = event_file(tmp_path, load_fixture())
    assert ingest.main(["alert", "--event", str(ev), "--data-dir", str(data)]) == 2
    assert feed.load_records(data) == []
    assert ingest.main(["alert", "--event", str(ev), "--mode", "preview"]) == 2  # default data dir is production
    assert list((HERE / "data/small_cap_alerts/alerts").glob("*.json")) == []


# ---------------------------------------------------------------- scanner check

def check_report(**over):
    r = {"schema_version": 1, "policy_version": 1, "scanner_id": "sift-scanner", "checked_at": "2026-12-04T12:00:00Z",
         "candidates_reviewed": 14, "alerts_submitted": 0, "run_id": "run-1"}
    r.update(over)
    return r


def test_check_time_only_from_valid_scanner_reports(tmp_path):
    data = new_store(tmp_path)
    now = schema.parse_ts("2026-12-04T12:01:00Z")
    assert feed.ingest_check(data, check_report(), policy=POLICY, now=now)["result"] == "recorded"
    assert json.loads((data / "last_check.json").read_text())["checked_at"] == "2026-12-04T12:00:00Z"
    assert feed.ingest_check(data, check_report(checked_at="2026-12-04T11:00:00Z"), policy=POLICY, now=now)["result"] == "stale"
    assert feed.ingest_check(data, check_report(checked_at="2026-12-04T12:30:00Z"), policy=POLICY,
                             now=schema.parse_ts("2026-12-04T12:31:00Z"))["result"] == "throttled"
    later = schema.parse_ts("2026-12-04T13:10:00Z")
    assert feed.ingest_check(data, check_report(checked_at="2026-12-04T13:05:00Z"), policy=POLICY, now=later)["result"] == "recorded"
    for bad in (check_report(scanner_id="preview-bot"), check_report(checked_at="2030-01-01T00:00:00Z"), check_report(candidates_reviewed=-1),
                check_report(extra=1), {"scanner_id": "x"}):
        res = feed.ingest_check(tmp_path / "other", bad, policy=POLICY, now=later)
        assert res["result"] == "rejected", bad
    assert not (tmp_path / "other" / "last_check.json").exists()
    assert feed.ingest_check(tmp_path / "other3", check_report(), policy=POLICY, now=later)["result"] == "recorded"
    assert feed.ingest_check(tmp_path / "other2", check_report(scanner_id="preview-bot"), policy=POLICY, preview=True, now=later)["result"] == "recorded"


# ---------------------------------------------------------------- git: replay, concurrency, nightly

def git(cwd, *args, check=True):
    return subprocess.run(["git", "-C", str(cwd), *args], capture_output=True, text=True, check=check)


@pytest.fixture
def remote(tmp_path, monkeypatch):
    monkeypatch.setenv("SMALL_CAP_GIT_NAME", "test")
    monkeypatch.setenv("SMALL_CAP_GIT_EMAIL", "test@example.invalid")
    bare = tmp_path / "origin.git"
    subprocess.run(["git", "init", "--bare", "-b", "main", str(bare)], check=True, capture_output=True)
    seed = tmp_path / "seed"
    (seed / "data" / "small_cap_alerts" / "alerts").mkdir(parents=True)
    subprocess.run(["git", "init", "-b", "main", str(seed)], check=True, capture_output=True)
    feed.rebuild_feed(seed / "data" / "small_cap_alerts")
    (seed / "data.js").write_text("var SIFT={};\n")
    git(seed, "add", "-A")
    git(seed, "-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-m", "seed")
    git(seed, "remote", "add", "origin", str(bare))
    git(seed, "push", "origin", "main")
    return bare


def clone(tmp_path, bare, name):
    dest = tmp_path / name
    subprocess.run(["git", "clone", "-q", str(bare), str(dest)], check=True)
    return dest


def push_alert(work, alert, name):
    ev = work.parent / f"{name}.json"
    ev.write_text(json.dumps({"action": "small_cap_alert", "client_payload": {"alert": alert}}))
    return ingest.main(["alert", "--event", str(ev), "--repo", str(work), "--data-dir", str(work / "data" / "small_cap_alerts"),
                        "--mode", "preview", "--push"])


def origin_ids(bare) -> list[str]:
    text = subprocess.run(["git", "--git-dir", str(bare), "show", "main:data/small_cap_alerts/feed.json"], capture_output=True, text=True, check=True).stdout
    return [a["id"] for a in json.loads(text)["alerts"]]


def test_replay_creates_no_second_commit_or_card(tmp_path, remote):
    w = clone(tmp_path, remote, "w1")
    a = load_fixture()
    assert push_alert(w, a, "e1") == 0
    head = git(w, "rev-parse", "HEAD").stdout
    assert origin_ids(remote) == [a["id"]]
    assert push_alert(w, a, "e2") == 0
    assert push_alert(clone(tmp_path, remote, "w2"), a, "e3") == 0
    assert git(w, "fetch", "-q", "origin") is not None
    assert git(w, "rev-parse", "origin/main").stdout == head
    assert origin_ids(remote) == [a["id"]]


def test_two_alerts_in_quick_succession_both_survive(tmp_path, remote):
    a, b = load_fixture(), load_fixture("preview_risk_update.json")
    w1, w2 = clone(tmp_path, remote, "w1"), clone(tmp_path, remote, "w2")
    with ThreadPoolExecutor(2) as pool:
        codes = list(pool.map(lambda args: push_alert(*args), [(w1, a, "ea"), (w2, b, "eb")]))
    assert codes == [0, 0]
    assert sorted(origin_ids(remote)) == sorted([a["id"], b["id"]])


def test_many_concurrent_alerts_all_survive(tmp_path, remote):
    alerts = []
    for i in range(6):
        x = load_fixture()
        x["ticker"] = "FX" + "ABCDEF"[i]
        x["published_at"] = f"2026-12-03T16:{20 + i}:00Z"
        x["evidence"][0]["url"] = f"https://www.sec.gov/Archives/edgar/data/0/fixture-{i}.htm"
        x["id"] = schema.make_id(x["ticker"], x["alert_type"], x["evidence_public_at"], x["evidence"][0]["url"])
        alerts.append(x)
    works = [clone(tmp_path, remote, f"c{i}") for i in range(6)]
    with ThreadPoolExecutor(6) as pool:
        codes = list(pool.map(lambda i: push_alert(works[i], alerts[i], f"ev{i}"), range(6)))
    assert codes == [0] * 6
    assert sorted(origin_ids(remote)) == sorted(a["id"] for a in alerts)
    final = clone(tmp_path, remote, "final")
    assert feed.verify_store(final / "data" / "small_cap_alerts") == [] or all("reserved" in p or "preview" in p for p in feed.verify_store(final / "data" / "small_cap_alerts"))


def test_rejected_push_input_leaves_origin_untouched(tmp_path, remote):
    w = clone(tmp_path, remote, "w")
    head = git(w, "rev-parse", "origin/main").stdout
    assert push_alert(w, {"id": "bad"}, "bad") == 2
    git(w, "fetch", "-q", "origin")
    assert git(w, "rev-parse", "origin/main").stdout == head


def test_nightly_build_preserves_archive(tmp_path, remote):
    """Mirrors the tail of publish.sh: a box checkout that is behind origin commits its own changes, pulls --rebase, pushes."""
    box = clone(tmp_path, remote, "box")
    a, b = load_fixture(), load_fixture("preview_risk_update.json")
    ci = clone(tmp_path, remote, "ci")
    assert push_alert(ci, a, "n1") == 0
    assert push_alert(ci, b, "n2") == 0
    (box / "data.js").write_text("var SIFT={nightly:true};\n")
    git(box, "add", "-A")
    git(box, "-c", "user.name=box", "-c", "user.email=b@example.invalid", "commit", "-q", "-m", "Paper results update")
    # The rebase rewrites the box commit, so it needs a committer identity of its own (CI boxes may have no global git config).
    assert git(box, "-c", "user.name=box", "-c", "user.email=b@example.invalid", "pull", "--rebase", "-q", "origin", "main", check=False).returncode == 0
    git(box, "push", "-q", "origin", "main")
    assert sorted(origin_ids(remote)) == sorted([a["id"], b["id"]])
    assert git(box, "show", "HEAD:data.js").stdout.strip().endswith("nightly:true};")
    assert len(list((box / "data/small_cap_alerts/alerts").glob("sca_*.json"))) == 2


def test_no_nightly_script_writes_the_alert_store():
    for path in ("build_data.py", "build_research.py", "tools/refresh_markets.py", "tools/follow_money.py", "tools/xrp_alerts.py", "tools/xrp_news.py"):
        text = (HERE / path).read_text(encoding="utf-8")
        assert "small_cap_alerts" not in text, path
    publish = (HERE / "publish.sh").read_text(encoding="utf-8")
    assert "ingest.py verify" in publish and "small-cap-alerts.html" in publish


# ---------------------------------------------------------------- producer

class RecordingChannel:
    name = "recording"
    def __init__(self, fail_times=0, ambiguous=False):
        self.sent, self.fail_times, self.ambiguous = [], fail_times, ambiguous
    def send(self, note):
        if self.fail_times:
            self.fail_times -= 1
            raise producer.DeliveryError("boom", ambiguous=self.ambiguous)
        self.sent.append(note)


class RecordingPublisher:
    def __init__(self, fail_times=0):
        self.events, self.fail_times = [], fail_times
    def send(self, event_type, payload):
        if self.fail_times:
            self.fail_times -= 1
            raise producer.DeliveryError("HTTP 500")
        self.events.append((event_type, payload))


def make_producer(tmp_path, channel, publisher, feed_url=None):
    return producer.Producer(producer.Ledger(tmp_path / "ledger"), POLICY, channel, publisher, preview=True, feed_url=feed_url)


def test_notification_carries_the_alert_id_and_permanent_link():
    a = load_fixture()
    note = producer.build_notification(a, POLICY)
    assert note["alert_id"] == a["id"]
    assert note["link"] == f"https://butlerwake-alt.github.io/sift/small-cap-alerts.html?alert={a['id']}"
    assert a["id"] in note["body"] and note["link"] in note["body"]
    for banned in ("buy", "target", "10x"):
        assert banned not in note["body"].lower()


def test_delivery_and_publication_retry_independently(tmp_path):
    ch, pub = RecordingChannel(fail_times=1), RecordingPublisher()
    p = make_producer(tmp_path, ch, pub)
    a = load_fixture()
    assert p.submit(a)["result"] == "queued"
    assert p.submit(a)["result"] == "duplicate"
    p.process_all()
    e = p.ledger.load(a["id"])
    assert e["delivery"]["status"] == "failed" and e["publication"]["status"] == "dispatched"
    assert len(pub.events) == 1 and pub.events[0][1] == {"alert": a}
    p.process_all()
    e = p.ledger.load(a["id"])
    assert e["delivery"]["status"] == "sent" and len(ch.sent) == 1
    assert len(pub.events) == 1  # publication was not repeated
    p.process_all()
    assert len(ch.sent) == 1 and len(pub.events) == 1  # nothing repeats once both are done


def test_publication_failure_does_not_repeat_the_notification(tmp_path):
    ch, pub = RecordingChannel(), RecordingPublisher(fail_times=2)
    p = make_producer(tmp_path, ch, pub)
    a = load_fixture()
    p.submit(a)
    p.process_all()
    p.process_all()
    e = p.ledger.load(a["id"])
    assert e["delivery"]["status"] == "sent" and len(ch.sent) == 1
    assert e["publication"]["status"] == "failed" and e["publication"]["attempts"] == 2
    p.process_all()
    assert p.ledger.load(a["id"])["publication"]["status"] == "dispatched" and len(ch.sent) == 1 and len(pub.events) == 1


def test_missing_channel_keeps_delivery_pending_but_publishes(tmp_path):
    pub = RecordingPublisher()
    p = make_producer(tmp_path, None, pub)
    a = load_fixture()
    p.submit(a)
    p.process_all()
    e = p.ledger.load(a["id"])
    assert e["delivery"]["status"] == "pending" and "no private delivery channel" in e["delivery"]["last_error"]
    assert e["delivery"]["attempts"] == 0 and len(pub.events) == 1
    p.channel = RecordingChannel()
    p.process_all()
    assert p.ledger.load(a["id"])["delivery"]["status"] == "sent"


def test_ambiguous_delivery_is_not_blindly_resent(tmp_path):
    ch = RecordingChannel(fail_times=1, ambiguous=True)
    p = make_producer(tmp_path, ch, RecordingPublisher())
    a = load_fixture()
    p.submit(a)
    p.process_all()
    assert p.ledger.load(a["id"])["delivery"]["status"] == "unknown"
    p.process_all()
    assert ch.sent == []
    p.process_all(resend=a["id"])
    assert len(ch.sent) == 1 and p.ledger.load(a["id"])["delivery"]["status"] == "sent"


def test_overlapping_producer_runs_send_one_notification(tmp_path):
    import time

    class Slow(RecordingChannel):
        def send(self, note):
            time.sleep(0.3)
            super().send(note)

    ch, pub = Slow(), RecordingPublisher()
    a = load_fixture()
    p1, p2 = make_producer(tmp_path, ch, pub), make_producer(tmp_path, ch, pub)
    p1.submit(a)
    with ThreadPoolExecutor(2) as pool:
        list(pool.map(lambda p: p.process_all(), [p1, p2]))
    assert len(ch.sent) == 1 and len(pub.events) == 1


def test_producer_rejects_invalid_records_before_any_side_effect(tmp_path):
    ch, pub = RecordingChannel(), RecordingPublisher()
    p = make_producer(tmp_path, ch, pub)
    bad = load_fixture()
    bad["why_now"] = "You should buy this today."
    assert p.submit(bad)["result"] == "rejected"
    p.process_all()
    assert ch.sent == [] and pub.events == [] and p.ledger.all() == []


def test_producer_fills_owned_fields_for_scanner_candidates(tmp_path):
    p = make_producer(tmp_path, RecordingChannel(), RecordingPublisher())
    cand = load_fixture()
    for k in ("id", "timing", "published_at", "schema_version", "policy_version"):
        cand.pop(k)
    # The fixture's evidence date is fixed; keep it inside the 7-day New Catalyst window relative to the real clock.
    from datetime import datetime, timedelta, timezone
    cand["evidence_public_at"] = (datetime.now(timezone.utc) - timedelta(hours=2)).replace(microsecond=0).strftime("%Y-%m-%dT%H:%M:%SZ")
    res = p.submit(cand)
    assert res["result"] == "queued" and schema.ID_RE.match(res["id"])
    rec = p.ledger.load(res["id"])["record"]
    assert rec["timing"] == "early" and TS_OK(rec["published_at"])


def TS_OK(v):
    return bool(schema.TS_RE.match(v))


def test_confirm_marks_published_only_when_feed_lists_the_alert(tmp_path):
    a = load_fixture()
    state = {"ids": []}

    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            body = json.dumps({"alerts": [{"id": i} for i in state["ids"]]}).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        def log_message(self, *a):
            pass

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        url = f"http://127.0.0.1:{srv.server_address[1]}/feed.json"
        pub = RecordingPublisher()
        p = make_producer(tmp_path, RecordingChannel(), pub, feed_url=url)
        p.submit(a)
        p.process_all()
        assert p.ledger.load(a["id"])["publication"]["status"] == "dispatched"
        state["ids"] = [a["id"]]
        p.process_all()
        e = p.ledger.load(a["id"])
        assert e["publication"]["status"] == "published" and len(pub.events) == 1
    finally:
        srv.shutdown()


class Capture(http.server.BaseHTTPRequestHandler):
    calls: list = []
    def do_POST(self):
        n = int(self.headers.get("Content-Length", 0))
        Capture.calls.append((self.path, dict(self.headers), self.rfile.read(n)))
        self.send_response(204 if "dispatches" in self.path else 200)
        self.send_header("Content-Length", "0")
        self.end_headers()
    def log_message(self, *a):
        pass


def test_real_http_channels_and_dispatch_request_shape(tmp_path):
    Capture.calls = []
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Capture)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    try:
        a = load_fixture()
        note = producer.build_notification(a, POLICY)
        producer.NtfyChannel(base + "/secret-topic", "tok").send(note)
        producer.TelegramChannel("BOT", "42", base).send(note)
        producer.DispatchPublisher("owner/repo", "ghtoken", base).send("small_cap_alert", {"alert": a})
    finally:
        srv.shutdown()
    ntfy, tele, disp = Capture.calls
    assert ntfy[0] == "/secret-topic" and a["id"].encode() in ntfy[2] and ntfy[1]["Click"] == note["link"] and ntfy[1]["Authorization"] == "Bearer tok"
    assert tele[0] == "/botBOT/sendMessage" and json.loads(tele[2])["chat_id"] == "42" and a["id"] in json.loads(tele[2])["text"]
    assert disp[0] == "/repos/owner/repo/dispatches" and disp[1]["Authorization"] == "Bearer ghtoken"
    body = json.loads(disp[2])
    assert body["event_type"] == "small_cap_alert" and body["client_payload"] == {"alert": a}


def test_delivery_http_errors_are_classified(tmp_path):
    class Err(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            self.send_response(500)
            self.send_header("Content-Length", "0")
            self.end_headers()
        def log_message(self, *a):
            pass
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Err)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        with pytest.raises(producer.DeliveryError) as ei:
            producer.NtfyChannel(f"http://127.0.0.1:{srv.server_address[1]}/t", None).send(producer.build_notification(load_fixture(), POLICY))
        assert not ei.value.ambiguous
    finally:
        srv.shutdown()
    with pytest.raises(producer.DeliveryError) as ei:
        producer.NtfyChannel("http://127.0.0.1:9/t", None).send(producer.build_notification(load_fixture(), POLICY))
    assert not ei.value.ambiguous


def test_ledger_persists_to_a_state_branch(tmp_path, remote, monkeypatch):
    monkeypatch.setenv("SMALL_CAP_GIT_NAME", "test")
    monkeypatch.setenv("SMALL_CAP_GIT_EMAIL", "t@example.invalid")
    work = clone(tmp_path, remote, "main-work")
    assert gitsync.bootstrap_branch(work, "origin", "small-cap-state") is True
    assert gitsync.bootstrap_branch(work, "origin", "small-cap-state") is False
    git(work, "fetch", "-q", "origin", "small-cap-state")
    git(work, "worktree", "add", "--detach", str(tmp_path / "state"), "FETCH_HEAD")
    state = tmp_path / "state"
    ledger = producer.Ledger(state / "ledger", producer.git_persist(state, "origin", "small-cap-state"))
    p = producer.Producer(ledger, POLICY, RecordingChannel(), RecordingPublisher(), preview=True, feed_url=None)
    a = load_fixture()
    p.submit(a)
    p.process_all()
    shown = subprocess.run(["git", "--git-dir", str(remote), "show", f"small-cap-state:ledger/{a['id']}.json"], capture_output=True, text=True, check=True).stdout
    entry = json.loads(shown)
    assert entry["delivery"]["status"] == "sent" and entry["publication"]["status"] == "dispatched"
    main_files = subprocess.run(["git", "--git-dir", str(remote), "ls-tree", "-r", "--name-only", "main"], capture_output=True, text=True, check=True).stdout
    assert "ledger" not in main_files


def test_scanner_run_reports_check_only_after_a_real_scan(tmp_path):
    scanner = tmp_path / "scanner.py"
    payload = tmp_path / "payload.json"
    checked = producer.now_iso()
    payload.write_text(json.dumps({"scanner_id": "sift-scanner", "checked_at": checked, "run_id": "r1",
                                   "candidates_reviewed": 9, "candidates": [load_fixture()]}))
    scanner.write_text(f"print(open({str(payload)!r}).read())\n")
    pub = RecordingPublisher()
    p = make_producer(tmp_path, RecordingChannel(), pub)
    scan = producer.run_scanner(f"{sys.executable} {scanner}")
    queued = [p.submit(c) for c in scan["candidates"]]
    producer.report_check(p, scan, len(queued))
    kinds = [e[0] for e in pub.events]
    assert kinds == ["small_cap_check"]
    assert pub.events[0][1]["report"]["checked_at"] == checked
    with pytest.raises(RuntimeError):
        producer.run_scanner(f"{sys.executable} -c 'import sys; sys.exit(3)'")


# ---------------------------------------------------------------- wait_live

def test_wait_live_reports_live_and_missing(tmp_path):
    from small_cap import wait_live
    data = new_store(tmp_path)
    a = load_fixture()
    feed.ingest_alert(data, a, policy=POLICY, preview=True)

    class H(http.server.BaseHTTPRequestHandler):
        live = False
        builds = []
        def do_GET(self):
            if self.path.startswith("/feed.json"):
                ids = [a["id"]] if H.live else []
                body = json.dumps({"alerts": [{"id": i} for i in ids]}).encode()
            else:
                body = json.dumps({"status": "errored", "commit": "abc", "created_at": "t", "error": {"message": "boom"}}).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        def do_POST(self):
            H.builds.append(self.path)
            H.live = True
            self.send_response(201)
            self.send_header("Content-Length", "2")
            self.end_headers()
            self.wfile.write(b"{}")
        def log_message(self, *a):
            pass

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    os.environ["GITHUB_TOKEN"] = "t"
    try:
        code = wait_live.main(["--alert-id", a["id"], "--data-dir", str(data), "--feed-url", base + "/feed.json", "--repo", "o/r",
                               "--api-url", base, "--poll", "0", "--timeout", "10"])
        assert code == 0 and H.builds == ["/repos/o/r/pages/builds"]  # errored build triggered one rebuild, then the alert went live
        assert wait_live.main(["--alert-id", "sca_20261203_NONE_00000000", "--data-dir", str(data), "--feed-url", base + "/feed.json"]) == 6
        H.live = False
        H.builds.clear()
        code = wait_live.main(["--alert-id", a["id"], "--data-dir", str(data), "--feed-url", base + "/nope.json", "--repo", "o/r",
                               "--api-url", base, "--poll", "0", "--timeout", "0", "--max-rebuilds", "0"])
        assert code == 4  # Pages kept failing, reported rather than hidden
    finally:
        srv.shutdown()
        os.environ.pop("GITHUB_TOKEN", None)


# ---------------------------------------------------------------- site structure and workflows

def read(name):
    return (HERE / name).read_text(encoding="utf-8")


def test_homepage_links_to_alert_archive_below_results():
    html = read("index.html")
    assert html.index('id="paper-bots"') < html.index('id="small-cap-alerts"')
    assert 'id="small-cap-alerts" href="small-cap-alerts.html"' in html
    assert 'id="small-cap-mount"' not in html


def test_archive_page_nav_footer_and_share_meta():
    page = read("small-cap-alerts.html")
    for needle in ('id="sc-q"', 'id="sc-sector"', 'id="sc-type"', 'id="sc-list"', 'id="small-cap-status"', "small_cap_alerts.js",
                   'rel="canonical" href="https://butlerwake-alt.github.io/sift/small-cap-alerts.html"', "factsheet.css"):
        assert needle in page, needle
    for name in sorted(p.name for p in HERE.glob("*.html")):
        html = read(name)
        if name == "launch.html":  # share-landing redirect with no page chrome
            assert 'location.replace("./index.html")' in html and "<main" not in html
            continue
        assert html.count(">Small-Cap Alerts</a>") >= 2, name  # shared nav and footer
    chrome = read("site-chrome.js")
    assert chrome.count('small-cap-alerts.html') >= 2


def test_front_end_never_parses_feed_text_as_html():
    js = read("small_cap_alerts.js")
    assert "innerHTML" not in js and "insertAdjacentHTML" not in js and "document.write" not in js
    assert 'u.protocol === "https:"' in js
    assert "Unavailable" in js


def test_workflows_declare_the_contract():
    ingest_wf = read(".github/workflows/small-cap-ingest.yml")
    assert "repository_dispatch" in ingest_wf and "small_cap_alert" in ingest_wf and "small_cap_check" in ingest_wf
    assert "GITHUB_EVENT_PATH" in ingest_wf and "wait_live.py" in ingest_wf
    assert "${{ github.event.client_payload" not in re.sub(r"group: .*", "", ingest_wf)  # event data is never interpolated into scripts
    prod_wf = read(".github/workflows/small-cap-producer.yml")
    for secret in ("SIFT_DISPATCH_TOKEN", "SMALL_CAP_NTFY_URL", "SMALL_CAP_TELEGRAM_BOT_TOKEN"):
        assert f"secrets.{secret}" in prod_wf
    assert "group: small-cap-producer" in prod_wf
    for wf in (ingest_wf, prod_wf):
        assert "contents: write" in wf
