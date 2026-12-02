#!/usr/bin/env python3
"""Crypto Daily Brief: refresh pipeline, validation, failure handling and page wiring.

Run with pytest, or directly: python3 tools/test_crypto_brief.py
No network: providers are replaced by an in-memory fake.
"""
from __future__ import annotations

import copy
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE / "crypto-brief"))

import refresh as R  # noqa: E402

NOW = datetime(2026, 12, 3, 12, 17, tzinfo=timezone.utc)  # 7:17 a.m. ET
CONFIG = R.load_config()
CONFIG["coingecko"]["pauseSeconds"] = 0


# ---------------------------------------------------------------------------
# fakes
# ---------------------------------------------------------------------------

def coin(rank, cid=None, name=None, symbol=None, price=1.0, mcap=None, vol=20e6, ch24=1.0, ch7=2.0):
    cid = cid or f"coin-{rank}"
    return {"id": cid, "symbol": (symbol or f"c{rank}").lower(), "name": name or f"Coin {rank}", "current_price": price,
            "market_cap": mcap if mcap is not None else 1e12 / rank, "market_cap_rank": rank, "total_volume": vol,
            "price_change_percentage_24h_in_currency": ch24, "price_change_percentage_7d_in_currency": ch7,
            "last_updated": "2026-12-03T12:16:00.000Z"}


def make_universe():
    rows = [coin(1, "bitcoin", "Bitcoin", "btc", 60000, vol=27e9), coin(2, "ethereum", "Ethereum", "eth", 1700, vol=9e9),
            coin(3, "tether", "Tether", "usdt", 0.999, vol=41e9, ch24=0, ch7=0.01)]
    rows += [coin(r) for r in range(4, 11)]
    rows += [coin(r, vol=20e6, ch7=1.0) for r in range(11, 251)]
    return rows


def day_key(offset):
    return (NOW - timedelta(days=offset)).astimezone(R.ET_ZONE).date().isoformat()


def make_history(universe, days=7, vol_for=None):
    out = {"days": {}}
    for i in range(1, days + 1):
        out["days"][day_key(i)] = {c["id"]: (vol_for or {}).get(c["id"], c["total_volume"]) for c in universe}
    return out


def rss(items):
    body = "".join(
        "<item><title><![CDATA[%s]]></title><link>%s</link><pubDate>%s</pubDate>%s</item>" % (
            t, link, (NOW - timedelta(hours=h)).strftime("%a, %d %b %Y %H:%M:%S +0000"),
            "".join(f"<category>{c}</category>" for c in cats))
        for t, link, h, cats in items)
    return ('<?xml version="1.0"?><rss version="2.0"><channel><title>x</title>%s</channel></rss>' % body).encode()


class Fake:
    """Routes provider URLs to canned payloads. Anything in `fail` raises SectionError."""

    def __init__(self, universe=None, feeds=None, categories=None, trending=None, fail=()):
        self.universe = universe if universe is not None else make_universe()
        self.feeds = feeds or {}
        self.categories = categories if categories is not None else {
            "stablecoins": ["tether"], "wrapped-tokens": ["wrapped-bitcoin"], "leveraged-token": ["btc-3x"], "bridged-tokens": [], "bridged-stablecoins": []}
        self.trending = trending or []
        self.fail = set(fail)
        self.calls = []

    def __call__(self, url, headers, timeout):
        self.calls.append((url, dict(headers)))
        for token in self.fail:
            if token in url:
                raise R.SectionError(f"simulated outage for {token}")
        if "/search/trending" in url:
            return json.dumps({"coins": [{"item": {"id": i}} for i in self.trending]}).encode()
        if "/coins/markets" in url:
            for cat, ids in self.categories.items():
                if f"category={cat}" in url:
                    return json.dumps([{"id": i} for i in ids]).encode()
            return json.dumps(self.universe).encode()
        if "/coins/" in url and "genesis" not in url:
            cid = url.split("/coins/")[1].split("?")[0]
            return json.dumps({"id": cid, "genesis_date": self.genesis.get(cid)}).encode() if hasattr(self, "genesis") else b"{}"
        for feed in CONFIG["news"]["feeds"]:
            if url == feed["url"]:
                if feed["id"] in self.feeds:
                    return self.feeds[feed["id"]]
                raise R.SectionError(f"no fixture for {feed['id']}")
        raise AssertionError(url)


