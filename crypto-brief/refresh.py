#!/usr/bin/env python3
"""Refresh the Crypto Daily Brief (markets, news, emerging watchlist).

Run from anywhere:

    python3 crypto-brief/refresh.py            # fetch, validate, write data/crypto-brief/*.json
    python3 crypto-brief/refresh.py --check    # validate the published files only (no network)

Standard library only. Settings and copy live in crypto-brief/config.json.
Environment: COINGECKO_API_KEY (secret, optional) and COINGECKO_API_PLAN ("demo" or "pro").

Each section (markets, news, watchlist) keeps its own last_success time. When a provider
fails, that section keeps its last valid data and only last_attempt / last_error change.

Exit codes: 0 every section refreshed, 2 at least one section kept old data (files still
written), 1 nothing usable could be written or validation failed.
"""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import math
import os
import re
import statistics
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Any, Callable
from xml.etree import ElementTree as ET
from zoneinfo import ZoneInfo

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
CONFIG_PATH = HERE / "config.json"
OUT_DIR = ROOT / "data" / "crypto-brief"
BRIEF_PATH = OUT_DIR / "brief.json"
HISTORY_PATH = OUT_DIR / "volume_history.json"
SCHEMA_VERSION = 1
SECTIONS = ("markets", "news", "watchlist")
ET_ZONE = ZoneInfo("America/New_York")
USER_AGENT = "SIFTResearchBot/1.0 (educational research; +https://butlerwake-alt.github.io/sift/)"
MAX_BODY_BYTES = 3_000_000

HttpGet = Callable[[str, dict, float], bytes]


class SectionError(Exception):
    """A section could not be refreshed; its previous data is kept."""


# ---------------------------------------------------------------------------
# small helpers
# ---------------------------------------------------------------------------

def iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_iso(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def et_day(dt: datetime) -> str:
    return dt.astimezone(ET_ZONE).date().isoformat()


def finite(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def num(value: Any) -> float | None:
    return float(value) if finite(value) else None


def pos(value: Any) -> bool:
    return finite(value) and value > 0


def money_short(value: float) -> str:
    for limit, suffix in ((1e12, "T"), (1e9, "B"), (1e6, "M"), (1e3, "K")):
        if value >= limit:
            text = f"{value / limit:.2f}".rstrip("0").rstrip(".")
            return f"${text}{suffix}"
    return f"${value:,.0f}"


def secret_scrub(text: str) -> str:
    key = os.environ.get("COINGECKO_API_KEY", "")
    if key:
        text = text.replace(key, "***")
    return re.sub(r"(x-cg-[a-z]+-api-key[=:]\s*)\S+", r"\1***", text)[:300]


def write_json_atomic(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(payload, indent=2, ensure_ascii=False, allow_nan=False) + "\n"
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)


def read_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


# ---------------------------------------------------------------------------
# configuration
# ---------------------------------------------------------------------------

def load_config(path: Path = CONFIG_PATH) -> dict:
    config = json.loads(path.read_text(encoding="utf-8"))
    validate_config(config)
    return config


def validate_config(config: dict) -> None:
    def need(cond: bool, message: str) -> None:
        if not cond:
            raise ValueError(f"config.json: {message}")

    display = config.get("display", {})
    for key in ("topCount", "newsCount", "watchlistCount", "staleAfterHours"):
        need(isinstance(display.get(key), int) and display[key] > 0, f"display.{key} must be a positive integer")
    wl = config.get("watchlist", {})
    need(isinstance(wl.get("rankMin"), int) and isinstance(wl.get("rankMax"), int), "watchlist ranks must be integers")
    need(1 <= wl["rankMin"] <= wl["rankMax"] <= 250, "watchlist rankMin..rankMax must lie within 1..250 (one CoinGecko page)")
    need(wl["rankMin"] > display["topCount"], "watchlist.rankMin must be below the Top N so the watchlist stays outside the Top 10")
    need(pos(wl.get("minVolume24hUsd")), "watchlist.minVolume24hUsd must be positive")
    need(isinstance(wl.get("baselineDays"), int) and wl["baselineDays"] >= 1, "watchlist.baselineDays must be >= 1")
    need(wl.get("maxBaselineAgeDays", 0) >= wl["baselineDays"], "watchlist.maxBaselineAgeDays must be >= baselineDays")
    need(wl.get("historyRetentionDays", 0) >= wl["maxBaselineAgeDays"], "watchlist.historyRetentionDays must be >= maxBaselineAgeDays")
    need(pos(wl.get("volumeMultiple")), "watchlist.volumeMultiple must be positive")
    need(finite(wl.get("minGain7dPct")), "watchlist.minGain7dPct must be a number")
    feeds = config.get("news", {}).get("feeds", [])
    need(isinstance(feeds, list), "news.feeds must be a list")
    seen = set()
    for feed in feeds:
        for key in ("id", "name", "url", "domains"):
            need(feed.get(key), f"every feed needs {key}")
        need(feed["url"].startswith("https://"), f"feed {feed['id']} must use https")
        need(feed["id"] not in seen, f"duplicate feed id {feed['id']}")
        seen.add(feed["id"])
    for pattern in _all_patterns(config):
        try:
            re.compile(pattern)
        except re.error as err:
            raise ValueError(f"config.json: bad regular expression {pattern!r}: {err}") from err


def _all_patterns(config: dict) -> list[str]:
    news = config.get("news", {})
    out = list(news.get("excludeTitlePatterns", [])) + list(news.get("sponsored", {}).get("titlePatterns", []))
    for topic in news.get("topics", []):
        out.extend(topic.get("keywords", []))
    out.extend(p["pattern"] for p in config.get("watchlist", {}).get("excludeNamePatterns", []))
    return out


# ---------------------------------------------------------------------------
# HTTP
# ---------------------------------------------------------------------------

def http_get(url: str, headers: dict, timeout: float) -> bytes:
    """GET with a size cap, a few retries on 429/5xx/network errors, and Retry-After support."""
    last: Exception | None = None
    for attempt in range(4):
        request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, **headers})
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                body = response.read(MAX_BODY_BYTES + 1)
            if len(body) > MAX_BODY_BYTES:
                raise SectionError(f"response from {urllib.parse.urlsplit(url).netloc} is too large")
            return body
        except urllib.error.HTTPError as err:
            last = err
            if err.code not in (429, 500, 502, 503, 504):
                break
            wait = err.headers.get("Retry-After") if err.headers else None
            time.sleep(min(float(wait), 60) if wait and wait.isdigit() else 5 * (attempt + 1))
        except (urllib.error.URLError, TimeoutError, ConnectionError) as err:
            last = err
            time.sleep(3 * (attempt + 1))
    raise SectionError(secret_scrub(f"request to {urllib.parse.urlsplit(url).netloc} failed: {last}"))