def refresh(fake, history, previous=None, now=NOW, config=CONFIG, api_key="", plan="demo"):
    return R.run_refresh(config, now, previous, history, get=fake, api_key=api_key, plan=plan)


def story_feeds():
    return {
        "coindesk": rss([
            ("SEC approves spot altcoin ETF applications in landmark ruling", "https://www.coindesk.com/policy/sec-approves-etf", 3, []),
            ("Ethereum developers schedule Fusaka mainnet upgrade for next week", "https://www.coindesk.com/tech/eth-upgrade?utm_source=x", 5, []),
            ("Sponsored: Win big with Acme Casino", "https://www.coindesk.com/sponsored/acme", 2, []),
            ("Bitcoin price prediction: will BTC hit 100K", "https://www.coindesk.com/markets/pp", 2, []),
            ("Old story about a hack from two days ago", "https://www.coindesk.com/tech/old-hack", 40, []),
        ]),
        "cointelegraph": rss([
            ("SEC approves spot altcoin ETF applications in a landmark ruling", "https://cointelegraph.com/news/sec-approves-etf", 2, []),
            ("Hackers drain $90M from Example DeFi protocol in exploit", "https://cointelegraph.com/news/example-hack", 4, []),
            ("Partner post: launch your token today", "https://cointelegraph.com/news/partner", 1, ["Sponsored"]),
            ("Press release: Foo announces thing", "https://cointelegraph.com/press-releases/foo", 1, []),
        ]),
        "theblock": rss([("Example DeFi protocol hit by $90 million exploit, hackers drain funds", "https://www.theblock.co/post/1/hack", 5, [])]),
    }


# ---------------------------------------------------------------------------
# markets
# ---------------------------------------------------------------------------

def test_markets_top10_labels_stablecoin_and_validates():
    universe = make_universe()
    brief, _, ok = refresh(Fake(universe=universe, feeds=story_feeds()), make_history(universe))
    assert ok["markets"]
    data = brief["sections"]["markets"]["data"]
    assert [c["rank"] for c in data["coins"]] == list(range(1, 11))
    usdt = next(c for c in data["coins"] if c["symbol"] == "USDT")
    assert usdt["is_stablecoin"] is True
    assert next(c for c in data["coins"] if c["symbol"] == "BTC")["is_stablecoin"] is False
    assert data["source"]["name"] == "CoinGecko" and data["snapshot_at"] == "2026-12-03T12:17:00Z"
    for key in ("price", "change_24h", "change_7d", "market_cap", "volume_24h"):
        assert key in data["coins"][0]
    R.validate_brief(brief, CONFIG)


def test_markets_failure_keeps_last_valid_snapshot_and_its_age():
    universe = make_universe()
    first, hist, _ = refresh(Fake(universe=universe, feeds=story_feeds()), make_history(universe))
    later = NOW + timedelta(days=1)
    second, hist2, ok = refresh(Fake(universe=universe, feeds=story_feeds(), fail=["/coins/markets"]), hist, first, now=later)
    assert not ok["markets"] and not ok["watchlist"] and ok["news"]
    m = second["sections"]["markets"]
    assert m["last_success"] == first["sections"]["markets"]["last_success"] != second["sections"]["news"]["last_success"]
    assert m["data"] == first["sections"]["markets"]["data"]
    assert m["last_attempt"] == R.iso(later) and m["last_error"]
    assert hist2 == hist  # a failed provider must not write a volume snapshot
    R.validate_brief(second, CONFIG)


def test_missing_price_fails_validation_and_keeps_previous():
    universe = make_universe()
    first, hist, _ = refresh(Fake(universe=universe, feeds=story_feeds()), make_history(universe))
    broken = copy.deepcopy(universe)
    broken[1]["current_price"] = None
    second, _, ok = refresh(Fake(universe=broken, feeds=story_feeds()), hist, first, now=NOW + timedelta(days=1))
    assert not ok["markets"]
    assert second["sections"]["markets"]["data"] == first["sections"]["markets"]["data"]
    assert "ETH" in second["sections"]["markets"]["last_error"]


def test_never_succeeded_gives_empty_sections():
    brief, hist, ok = refresh(Fake(fail=["/coins/markets"], feeds={}), {"days": {}})
    assert not any(ok.values())
    for name in R.SECTIONS:
        s = brief["sections"][name]
        assert s["last_success"] is None and s["data"] is None and s["last_error"]
    assert hist == {"days": {}}
    R.validate_brief(brief, CONFIG)


def test_api_key_never_appears_in_errors_or_output(monkeypatch=None):
    import os
    os.environ["COINGECKO_API_KEY"] = "SECRET-KEY-123"
    try:
        fake = Fake(fail=["/coins/markets"], feeds={})
        brief, _, _ = refresh(fake, {"days": {}}, api_key="SECRET-KEY-123", plan="pro")
        assert "SECRET-KEY-123" not in json.dumps(brief)
        assert fake.calls[0][1].get("x-cg-pro-api-key") == "SECRET-KEY-123"
        assert fake.calls[0][0].startswith("https://pro-api.coingecko.com/")
        assert "SECRET-KEY-123" not in fake.calls[0][0]
        demo = Fake(fail=["/coins/markets"], feeds={})
        refresh(demo, {"days": {}}, api_key="SECRET-KEY-123", plan="demo")
        assert demo.calls[0][1].get("x-cg-demo-api-key") == "SECRET-KEY-123"
        keyless = Fake(fail=["/coins/markets"], feeds={})
        refresh(keyless, {"days": {}})
        assert not any(k.startswith("x-cg") for k in keyless.calls[0][1])
    finally:
        os.environ.pop("COINGECKO_API_KEY", None)


# ---------------------------------------------------------------------------
# news
# ---------------------------------------------------------------------------

def news_items(fake=None, config=CONFIG, now=NOW):
    universe = make_universe()
    brief, _, ok = refresh(fake or Fake(universe=universe, feeds=story_feeds()), make_history(universe), config=config, now=now)
    assert ok["news"], brief["sections"]["news"]["last_error"]
    return brief["sections"]["news"]["data"]


def test_news_dedupes_drops_sponsored_old_and_ranks_material_first():
    data = news_items()
    heads = [i["headline"] for i in data["items"]]
    assert len(heads) == len(set(heads)) == 3, heads  # only three distinct qualifying events
    assert not any("Sponsored" in h or "Partner post" in h or "Press release" in h for h in heads)
    assert not any("price prediction" in h.lower() for h in heads)
    assert not any("Old story" in h for h in heads)
    sec = next(i for i in data["items"] if "SEC" in i["headline"])
    assert sec["also_covered_by"] and sec["topic"] == "regulation"  # duplicate coverage collapsed into one story
    hack = next(i for i in data["items"] if "drain" in i["headline"].lower() or "exploit" in i["headline"].lower())
    assert hack["topic"] == "security" and len(hack["also_covered_by"]) == 1
    assert all(i["url"].startswith("https://") and "utm_" not in i["url"] for i in data["items"])
    assert {"headline", "publisher", "published_at", "url"} <= set(data["items"][0])
    ranks = [i["topic"] for i in data["items"]]
    assert ranks.index("network") > ranks.index("regulation")