class CoinGecko:
    def __init__(self, config: dict, get: HttpGet, api_key: str, plan: str):
        cg = config["coingecko"]
        self.get = get
        self.pause = float(cg.get("pauseSeconds", 0))
        self.vs = cg.get("vsCurrency", "usd")
        self.page_size = int(cg.get("pageSize", 250))
        pro = plan == "pro" and bool(api_key)
        self.base = cg["proBaseUrl"] if pro else cg["demoBaseUrl"]
        self.headers: dict = {"Accept": "application/json"}
        if api_key:
            self.headers["x-cg-pro-api-key" if pro else "x-cg-demo-api-key"] = api_key
        self._calls = 0

    def json(self, path: str, params: dict) -> Any:
        if self._calls and self.pause:
            time.sleep(self.pause)
        self._calls += 1
        url = f"{self.base}{path}?{urllib.parse.urlencode(params)}"
        body = self.get(url, self.headers, 30)
        try:
            return json.loads(body)
        except ValueError as err:
            raise SectionError("CoinGecko returned something that is not JSON") from err

    def markets(self, category: str | None = None) -> list[dict]:
        params = {"vs_currency": self.vs, "order": "market_cap_desc", "per_page": self.page_size, "page": 1,
                  "sparkline": "false", "price_change_percentage": "24h,7d"}
        if category:
            params["category"] = category
        data = self.json("/coins/markets", params)
        if not isinstance(data, list):
            raise SectionError("CoinGecko markets response was not a list")
        return data

    def trending(self) -> list[str]:
        data = self.json("/search/trending", {})
        return [c["item"]["id"] for c in data.get("coins", []) if isinstance(c.get("item"), dict) and c["item"].get("id")]

    def coin_profile(self, coin_id: str) -> dict:
        return self.json(f"/coins/{urllib.parse.quote(coin_id)}", {
            "localization": "false", "tickers": "false", "market_data": "false",
            "community_data": "false", "developer_data": "false", "sparkline": "false"})


# ---------------------------------------------------------------------------
# markets
# ---------------------------------------------------------------------------

def normalize_coin(raw: dict) -> dict | None:
    """One CoinGecko /coins/markets row reduced to the fields SIFT uses, or None if unusable."""
    rank = raw.get("market_cap_rank")
    if not isinstance(rank, int) or isinstance(rank, bool) or rank < 1 or not raw.get("id"):
        return None
    return {
        "id": str(raw["id"]),
        "rank": rank,
        "name": str(raw.get("name") or raw["id"]),
        "symbol": str(raw.get("symbol") or "").upper(),
        "price": num(raw.get("current_price")),
        "change_24h": num(raw.get("price_change_percentage_24h_in_currency", raw.get("price_change_percentage_24h"))),
        "change_7d": num(raw.get("price_change_percentage_7d_in_currency")),
        "market_cap": num(raw.get("market_cap")),
        "volume_24h": num(raw.get("total_volume")),
        "provider_updated_at": raw.get("last_updated") if isinstance(raw.get("last_updated"), str) else None,
    }


def fetch_universe(cg: CoinGecko, config: dict) -> list[dict]:
    rows = [c for c in (normalize_coin(r) for r in cg.markets()) if c]
    rows.sort(key=lambda c: c["rank"])
    if len(rows) < config["display"]["topCount"]:
        raise SectionError("CoinGecko returned too few ranked coins")
    return rows


def fetch_exclusions(cg: CoinGecko, config: dict) -> tuple[dict[str, str], list[str]]:
    """Category membership for stablecoin / wrapped / leveraged / bridged tokens: {coin_id: label}."""
    excluded: dict[str, str] = {}
    failed: list[str] = []
    for cat in config["watchlist"]["excludeCategories"]:
        try:
            for row in cg.markets(cat["id"]):
                if row.get("id"):
                    excluded.setdefault(str(row["id"]), cat["label"])
        except SectionError as err:
            if cat.get("required"):
                failed.append(f"{cat['id']}: {err}")
    return excluded, failed


def is_stablecoin(coin: dict, excluded: dict[str, str], config: dict) -> bool:
    if excluded.get(coin["id"]) == "stablecoin":
        return True
    return coin["symbol"].lower() in set(config["coingecko"]["stablecoinFallbackSymbols"])


def build_markets(universe: list[dict], excluded: dict[str, str], config: dict, now: datetime) -> dict:
    top = universe[: config["display"]["topCount"]]
    rows = []
    for coin in top:
        rows.append({
            "rank": coin["rank"], "id": coin["id"], "name": coin["name"], "symbol": coin["symbol"],
            "price": coin["price"], "change_24h": coin["change_24h"], "change_7d": coin["change_7d"],
            "market_cap": coin["market_cap"], "volume_24h": coin["volume_24h"],
            "is_stablecoin": is_stablecoin(coin, excluded, config),
            "url": f"https://www.coingecko.com/en/coins/{urllib.parse.quote(coin['id'])}",
        })
    updated = [parse_iso(c["provider_updated_at"]) for c in top]
    updated = [u for u in updated if u]
    return {
        "snapshot_at": iso(now),
        "provider_updated_at": iso(min(updated)) if updated else None,
        "source": {"name": "CoinGecko", "url": config["coingecko"]["attributionUrl"]},
        "currency": config["coingecko"].get("vsCurrency", "usd").upper(),
        "coins": rows,
    }


def validate_markets(data: Any, config: dict) -> None:
    if not isinstance(data, dict) or not parse_iso(data.get("snapshot_at")):
        raise SectionError("markets: missing snapshot time")
    coins = data.get("coins")
    want = config["display"]["topCount"]
    if not isinstance(coins, list) or len(coins) != want:
        raise SectionError(f"markets: expected {want} coins")
    last_rank = 0
    for coin in coins:
        if not (isinstance(coin.get("rank"), int) and coin["rank"] > last_rank):
            raise SectionError("markets: ranks must be increasing")
        last_rank = coin["rank"]
        if not (coin.get("id") and coin.get("name") and coin.get("symbol")):
            raise SectionError("markets: coin missing name or symbol")
        if not (pos(coin.get("price")) and pos(coin.get("market_cap")) and finite(coin.get("volume_24h")) and coin["volume_24h"] >= 0):
            raise SectionError(f"markets: {coin.get('symbol')} missing price, market cap or volume")
        for key in ("change_24h", "change_7d"):
            if coin.get(key) is not None and not finite(coin[key]):
                raise SectionError(f"markets: {coin['symbol']} {key} is not a number")
        if not isinstance(coin.get("is_stablecoin"), bool):
            raise SectionError("markets: stablecoin flag missing")
    if not (isinstance(data.get("source"), dict) and str(data["source"].get("url", "")).startswith("https://")):
        raise SectionError("markets: source attribution missing")


# ---------------------------------------------------------------------------
# news
# ---------------------------------------------------------------------------

TAG_RE = re.compile(r"<[^>]+>")
WORD_RE = re.compile(r"[a-z0-9$%.]+")
STOPWORDS = frozenset("""a an and are as at be but by for from has have he her his in is it its of on or says say said
that the their this to was were will with after amid over into new report reports reported reportedly could would
about than more most up down out how what why who when which still now just also may can us""".split())


def clean_text(value: str | None, limit: int | None = None) -> str:
    text = html.unescape(TAG_RE.sub(" ", value or ""))
    text = re.sub(r"\s+", " ", text).strip()
    if limit and len(text) > limit:
        text = text[:limit].rsplit(" ", 1)[0].rstrip(",;:- ") + "\u2026"
    return text


def parse_pub_date(text: str | None) -> datetime | None:
    if not text:
        return None
    text = text.strip()
    try:
        parsed = parsedate_to_datetime(text)
    except (TypeError, ValueError):
        parsed = parse_iso(text)
    if parsed is None:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def parse_feed(body: bytes) -> list[dict]:
    """RSS 2.0 or Atom to [{title, link, published, categories, creator, description}]."""
    if b"<!entity" in body[:20000].lower():
        raise SectionError("feed uses XML entities and was rejected")
    try:
        root = ET.fromstring(body)
    except ET.ParseError as err:
        raise SectionError(f"feed is not valid XML: {err}") from err
    items = []
    for node in root.iter():
        name = _local(node.tag)
        if name not in ("item", "entry"):
            continue
        fields: dict[str, Any] = {"categories": []}
        for child in node:
            tag = _local(child.tag)
            text = (child.text or "").strip()
            if tag == "title":
                fields["title"] = text
            elif tag == "link":
                href = child.get("href")
                if href and (child.get("rel") in (None, "alternate")):
                    fields.setdefault("link", href.strip())
                elif text:
                    fields.setdefault("link", text)
            elif tag in ("pubDate", "published", "date"):
                fields.setdefault("published", text)
            elif tag == "updated":
                fields.setdefault("updated", text)
            elif tag == "category":
                value = child.get("term") or text
                if value:
                    fields["categories"].append(value)
            elif tag in ("creator", "author"):
                fields["creator"] = text or "".join(child.itertext()).strip()
            elif tag in ("description", "summary"):
                fields.setdefault("description", text)
        fields["published"] = fields.get("published") or fields.get("updated")
        items.append(fields)
    return items


TRACKING_PREFIXES = ("utm_", "fbclid", "gclid", "ref", "cmpid")


def canonical_url(url: str) -> str:
    parts = urllib.parse.urlsplit(url.strip())
    keep = [(k, v) for k, v in urllib.parse.parse_qsl(parts.query) if not k.lower().startswith(TRACKING_PREFIXES)]
    path = parts.path.rstrip("/") or "/"
    return urllib.parse.urlunsplit((parts.scheme, parts.netloc.lower(), path, urllib.parse.urlencode(keep), ""))


def clean_link(url: str) -> str:
    """The publisher's own link with tracking parameters removed (path and case kept as published)."""
    parts = urllib.parse.urlsplit(url.strip())
    keep = [(k, v) for k, v in urllib.parse.parse_qsl(parts.query, keep_blank_values=True) if not k.lower().startswith(TRACKING_PREFIXES)]
    return urllib.parse.urlunsplit((parts.scheme, parts.netloc, parts.path, urllib.parse.urlencode(keep), ""))