def test_news_caps_at_five_and_never_older_than_24h():
    topics = ["Kraken wins appeal over staking settlement", "Japan approves yen stablecoin issuer licence", "Senate committee advances market structure bill",
              "Brazil central bank bans unhosted wallet transfers", "Coinbase sues Treasury over mixer sanctions", "Binance fined by French regulator",
              "Judge dismisses lawsuit against Uniswap founder", "Hong Kong regulator opens stablecoin sandbox"]
    feed = rss([(t, f"https://www.coindesk.com/policy/r{n}", n + 1, []) for n, t in enumerate(topics)]
               + [("SEC sues a firm over a stale ruling", "https://www.coindesk.com/policy/stale", 30, [])])
    data = news_items(Fake(feeds={"coindesk": feed}))
    assert len(data["items"]) == 5
    snap = R.parse_iso(data["snapshot_at"])
    assert all(snap - R.parse_iso(i["published_at"]) <= timedelta(hours=24) for i in data["items"])
    assert not any("stale" in i["headline"] for i in data["items"])


def test_news_one_feed_failing_is_reported_but_section_succeeds():
    data = news_items(Fake(feeds={"coindesk": story_feeds()["coindesk"]}))
    status = {f["id"]: f["ok"] for f in data["feeds"]}
    assert status["coindesk"] is True and status["cointelegraph"] is False
    assert data["items"]


def test_news_all_feeds_failing_keeps_previous_digest():
    universe = make_universe()
    first, hist, _ = refresh(Fake(universe=universe, feeds=story_feeds()), make_history(universe))
    second, _, ok = refresh(Fake(universe=universe, feeds={}), hist, first, now=NOW + timedelta(hours=26))
    assert not ok["news"] and ok["markets"]
    assert second["sections"]["news"]["data"] == first["sections"]["news"]["data"]
    assert second["sections"]["news"]["last_success"] == first["sections"]["news"]["last_success"]


def test_news_rejects_links_off_the_publisher_domain_and_bad_xml():
    feed = rss([("SEC approves something huge today", "https://evil.example.com/sec", 1, [])])
    data = news_items(Fake(feeds={"coindesk": feed, "cointelegraph": b"<rss><channel><item>"}))
    assert data["items"] == []
    assert next(f for f in data["feeds"] if f["id"] == "cointelegraph")["ok"] is False
    with_entity = b'<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "aaaa">]><rss><channel></channel></rss>'
    try:
        R.parse_feed(with_entity)
        raise AssertionError("entity declarations must be rejected")
    except R.SectionError:
        pass


def test_news_zero_stories_is_a_valid_empty_digest():
    data = news_items(Fake(feeds={"coindesk": rss([])}))
    assert data["items"] == []


# ---------------------------------------------------------------------------
# watchlist
# ---------------------------------------------------------------------------

def watchlist_universe():
    rows = make_universe()
    by_id = {c["id"]: c for c in rows}
    by_id["coin-20"].update(total_volume=50e6, price_change_percentage_7d_in_currency=35.0, name="Rocket Token", symbol="rkt")  # momentum + volume
    by_id["coin-30"].update(total_volume=60e6, price_change_percentage_7d_in_currency=1.0, name="Exampleswap Protocol", symbol="exs")  # volume + news only
    by_id["coin-40"].update(total_volume=3e6, price_change_percentage_7d_in_currency=80.0)  # below the $5M floor
    by_id["coin-50"].update(total_volume=90e6, price_change_percentage_7d_in_currency=60.0, name="Stable Thing", symbol="stb")  # stablecoin
    by_id["coin-60"].update(total_volume=90e6, price_change_percentage_7d_in_currency=60.0, name="Wrapped Foo", symbol="wfoo")  # wrapped by name
    by_id["coin-70"].update(total_volume=90e6, price_change_percentage_7d_in_currency=60.0, name="Leveraged Bar", symbol="bar3l")
    by_id["coin-80"].update(total_volume=80e6, price_change_percentage_7d_in_currency=70.0, id="wrapped-bitcoin")  # wrapped by category
    by_id["coin-90"].update(total_volume=21e6, price_change_percentage_7d_in_currency=50.0)  # gain but volume only 1.05x
    by_id["coin-100"].update(total_volume=70e6, price_change_percentage_7d_in_currency=2.0, name="Trendy Coin", symbol="trd")  # search interest only
    by_id["coin-249"].update(total_volume=70e6, price_change_percentage_7d_in_currency=40.0)  # inside range edge
    return rows