def host_allowed(url: str, domains: list[str]) -> bool:
    parts = urllib.parse.urlsplit(url)
    if parts.scheme not in ("https", "http") or not parts.hostname:
        return False
    host = parts.hostname.lower()
    return any(host == d or host.endswith("." + d) for d in domains)


def is_sponsored(item: dict, config: dict) -> bool:
    rules = config["news"]["sponsored"]
    cats = " | ".join(item.get("categories", [])).lower()
    if any(m in cats for m in rules["categoryMarkers"]):
        return True
    path = urllib.parse.urlsplit(item["link"]).path.lower()
    if any(m in path for m in rules["urlMarkers"]):
        return True
    if any(re.search(p, item["title"]) for p in rules["titlePatterns"]):
        return True
    creator = (item.get("creator") or "").lower()
    return any(m in creator for m in ("sponsored", "press release", "partner content"))


def story_tokens(title: str) -> frozenset[str]:
    tokens = set()
    for word in WORD_RE.findall(re.sub(r"[\u2019']s\b", "", title.lower()).replace("\u2019", "").replace("'", "")):
        word = word.strip(".")
        if len(word) > 3 and word.endswith("s") and not word.endswith("ss"):
            word = word[:-1]
        if word and word not in STOPWORDS:
            tokens.add(word)
    return frozenset(tokens)


def same_event(a: dict, b: dict, cfg: dict) -> bool:
    if a["canonical_url"] == b["canonical_url"]:
        return True
    ta, tb = a["tokens"], b["tokens"]
    if not ta or not tb:
        return False
    shared = len(ta & tb)
    jaccard = shared / len(ta | tb)
    overlap = shared / min(len(ta), len(tb))
    return jaccard >= cfg["minJaccard"] or (shared >= cfg["minSharedTokens"] and overlap >= cfg["minOverlap"])


def cluster_stories(stories: list[dict], cfg: dict) -> list[list[dict]]:
    parent = list(range(len(stories)))

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i in range(len(stories)):
        for j in range(i + 1, len(stories)):
            if same_event(stories[i], stories[j], cfg):
                parent[find(j)] = find(i)
    groups: dict[int, list[dict]] = {}
    for i, story in enumerate(stories):
        groups.setdefault(find(i), []).append(story)
    return list(groups.values())


def match_topic(title: str, categories: list[str], topics: list[dict]) -> dict | None:
    haystack = title + " " + " ".join(categories)
    best = None
    for topic in topics:
        if any(re.search(k, haystack, re.I) for k in topic["keywords"]):
            if best is None or topic["weight"] > best["weight"]:
                best = topic
    return best


def fetch_news_pool(config: dict, now: datetime, get: HttpGet) -> tuple[list[dict], list[dict]]:
    """Fetch every enabled feed. Returns (stories, per-feed status). Fails only when no feed answered."""
    news = config["news"]
    lookback = max(news["lookbackHours"], config["watchlist"]["catalyst"]["lookbackHours"])
    cutoff = now - timedelta(hours=lookback)
    future = now + timedelta(minutes=news.get("maxItemAgeFutureMinutes", 10))
    statuses, stories = [], []
    feeds = [f for f in news["feeds"] if f.get("enabled", True)]
    if not feeds:
        raise SectionError("no news feeds are enabled")
    for feed in feeds:
        status = {"id": feed["id"], "name": feed["name"], "ok": False, "items": 0, "error": None}
        try:
            raw = parse_feed(get(feed["url"], {"Accept": "application/rss+xml, application/atom+xml, application/xml;q=0.9, */*;q=0.5"},
                                 news.get("requestTimeoutSeconds", 20)))
            for entry in raw[: news.get("perFeedItemLimit", 60)]:
                title = clean_text(entry.get("title"), 220)
                link = (entry.get("link") or "").strip()
                published = parse_pub_date(entry.get("published"))
                if not title or not link or not published:
                    continue
                if published < cutoff or published > future:
                    continue
                if not host_allowed(link, feed["domains"]):
                    continue
                if any(re.search(p, title) for p in news["excludeTitlePatterns"]):
                    continue
                item = {"title": title, "link": link, "categories": entry.get("categories", []), "creator": entry.get("creator", "")}
                if is_sponsored(item, config):
                    continue
                topic = match_topic(title, item["categories"], news["topics"])
                story = {
                    "title": title, "url": clean_link(link), "canonical_url": canonical_url(link),
                    "published_at": iso(published), "published": published,
                    "publisher": feed["name"], "feed_id": feed["id"], "official": bool(feed.get("official")),
                    "topic": topic, "tokens": story_tokens(title),
                }
                if feed.get("showDescription") and entry.get("description"):
                    story["description"] = clean_text(entry["description"], 240)
                stories.append(story)
            status.update(ok=True, items=len([s for s in stories if s["feed_id"] == feed["id"]]))
        except SectionError as err:
            status["error"] = secret_scrub(str(err))
        statuses.append(status)
    if not any(s["ok"] for s in statuses):
        raise SectionError("every news feed failed: " + "; ".join(f"{s['name']}: {s['error']}" for s in statuses))
    return stories, statuses


def story_clusters(stories: list[dict], config: dict) -> list[dict]:
    """Group stories about the same event; one record per event with the outlets that covered it."""
    scoring = config["news"]["scoring"]
    clusters = []
    for group in cluster_stories(stories, config["news"]["dedupe"]):
        group.sort(key=lambda s: s["published"])
        outlets = []
        for story in group:
            if story["feed_id"] not in [o["feed_id"] for o in outlets]:
                outlets.append(story)
        lead = max(group, key=lambda s: ((s["topic"] or {}).get("weight", 0), len(s["title"]) > 25, -s["published"].timestamp()))
        topic = max((s["topic"] for s in group if s["topic"]), key=lambda t: t["weight"], default=None)
        clusters.append({"lead": lead, "group": group, "outlets": outlets, "topic": topic,
                         "official": any(s["official"] for s in group),
                         "latest": max(s["published"] for s in group),
                         "outlet_bonus": min(scoring["maxOutletBonus"], scoring["perExtraOutlet"] * (len(outlets) - 1))})
    return clusters


def build_news(stories: list[dict], statuses: list[dict], config: dict, now: datetime) -> dict:
    news = config["news"]
    scoring = news["scoring"]
    cutoff = now - timedelta(hours=news["lookbackHours"])
    clusters = [c for c in story_clusters([s for s in stories if s["published"] >= cutoff], config)]
    qualified = []
    for cluster in clusters:
        if cluster["topic"] is None and len(cluster["outlets"]) < 2:
            continue
        age_h = max(0.0, (now - cluster["latest"]).total_seconds() / 3600)
        recency = scoring["recencyBonusMax"] * max(0.0, 1 - age_h / max(news["lookbackHours"], 1))
        cluster["score"] = (cluster["topic"]["weight"] if cluster["topic"] else 0) + cluster["outlet_bonus"] + recency
        qualified.append(cluster)
    qualified.sort(key=lambda c: (-c["score"], -c["latest"].timestamp()))
    items = []
    for cluster in qualified[: config["display"]["newsCount"]]:
        lead = cluster["lead"]
        item = {
            "id": hashlib.sha1(lead["canonical_url"].encode()).hexdigest()[:12],
            "headline": lead["title"], "publisher": lead["publisher"], "published_at": lead["published_at"], "url": lead["url"],
            "topic": cluster["topic"]["id"] if cluster["topic"] else "multi-outlet",
            "topic_label": cluster["topic"]["label"] if cluster["topic"] else "Widely covered",
            "also_covered_by": [{"publisher": o["publisher"], "url": o["url"]} for o in cluster["outlets"] if o["feed_id"] != lead["feed_id"]],
        }
        if lead.get("description"):
            item["description"] = lead["description"]
        items.append(item)
    return {
        "snapshot_at": iso(now),
        "window_hours": news["lookbackHours"],
        "feeds": [{k: s[k] for k in ("id", "name", "ok", "error")} for s in statuses],
        "items": items,
    }


def validate_news(data: Any, config: dict) -> None:
    if not isinstance(data, dict) or not parse_iso(data.get("snapshot_at")):
        raise SectionError("news: missing snapshot time")
    items = data.get("items")
    if not isinstance(items, list) or len(items) > config["display"]["newsCount"]:
        raise SectionError("news: bad item list")
    publishers = {f["name"]: f["domains"] for f in config["news"]["feeds"]}
    snapshot = parse_iso(data["snapshot_at"])
    window = timedelta(hours=config["news"]["lookbackHours"])
    seen_urls, seen_ids = set(), set()
    for item in items:
        for key in ("id", "headline", "publisher", "published_at", "url", "topic_label"):
            if not item.get(key):
                raise SectionError(f"news: story missing {key}")
        published = parse_iso(item["published_at"])
        if not published or published > snapshot + timedelta(minutes=config["news"].get("maxItemAgeFutureMinutes", 10)):
            raise SectionError("news: bad publication time")
        if snapshot - published > window:
            raise SectionError("news: story older than the digest window")
        if item["publisher"] not in publishers or not host_allowed(item["url"], publishers[item["publisher"]]):
            raise SectionError("news: story link does not point at its publisher")
        if canonical_url(item["url"]) in seen_urls or item["id"] in seen_ids:
            raise SectionError("news: duplicate story")
        seen_urls.add(canonical_url(item["url"]))
        seen_ids.add(item["id"])


# ---------------------------------------------------------------------------
# watchlist
# ---------------------------------------------------------------------------

def excluded_reason(coin: dict, excluded: dict[str, str], config: dict) -> str | None:
    if coin["id"] in excluded:
        return excluded[coin["id"]]
    if is_stablecoin(coin, excluded, config):
        return "stablecoin"
    label = f"{coin['name']} {coin['symbol']}"
    for rule in config["watchlist"]["excludeNamePatterns"]:
        if re.search(rule["pattern"], label):
            return rule["label"]
    return None


def baseline_snapshots(history: dict, today_key: str, wl: dict) -> list[tuple[str, dict]]:
    """The most recent prior daily snapshots (strictly before today), newest first, inside the age window."""
    today = date.fromisoformat(today_key)
    oldest = today - timedelta(days=wl["maxBaselineAgeDays"])
    days = []
    for key, volumes in (history.get("days") or {}).items():
        try:
            day = date.fromisoformat(key)
        except ValueError:
            continue
        if oldest <= day < today and isinstance(volumes, dict) and volumes:
            days.append((key, volumes))
    days.sort(key=lambda kv: kv[0], reverse=True)
    return days[: wl["baselineDays"]]


def coin_baseline(coin_id: str, snapshots: list[tuple[str, dict]], wl: dict) -> float | None:
    values = [v[coin_id] for _, v in snapshots if finite(v.get(coin_id)) and v[coin_id] > 0]
    if len(values) < wl["baselineDays"]:
        return None
    return float(statistics.median(values))


def coin_mentioned(coin: dict, title: str, alias_blocklist: set[str]) -> bool:
    name, symbol = coin["name"], coin["symbol"]
    if name.lower() in alias_blocklist:
        return False
    words = name.split()
    if len(words) >= 2 or len(name) >= 6:
        if re.search(r"(?<![A-Za-z0-9])" + re.escape(name) + r"(?![A-Za-z0-9])", title, re.I):
            return True
    elif re.search(r"(?<![A-Za-z0-9])" + re.escape(name) + r"(?![A-Za-z0-9])", title):
        return True
    if len(symbol) >= 3 and symbol.lower() not in alias_blocklist:
        return bool(re.search(r"(?<![A-Za-z0-9])\$?" + re.escape(symbol) + r"(?![A-Za-z0-9])", title))
    return False