def watch(fake_kwargs=None, history_days=7, now=NOW, previous=None, universe=None):
    universe = universe or watchlist_universe()
    base = make_universe()
    history = make_history(base, days=history_days)
    cats = {"stablecoins": ["tether", "coin-50"], "wrapped-tokens": ["wrapped-bitcoin"], "leveraged-token": [], "bridged-tokens": [], "bridged-stablecoins": []}
    feeds = story_feeds()
    feeds["decrypt"] = rss([("Exampleswap Protocol unveils fee switch after governance vote", "https://decrypt.co/1/exampleswap", 6, []),
                            ("Trendy Coin trending on social media again", "https://decrypt.co/2/trendy", 2, [])])
    feeds["bitcoinmagazine"] = rss([("Exampleswap Protocol fee switch unveiled after governance vote passes", "https://bitcoinmagazine.com/markets/exampleswap-fee-switch", 5, [])])
    fake = Fake(universe=universe, feeds=feeds, categories=cats, trending=["coin-100", "coin-20"], **(fake_kwargs or {}))
    fake.genesis = {"coin-20": (NOW - timedelta(days=30)).date().isoformat(), "coin-30": "2019-05-01"}
    brief, hist, ok = refresh(fake, history, previous, now=now)
    return brief, hist, ok, fake


def test_watchlist_requires_measurable_reason_and_applies_every_cutoff():
    brief, _, ok, _ = watch()
    assert ok["watchlist"], brief["sections"]["watchlist"]["last_error"]
    data = brief["sections"]["watchlist"]["data"]
    assert data["status"] == "ok"
    ids = {i["id"]: i for i in data["items"]}
    assert set(ids) == {"coin-20", "coin-30", "coin-249"}, set(ids)
    for banned in ("coin-40", "coin-50", "coin-60", "coin-70", "wrapped-bitcoin", "coin-90", "coin-100"):
        assert banned not in ids
    assert all(11 <= i["rank"] <= 250 for i in data["items"])
    assert all(i["rank"] > 10 and i["volume_24h"] >= 5e6 for i in data["items"])
    rocket = ids["coin-20"]
    assert [r["type"] for r in rocket["reasons"]] == ["momentum_volume"]
    assert rocket["volume_median"] == 20e6 and rocket["volume_multiple"] == 2.5
    assert "35.0%" in rocket["reasons"][0]["text"] and "2.5" in rocket["reasons"][0]["text"]
    swap = ids["coin-30"]
    cat = next(r for r in swap["reasons"] if r["type"] == "catalyst_volume")
    assert cat["source"]["url"].startswith("https://") and cat["source"]["publisher"] in ("Decrypt", "Bitcoin Magazine")
    assert rocket["trending_search"] is True and ids["coin-249"]["trending_search"] is False
    R.validate_brief(brief, CONFIG)


def test_trending_alone_never_qualifies():
    brief, _, _, _ = watch()
    ids = {i["id"] for i in brief["sections"]["watchlist"]["data"]["items"]}
    assert "coin-100" not in ids


def test_new_to_watchlist_and_recently_launched_are_separate_labels():
    brief, _, _, _ = watch()
    items = {i["id"]: i for i in brief["sections"]["watchlist"]["data"]["items"]}
    assert items["coin-20"]["new_to_watchlist"] is True and items["coin-20"]["recently_launched"] is True
    assert items["coin-30"]["new_to_watchlist"] is True and items["coin-30"]["recently_launched"] is False
    assert items["coin-249"]["recently_launched"] is False and items["coin-249"]["launched_on"] is None
    nxt, _, _, _ = watch(previous=brief, now=NOW + timedelta(days=1))
    again = {i["id"]: i for i in nxt["sections"]["watchlist"]["data"]["items"]}
    assert again["coin-20"]["new_to_watchlist"] is False and again["coin-20"]["first_added"] == items["coin-20"]["first_added"]
    assert again["coin-20"]["recently_launched"] is True