def find_catalyst(coin: dict, clusters: list[dict], wl: dict, now: datetime) -> dict | None:
    cat = wl["catalyst"]
    blocklist = {a.lower() for a in cat.get("aliasBlocklist", [])}
    cutoff = now - timedelta(hours=cat["lookbackHours"])
    best = None
    for cluster in clusters:
        if cluster["latest"] < cutoff:
            continue
        independent = len(cluster["outlets"]) >= cat["minIndependentOutlets"]
        official = cat.get("officialFeedCounts", True) and cluster["official"]
        if not (independent or official):
            continue
        if not any(coin_mentioned(coin, s["title"], blocklist) for s in cluster["group"]):
            continue
        if best is None or cluster["latest"] > best["latest"]:
            best = cluster
    if best is None:
        return None
    lead = best["lead"]
    return {"title": lead["title"], "publisher": lead["publisher"], "url": lead["url"], "published_at": lead["published_at"],
            "outlets": [o["publisher"] for o in best["outlets"]]}


def fmt_template(template: str, **values: Any) -> str:
    return template.format_map(values)


def join_names(names: list[str]) -> str:
    if len(names) <= 1:
        return "".join(names)
    return ", ".join(names[:-1]) + " and " + names[-1]


def screen_watchlist(universe: list[dict], excluded: dict[str, str], history: dict, news_clusters: list[dict] | None,
                     trending: list[str], config: dict, now: datetime) -> dict:
    wl = config["watchlist"]
    today_key = et_day(now)
    snapshots = baseline_snapshots(history, today_key, wl)
    criteria = {
        "rankMin": wl["rankMin"], "rankMax": wl["rankMax"], "minVolume24hUsd": wl["minVolume24hUsd"],
        "baselineDays": wl["baselineDays"], "volumeMultiple": wl["volumeMultiple"], "minGain7dPct": wl["minGain7dPct"],
        "catalystLookbackHours": wl["catalyst"]["lookbackHours"],
        "catalystMinOutlets": wl["catalyst"]["minIndependentOutlets"],
    }
    base = {"snapshot_at": iso(now), "criteria": criteria, "history_days": len(snapshots),
            "required_days": wl["baselineDays"], "items": [], "catalyst_rule_active": news_clusters is not None,
            "source": {"name": "CoinGecko", "url": config["coingecko"]["attributionUrl"]}}
    if len(snapshots) < wl["baselineDays"]:
        base["status"] = "building_history"
        return base

    candidates, screened = [], 0
    trending_set = set(trending)
    for coin in universe:
        if not (wl["rankMin"] <= coin["rank"] <= wl["rankMax"]):
            continue
        if not (pos(coin["price"]) and pos(coin["market_cap"]) and pos(coin["volume_24h"])):
            continue
        if coin["volume_24h"] < wl["minVolume24hUsd"] or excluded_reason(coin, excluded, config):
            continue
        screened += 1
        median = coin_baseline(coin["id"], snapshots, wl)
        if median is None:
            continue
        multiple = coin["volume_24h"] / median
        if multiple <= wl["volumeMultiple"]:
            continue
        reasons = []
        template_values = {"multiple": f"{multiple:.1f}\u00d7", "baselineDays": wl["baselineDays"]}
        gain = coin["change_7d"]
        if finite(gain) and gain >= wl["minGain7dPct"]:
            reasons.append({"type": "momentum_volume",
                            "text": fmt_template(wl["reasonTemplates"]["momentum_volume"], gain7d=f"{gain:.1f}%", **template_values),
                            "source": None})
        catalyst = find_catalyst(coin, news_clusters, wl, now) if news_clusters is not None else None
        if catalyst:
            reasons.append({"type": "catalyst_volume",
                            "text": fmt_template(wl["reasonTemplates"]["catalyst_volume"], outlets=join_names(catalyst["outlets"]), **template_values),
                            "source": {k: catalyst[k] for k in ("title", "publisher", "url", "published_at")}})
        if not reasons:
            continue
        candidates.append({
            "id": coin["id"], "rank": coin["rank"], "name": coin["name"], "symbol": coin["symbol"],
            "price": coin["price"], "change_24h": coin["change_24h"], "change_7d": coin["change_7d"],
            "market_cap": coin["market_cap"], "volume_24h": coin["volume_24h"],
            "volume_median": median, "volume_multiple": round(multiple, 2), "baseline_days": wl["baselineDays"],
            "reasons": reasons, "trending_search": coin["id"] in trending_set,
            "url": f"https://www.coingecko.com/en/coins/{urllib.parse.quote(coin['id'])}",
        })
    candidates.sort(key=lambda c: (-len(c["reasons"]), -c["volume_multiple"], c["rank"]))
    base["items"] = candidates[: config["display"]["watchlistCount"]]
    base["screened_count"] = screened
    base["qualified_count"] = len(candidates)
    base["status"] = "ok" if base["items"] else "none_qualified"
    return base


def annotate_watchlist(data: dict, previous: dict | None, cg: CoinGecko | None, config: dict, now: datetime) -> None:
    """first_added (for the 'New to the SIFT watchlist' label) and launch date (for 'recently launched')."""
    today_key = et_day(now)
    prior = {i["id"]: i for i in ((previous or {}).get("items") or []) if isinstance(i, dict) and i.get("id")}
    launch_days = config["watchlist"]["recentlyLaunchedDays"]
    for item in data["items"]:
        first = (prior.get(item["id"]) or {}).get("first_added") or today_key
        item["first_added"] = first
        item["new_to_watchlist"] = first == today_key
        item["launched_on"] = (prior.get(item["id"]) or {}).get("launched_on")
        if item["launched_on"] is None and cg is not None:
            try:
                genesis = cg.coin_profile(item["id"]).get("genesis_date")
                if isinstance(genesis, str) and re.match(r"^\d{4}-\d{2}-\d{2}$", genesis):
                    item["launched_on"] = genesis
            except (SectionError, AttributeError):
                pass
        launched = None
        if item["launched_on"]:
            try:
                launched = date.fromisoformat(item["launched_on"])
            except ValueError:
                item["launched_on"] = None
        item["recently_launched"] = bool(launched and 0 <= (date.fromisoformat(today_key) - launched).days <= launch_days)


def validate_watchlist(data: Any, config: dict) -> None:
    wl = config["watchlist"]
    if not isinstance(data, dict) or not parse_iso(data.get("snapshot_at")):
        raise SectionError("watchlist: missing snapshot time")
    if data.get("status") not in ("ok", "building_history", "none_qualified"):
        raise SectionError("watchlist: bad status")
    items = data.get("items")
    if not isinstance(items, list) or len(items) > config["display"]["watchlistCount"]:
        raise SectionError("watchlist: bad item list")
    if (data["status"] == "ok") != bool(items):
        raise SectionError("watchlist: status does not match items")
    if data["status"] == "building_history" and items:
        raise SectionError("watchlist: items listed before the volume baseline exists")
    seen = set()
    for item in items:
        for key in ("id", "name", "symbol", "url"):
            if not item.get(key):
                raise SectionError(f"watchlist: coin missing {key}")
        if item["id"] in seen:
            raise SectionError("watchlist: duplicate coin")
        seen.add(item["id"])
        if not (isinstance(item.get("rank"), int) and wl["rankMin"] <= item["rank"] <= wl["rankMax"]):
            raise SectionError(f"watchlist: {item['symbol']} outside the screened rank range")
        if not (pos(item.get("price")) and pos(item.get("market_cap")) and pos(item.get("volume_24h")) and item["volume_24h"] >= wl["minVolume24hUsd"]):
            raise SectionError(f"watchlist: {item['symbol']} fails the volume or data check")
        if not (pos(item.get("volume_median")) and pos(item.get("volume_multiple")) and item["volume_multiple"] > wl["volumeMultiple"]):
            raise SectionError(f"watchlist: {item['symbol']} lacks a measurable volume reason")
        reasons = item.get("reasons")
        if not reasons:
            raise SectionError(f"watchlist: {item['symbol']} has no reason")
        for reason in reasons:
            if reason.get("type") not in ("momentum_volume", "catalyst_volume") or not reason.get("text"):
                raise SectionError(f"watchlist: {item['symbol']} has an unsupported reason")
            if reason["type"] == "momentum_volume" and not (finite(item.get("change_7d")) and item["change_7d"] >= wl["minGain7dPct"]):
                raise SectionError(f"watchlist: {item['symbol']} momentum reason without the 7-day gain")
            if reason["type"] == "catalyst_volume":
                source = reason.get("source") or {}
                if not str(source.get("url", "")).startswith("http") or not source.get("title"):
                    raise SectionError(f"watchlist: {item['symbol']} catalyst has no source link")
        if not isinstance(item.get("new_to_watchlist"), bool) or not isinstance(item.get("recently_launched"), bool):
            raise SectionError(f"watchlist: {item['symbol']} missing new/launched flags")


# ---------------------------------------------------------------------------
# orchestration
# ---------------------------------------------------------------------------

VALIDATORS = {"markets": validate_markets, "news": validate_news, "watchlist": validate_watchlist}


def empty_section() -> dict:
    return {"last_success": None, "last_attempt": None, "last_error": None, "data": None}


def settle(name: str, previous: dict | None, now: datetime, build: Callable[[], Any], config: dict) -> tuple[dict, bool]:
    """Run one section builder. On any failure keep the previous valid snapshot and its last_success time."""
    section = dict(previous) if isinstance(previous, dict) else empty_section()
    for key, value in empty_section().items():
        section.setdefault(key, value)
    section["last_attempt"] = iso(now)
    try:
        data = build()
        VALIDATORS[name](data, config)
    except SectionError as err:
        section["last_error"] = secret_scrub(str(err))
        return section, False
    except Exception as err:  # unexpected provider shape: still keep the old snapshot
        section["last_error"] = secret_scrub(f"unexpected {type(err).__name__}: {err}")
        return section, False
    section.update(last_success=iso(now), last_error=None, data=data)
    return section, True


def update_history(history: dict, universe: list[dict], now: datetime, config: dict) -> dict:
    wl = config["watchlist"]
    today = et_day(now)
    days = dict(history.get("days") or {})
    days[today] = {c["id"]: round(c["volume_24h"], 2) for c in universe if c["rank"] <= wl["rankMax"] and pos(c["volume_24h"])}
    keep_from = date.fromisoformat(today) - timedelta(days=wl["historyRetentionDays"])
    days = {k: v for k, v in days.items() if _safe_day(k) and _safe_day(k) >= keep_from}
    return {"schema_version": SCHEMA_VERSION, "note": "Daily 24-hour volume snapshots (USD) used as the watchlist volume baseline.",
            "days": dict(sorted(days.items()))}


def _safe_day(key: str) -> date | None:
    try:
        return date.fromisoformat(key)
    except ValueError:
        return None