def test_watchlist_shows_building_history_until_seven_snapshots_exist():
    for days in (0, 3, 6):
        brief, _, ok, _ = watch(history_days=days)
        data = brief["sections"]["watchlist"]["data"]
        assert ok["watchlist"] and data["status"] == "building_history" and data["items"] == []
        assert data["history_days"] == days and data["required_days"] == 7
    brief, _, _, _ = watch(history_days=7)
    assert brief["sections"]["watchlist"]["data"]["status"] == "ok"


def test_todays_own_snapshot_is_not_part_of_its_baseline_and_history_is_stored():
    base = make_universe()
    history = make_history(base, days=6)
    history["days"][day_key(0)] = {c["id"]: c["total_volume"] for c in base}
    fake = Fake(universe=base, feeds=story_feeds())
    brief, new_hist, _ = refresh(fake, history)
    assert brief["sections"]["watchlist"]["data"]["status"] == "building_history"
    assert brief["sections"]["watchlist"]["data"]["history_days"] == 6
    assert day_key(0) in new_hist["days"] and len(new_hist["days"][day_key(0)]) == 250


def test_history_is_pruned_to_retention_window():
    base = make_universe()
    history = make_history(base, days=40)
    _, new_hist, _ = refresh(Fake(universe=base, feeds=story_feeds()), history)
    assert len(new_hist["days"]) <= CONFIG["watchlist"]["historyRetentionDays"] + 1


def test_no_candidates_qualify_is_explicit_not_padded():
    brief, _, ok = refresh(Fake(universe=make_universe(), feeds=story_feeds()), make_history(make_universe()))
    data = brief["sections"]["watchlist"]["data"]
    assert ok["watchlist"] and data["status"] == "none_qualified" and data["items"] == []
    assert data["screened_count"] > 0 and data["qualified_count"] == 0


def test_catalyst_needs_corroboration_and_news_outage_skips_only_that_rule():
    uni = watchlist_universe()
    feeds = {"decrypt": rss([("Exampleswap Protocol unveils fee switch after governance vote", "https://decrypt.co/1/exampleswap", 6, [])])}
    base = make_universe()
    fake = Fake(universe=uni, feeds=feeds, categories={"stablecoins": [], "wrapped-tokens": [], "leveraged-token": [], "bridged-tokens": [], "bridged-stablecoins": []})
    brief, _, _ = refresh(fake, make_history(base))
    ids = {i["id"] for i in brief["sections"]["watchlist"]["data"]["items"]}
    assert "coin-30" not in ids  # one outlet is not enough
    down = Fake(universe=uni, feeds={}, categories=fake.categories)
    brief2, _, ok = refresh(down, make_history(base))
    assert ok["watchlist"] and not ok["news"]
    assert brief2["sections"]["watchlist"]["data"]["catalyst_rule_active"] is False
    assert "coin-20" in {i["id"] for i in brief2["sections"]["watchlist"]["data"]["items"]}


def test_exclusion_lists_unavailable_blocks_watchlist_but_not_markets():
    universe = make_universe()
    brief, _, ok = refresh(Fake(universe=universe, feeds=story_feeds(), fail=["category=wrapped-tokens"]), make_history(universe))
    assert ok["markets"] and not ok["watchlist"]
    assert "exclusion" in brief["sections"]["watchlist"]["last_error"]


def test_watchlist_max_items_follow_config():
    config = copy.deepcopy(CONFIG)
    config["display"]["watchlistCount"] = 1
    uni = watchlist_universe()
    fake = Fake(universe=uni, feeds=story_feeds(), categories={"stablecoins": [], "wrapped-tokens": [], "leveraged-token": [], "bridged-tokens": [], "bridged-stablecoins": []})
    brief, _, _ = refresh(fake, make_history(make_universe()), config=config)
    assert len(brief["sections"]["watchlist"]["data"]["items"]) == 1


# ---------------------------------------------------------------------------
# validation, config, wiring
# ---------------------------------------------------------------------------

def test_validate_brief_rejects_corrupt_files():
    universe = make_universe()
    good, _, _ = refresh(Fake(universe=universe, feeds=story_feeds()), make_history(universe))
    for mutate in (
        lambda b: b["sections"]["markets"]["data"]["coins"].pop(),
        lambda b: b["sections"]["markets"]["data"]["coins"][0].update(price=float("nan")) or b["sections"]["markets"]["data"]["coins"][0].update(price=None),
        lambda b: b["sections"].pop("news"),
        lambda b: b.update(schema_version=99),
        lambda b: b["sections"]["news"]["data"]["items"].append(b["sections"]["news"]["data"]["items"][0]),
    ):
        bad = copy.deepcopy(good)
        mutate(bad)
        try:
            R.validate_brief(bad, CONFIG)
        except R.SectionError:
            continue
        raise AssertionError("corrupt brief was accepted")


def test_tightening_config_later_does_not_block_retained_snapshots():
    universe = make_universe()
    first, hist, _ = refresh(Fake(universe=universe, feeds=story_feeds()), make_history(universe))
    tighter = copy.deepcopy(CONFIG)
    tighter["display"]["newsCount"] = 1
    second, _, ok = refresh(Fake(universe=universe, feeds=story_feeds(), fail=["/coins/markets"]), hist, first, now=NOW + timedelta(days=1), config=tighter)
    R.validate_brief(second, tighter)


def test_config_is_single_source_for_feeds_thresholds_and_limits():
    cfg = json.loads((HERE / "crypto-brief" / "config.json").read_text())
    assert cfg["watchlist"]["minVolume24hUsd"] == 5_000_000 and cfg["watchlist"]["rankMin"] == 11 and cfg["watchlist"]["rankMax"] == 250
    assert cfg["watchlist"]["volumeMultiple"] == 1.5 and cfg["watchlist"]["baselineDays"] == 7
    assert cfg["display"] == {"topCount": 10, "newsCount": 5, "watchlistCount": 5, "staleAfterHours": 30}
    assert len([f for f in cfg["news"]["feeds"] if f["enabled"]]) >= 3 and cfg["news"]["lookbackHours"] == 24
    bad = copy.deepcopy(cfg)
    bad["watchlist"]["rankMin"] = 5
    try:
        R.validate_config(bad)
        raise AssertionError("watchlist overlapping the Top 10 must be rejected")
    except ValueError:
        pass


def test_workflow_schedule_secrets_and_pages_deploy():
    wf = (HERE / ".github" / "workflows" / "crypto-brief.yml").read_text()
    assert "cron: '17 7 * * *'" in wf and 'timezone: "America/New_York"' in wf
    assert "workflow_dispatch" in wf
    assert "secrets.COINGECKO_API_KEY" in wf
    assert "pages: write" in wf and "pages/builds" in wf  # GITHUB_TOKEN pushes do not trigger Pages
    assert "contents: write" in wf and "concurrency" in wf
    assert "git add data/crypto-brief" in wf


def test_homepage_section_keeps_follow_the_money_and_existing_sections():
    html = (HERE / "index.html").read_text()
    assert 'id="crypto-brief"' in html and "data-crypto-brief" in html and "Crypto Daily Brief" in html
    assert "crypto-brief/crypto-brief.css" in html and "crypto-brief/crypto-brief.js" in html
    assert 'data-src="data/crypto-brief/brief.json"' in html  # relative: works under /sift/
    for needle in ('id="copy-bots"', 'href="follow_money.html"', 'id="winners"', 'id="paper-bots"', 'id="markets"', 'id="streams"'):
        assert needle in html, needle
    assert html.index('id="streams"') < html.index('id="crypto-brief"') < html.index('id="markets"')
    chrome = (HERE / "site-chrome.js").read_text()
    assert "index.html#crypto-brief" in chrome and "follow_money.html" in chrome


def test_published_brief_validates_when_present():
    path = HERE / "data" / "crypto-brief" / "brief.json"
    if path.exists():
        R.validate_brief(json.loads(path.read_text()), CONFIG)


if __name__ == "__main__":
    failures = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print("PASS", name)
            except Exception as err:  # noqa: BLE001
                failures += 1
                print("FAIL", name, "-", type(err).__name__, err)
    sys.exit(1 if failures else 0)