def run_refresh(config: dict, now: datetime, previous: dict | None, history: dict, get: HttpGet = http_get,
                api_key: str = "", plan: str = "demo") -> tuple[dict, dict, dict[str, bool]]:
    previous = previous if isinstance(previous, dict) else {}
    prev_sections = previous.get("sections") or {}
    cg = CoinGecko(config, get, api_key, plan)

    universe: list[dict] | None = None
    universe_err: str | None = None
    try:
        universe = fetch_universe(cg, config)
    except SectionError as err:
        universe_err = str(err)

    news_stories: list[dict] | None = None
    news_statuses: list[dict] = []
    news_err: str | None = None
    try:
        news_stories, news_statuses = fetch_news_pool(config, now, get)
    except SectionError as err:
        news_err = str(err)

    excluded: dict[str, str] = {}
    exclusion_failures: list[str] = []
    trending: list[str] = []
    if universe is not None:
        excluded, exclusion_failures = fetch_exclusions(cg, config)
        if config["watchlist"].get("useTrendingAsContext"):
            try:
                trending = cg.trending()
            except SectionError:
                trending = []

    def need(value: Any, error: str | None) -> Any:
        if value is None:
            raise SectionError(error or "provider unavailable")
        return value

    results: dict[str, bool] = {}
    sections: dict[str, dict] = {}

    sections["markets"], results["markets"] = settle(
        "markets", prev_sections.get("markets"), now,
        lambda: build_markets(need(universe, universe_err), excluded, config, now), config)

    sections["news"], results["news"] = settle(
        "news", prev_sections.get("news"), now,
        lambda: build_news(need(news_stories, news_err), news_statuses, config, now), config)

    clusters = story_clusters(news_stories, config) if news_stories is not None else None

    def build_watch() -> dict:
        coins = need(universe, universe_err)
        if exclusion_failures:
            raise SectionError("could not load exclusion lists: " + "; ".join(exclusion_failures))
        data = screen_watchlist(coins, excluded, history, clusters, trending, config, now)
        prev_data = (prev_sections.get("watchlist") or {}).get("data")
        annotate_watchlist(data, prev_data, cg if data["items"] else None, config, now)
        return data

    sections["watchlist"], results["watchlist"] = settle("watchlist", prev_sections.get("watchlist"), now, build_watch, config)

    new_history = update_history(history, universe, now, config) if universe is not None else history
    brief = {
        "schema_version": SCHEMA_VERSION,
        "generated_at": iso(now),
        "timezone": "America/New_York",
        "sections": sections,
    }
    return brief, new_history, results


def validate_brief(brief: Any, config: dict) -> None:
    """Whole-file check run before anything is published. Raises SectionError.

    A section refreshed in this run (last_success equals generated_at) is checked against the
    current config. A retained snapshot is only checked for structure, so tightening a setting
    later never blocks publishing the other sections."""
    if not isinstance(brief, dict) or brief.get("schema_version") != SCHEMA_VERSION:
        raise SectionError("brief.json: wrong schema_version")
    sections = brief.get("sections")
    if not isinstance(sections, dict) or set(sections) != set(SECTIONS):
        raise SectionError("brief.json: sections must be markets, news and watchlist")
    for name in SECTIONS:
        section = sections[name]
        for key in ("last_success", "last_attempt", "last_error", "data"):
            if key not in section:
                raise SectionError(f"{name}: missing {key}")
        if section["last_success"] is None:
            if section["data"] is not None:
                raise SectionError(f"{name}: data present without a last_success time")
            continue
        if not parse_iso(section["last_success"]):
            raise SectionError(f"{name}: bad last_success")
        if section["last_success"] == brief.get("generated_at"):
            VALIDATORS[name](section["data"], config)
        elif not (isinstance(section["data"], dict) and parse_iso(section["data"].get("snapshot_at"))):
            raise SectionError(f"{name}: retained snapshot is missing its snapshot time")


def emit_warning(message: str) -> None:
    if os.environ.get("GITHUB_ACTIONS"):
        print(f"::warning title=Crypto Daily Brief::{message}")
    else:
        print(f"WARNING: {message}", file=sys.stderr)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", action="store_true", help="validate the published JSON only; no network")
    parser.add_argument("--dry-run", action="store_true", help="fetch and validate but do not write files")
    parser.add_argument("--config", default=str(CONFIG_PATH))
    args = parser.parse_args(argv)

    config = load_config(Path(args.config))
    previous = read_json(BRIEF_PATH, {})

    if args.check:
        try:
            validate_brief(previous, config)
        except SectionError as err:
            print(f"INVALID: {err}", file=sys.stderr)
            return 1
        stamps = {n: previous["sections"][n]["last_success"] for n in SECTIONS}
        print("brief.json OK:", json.dumps(stamps))
        return 0

    now = datetime.now(timezone.utc)
    history = read_json(HISTORY_PATH, {"days": {}})
    brief, new_history, results = run_refresh(
        config, now, previous, history,
        api_key=os.environ.get("COINGECKO_API_KEY", "").strip(),
        plan=os.environ.get("COINGECKO_API_PLAN", "demo").strip().lower() or "demo")

    try:
        validate_brief(brief, config)
    except SectionError as err:
        print(f"Refusing to publish: {err}", file=sys.stderr)
        return 1

    failed = [n for n, ok in results.items() if not ok]
    for name in SECTIONS:
        section = brief["sections"][name]
        state = "refreshed" if results[name] else ("kept last valid snapshot" if section["data"] else "no data yet")
        print(f"{name}: {state}" + ("" if results[name] else f" ({section['last_error']})"))
        if not results[name]:
            emit_warning(f"{name} refresh failed: {section['last_error']}")
    if not args.dry_run:
        write_json_atomic(BRIEF_PATH, brief)
        write_json_atomic(HISTORY_PATH, new_history)
        print(f"wrote {BRIEF_PATH.relative_to(ROOT)} and {HISTORY_PATH.relative_to(ROOT)}")
    return 2 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
