"""Canonical small-cap alert record (schema v1): strict validation, policy checks, stable IDs.

Standard library only. The same validator gates ingestion on the server and the producer
before it notifies or publishes, so a record that fails here is never delivered or shown.
"""
from __future__ import annotations

import hashlib
import ipaddress
import json
import math
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "data" / "small_cap_alerts"
POLICY_PATH = DATA_DIR / "policy.json"

SCHEMA_VERSION = 1
ID_RE = re.compile(r"^sca_(\d{8})_([A-Z0-9]{1,6})_([0-9a-f]{8})$")
TICKER_RE = re.compile(r"^[A-Z]{1,5}$")
TS_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")
CONTROL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\u2028\u2029\u202a-\u202e\u2066-\u2069]")

TOP_KEYS = {
    "schema_version", "policy_version", "id", "alert_type", "timing", "related_alert_id", "published_at",
    "evidence_public_at", "ticker", "company", "exchange", "sector", "evidence_type", "headline",
    "what_changed", "why_now", "already_moved", "risks", "invalidation", "market_cap", "price_at_alert",
    "price_move", "volume_liquidity", "financing", "evidence",
}
REQUIRED_KEYS = TOP_KEYS - {"related_alert_id"}
PREVIEW_ONLY_KEYS = {"preview_fixture"}

SOURCE_KEYS = {"label", "url", "retrieved_at"}
BLOCK_SPECS = {
    "market_cap": {"value_usd": "usd"},
    "price_at_alert": {"value_usd": "usd"},
    "price_move": {"pct": "pct", "from_price_usd": "usd", "from_as_of": "ts", "to_price_usd": "usd", "to_as_of": "ts"},
    "volume_liquidity": {"avg_daily_volume_shares": "count", "avg_daily_dollar_volume_usd": "usd", "latest_volume_shares": "count",
                         "window_days": "days"},
    "financing": {"cash_usd": "usd", "quarterly_burn_usd": "usd", "runway_months": "months", "dilution_note": "text"},
}
EVIDENCE_KEYS = {"kind", "label", "url", "published_at"}


class PolicyError(Exception):
    pass


def load_policy(path: Path | None = None) -> dict:
    doc = json.loads((path or POLICY_PATH).read_text(encoding="utf-8"))
    if doc.get("schema_version") != SCHEMA_VERSION:
        raise PolicyError("policy schema_version mismatch")
    return doc


def parse_ts(value: str) -> datetime:
    return datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def now_utc() -> datetime:
    return datetime.now(timezone.utc).replace(microsecond=0)


def iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def make_id(ticker: str, alert_type: str, evidence_public_at: str, primary_url: str) -> str:
    """Stable across rescans of the same evidence: ticker + type + evidence date + primary evidence URL."""
    key = "|".join([ticker, alert_type, evidence_public_at[:10], primary_url.strip().rstrip("/").lower()])
    digest = hashlib.sha256(key.encode("utf-8")).hexdigest()[:8]
    return f"sca_{evidence_public_at[:10].replace('-', '')}_{ticker}_{digest}"


def canonical_json(record: dict) -> str:
    return json.dumps(record, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def permalink(alert_id: str, base_url: str) -> str:
    return base_url.rstrip("/") + "/small-cap-alerts.html?alert=" + alert_id


def url_problem(url, policy: dict, preview: bool) -> str | None:
    """Return why a URL is unsafe as a public source link, or None if it is acceptable."""
    if not isinstance(url, str) or not url:
        return "must be a non-empty string"
    if len(url) > policy["limits"]["url"]:
        return "too long"
    if CONTROL_RE.search(url) or re.search(r"\s|\\", url):
        return "contains whitespace, backslash or control characters"
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError:
        return "is not a valid URL"
    if parts.scheme != "https":
        return "must use https"
    if parts.username is not None or parts.password is not None or "@" in parts.netloc:
        return "must not contain credentials"
    if port not in (None, 443):
        return "must not use a custom port"
    host = (parts.hostname or "").lower().rstrip(".")
    if not host or "." not in host:
        return "must have a public domain name"
    try:
        ipaddress.ip_address(host)
        return "must not be an IP address"
    except ValueError:
        pass
    if not re.fullmatch(r"[a-z0-9-]+(\.[a-z0-9-]+)+", host):
        return "has an invalid host name"
    ev = policy["evidence"]
    if not preview:
        if host in ev["reserved_hosts"] or any(host.endswith(s) for s in ev["reserved_host_suffixes"]):
            return "uses a reserved or private host name"
        for reserved in ev["reserved_hosts"]:
            if host.endswith("." + reserved):
                return "uses a reserved or private host name"
    return None


def host_of(url: str) -> str:
    return (urlsplit(url).hostname or "").lower().rstrip(".")


def host_blocked(host: str, policy: dict) -> bool:
    return any(host == b or host.endswith("." + b) for b in policy["evidence"]["blocked_hosts"])


def _is_num(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def compute_timing(record: dict, policy: dict) -> str:
    pct = (record.get("price_move") or {}).get("pct")
    if not _is_num(pct):
        return "unconfirmed"
    return "update" if pct >= policy["thresholds"]["already_moved_pct"] else "early"


def flags_for(record: dict, policy: dict) -> list[str]:
    """Plain-language caution flags derived from verified figures only. Never invents data."""
    t = policy["thresholds"]
    out = []
    vol = record.get("volume_liquidity") or {}
    dv = vol.get("avg_daily_dollar_volume_usd")
    if _is_num(dv) and dv < t["min_avg_daily_dollar_volume_usd"]:
        out.append("thin_liquidity")
    fin = record.get("financing") or {}
    rw = fin.get("runway_months")
    if _is_num(rw) and rw < t["runway_warning_months"]:
        out.append("short_runway")
    return out


class Validation:
    def __init__(self) -> None:
        self.errors: list[str] = []

    def err(self, path: str, msg: str) -> None:
        self.errors.append(f"{path}: {msg}")


def _text(v: Validation, path: str, value, limit: int, *, allow_empty=False) -> bool:
    if not isinstance(value, str):
        v.err(path, "must be a string")
        return False
    if not allow_empty and not value.strip():
        v.err(path, "must not be empty")
        return False
    if len(value) > limit:
        v.err(path, f"must be at most {limit} characters")
        return False
    if CONTROL_RE.search(value):
        v.err(path, "contains control characters")
        return False
    if "<" in value or ">" in value:
        v.err(path, "must be plain text (no angle brackets)")
        return False
    return True


def _ts(v: Validation, path: str, value, *, nullable=False) -> datetime | None:
    if value is None:
        if not nullable:
            v.err(path, "is required")
        return None
    if not isinstance(value, str) or not TS_RE.match(value):
        v.err(path, "must be a UTC timestamp like 2026-12-04T14:30:00Z")
        return None
    try:
        return parse_ts(value)
    except ValueError:
        v.err(path, "is not a real date")
        return None


def _number(v: Validation, path: str, value, kind: str) -> None:
    if value is None:
        return
    if kind == "text":
        return
    if not _is_num(value):
        v.err(path, "must be a number or null")
        return
    if kind in ("usd", "count", "days", "months") and value < 0:
        v.err(path, "must not be negative")
    if kind == "usd" and value > 1e13:
        v.err(path, "is implausibly large")
    if kind == "pct" and not -100 <= value <= 100000:
        v.err(path, "is outside a plausible percentage range")


def validate_alert(alert, policy: dict | None = None, *, preview: bool = False, now: datetime | None = None) -> list[str]:
    """Return a list of problems. An empty list means the record may be published."""
    policy = policy or load_policy()
    v = Validation()
    now = now or now_utc()
    lim = policy["limits"]
    if not isinstance(alert, dict):
        return ["alert: must be an object"]

    allowed = TOP_KEYS | (PREVIEW_ONLY_KEYS if preview else set())
    for key in sorted(set(alert) - allowed):
        v.err(key, "is not a recognised field")
    for key in sorted(REQUIRED_KEYS - set(alert)):
        v.err(key, "is required")
    if v.errors:
        return v.errors

    if alert["schema_version"] != SCHEMA_VERSION or isinstance(alert["schema_version"], bool):
        v.err("schema_version", f"must be {SCHEMA_VERSION}")
    if alert["policy_version"] != policy["policy_version"] or isinstance(alert["policy_version"], bool):
        v.err("policy_version", f"must match the current policy ({policy['policy_version']})")
    if "preview_fixture" in alert and alert["preview_fixture"] is not True:
        v.err("preview_fixture", "must be true when present")

    ticker = alert["ticker"]
    if not isinstance(ticker, str) or not TICKER_RE.match(ticker):
        v.err("ticker", "must be 1-5 uppercase letters")
        ticker = None
    _text(v, "company", alert["company"], lim["company"])
    if alert["exchange"] not in policy["exchanges"]:
        v.err("exchange", "must be one of " + ", ".join(policy["exchanges"]) + " (listed companies only)")
    if alert["sector"] not in {s["id"] for s in policy["sectors"]}:
        v.err("sector", "is not a known sector")
    alert_type = alert["alert_type"]
    if alert_type not in {t["id"] for t in policy["alert_types"]}:
        v.err("alert_type", "must be new_catalyst, follow_up or risk_update")
    ev_types = {e["id"]: e for e in policy["evidence_types"]}
    if alert["evidence_type"] not in ev_types:
        v.err("evidence_type", "is not a known evidence type")
    elif alert_type in {t["id"] for t in policy["alert_types"]} and alert_type not in ev_types[alert["evidence_type"]]["alert_types"]:
        v.err("evidence_type", f"{alert['evidence_type']} cannot support a {alert_type} alert")

    _text(v, "headline", alert["headline"], lim["headline"])
    for key in ("what_changed", "why_now", "already_moved"):
        _text(v, key, alert[key], lim["paragraph"])
    for key in ("risks", "invalidation"):
        items = alert[key]
        if not isinstance(items, list) or not 1 <= len(items) <= lim["list_items_max"]:
            v.err(key, f"must list 1-{lim['list_items_max']} items")
        else:
            for i, item in enumerate(items):
                _text(v, f"{key}[{i}]", item, lim["list_item"])

    published = _ts(v, "published_at", alert["published_at"])
    evidence_at = _ts(v, "evidence_public_at", alert["evidence_public_at"])
    skew = timedelta(minutes=policy["thresholds"]["max_future_skew_minutes"])
    if published and published > now + skew:
        v.err("published_at", "is in the future")
    if evidence_at and evidence_at > now + skew:
        v.err("evidence_public_at", "is in the future")
    if published and evidence_at and evidence_at > published:
        v.err("evidence_public_at", "cannot be after published_at")
    if published and evidence_at and alert_type == "new_catalyst":
        max_age = timedelta(days=policy["thresholds"]["max_evidence_age_days"])
        if published - evidence_at > max_age:
            v.err("evidence_public_at", f"is older than {policy['thresholds']['max_evidence_age_days']} days, so this is not a New Catalyst")

    alert_id = alert["id"]
    m = ID_RE.match(alert_id) if isinstance(alert_id, str) else None
    if not m:
        v.err("id", "must look like sca_YYYYMMDD_TICKER_xxxxxxxx")
    else:
        if ticker and m.group(2) != ticker:
            v.err("id", "ticker segment does not match ticker")
        if evidence_at and m.group(1) != evidence_at.strftime("%Y%m%d"):
            v.err("id", "date segment must be the evidence_public_at date")
    related = alert.get("related_alert_id")
    if related is not None and (not isinstance(related, str) or not ID_RE.match(related) or related == alert_id):
        v.err("related_alert_id", "must be the ID of a different alert")

    for block, spec in BLOCK_SPECS.items():
        data = alert[block]
        if not isinstance(data, dict):
            v.err(block, "must be an object")
            continue
        extra = set(data) - set(spec) - {"as_of", "source"}
        for key in sorted(extra):
            v.err(f"{block}.{key}", "is not a recognised field")
        for key, kind in spec.items():
            if key not in data:
                v.err(f"{block}.{key}", "is required (use null if unavailable)")
            elif kind == "ts":
                _ts(v, f"{block}.{key}", data[key], nullable=True)
            elif kind == "text":
                if data[key] is not None:
                    _text(v, f"{block}.{key}", data[key], lim["paragraph"])
            else:
                _number(v, f"{block}.{key}", data[key], kind)
        if "as_of" not in data or "source" not in data:
            v.err(block, "needs as_of and source (null when every figure is unavailable)")
            continue
        figures = [data.get(k) for k, kind in spec.items() if kind not in ("ts", "text")]
        has_figure = any(x is not None for x in figures)
        as_of = _ts(v, f"{block}.as_of", data["as_of"], nullable=not has_figure)
        if as_of and as_of > now + skew:
            v.err(f"{block}.as_of", "is in the future")
        src = data["source"]
        if src is None:
            if has_figure:
                v.err(f"{block}.source", "is required whenever a figure is given")
        elif not isinstance(src, dict) or set(src) - SOURCE_KEYS or "label" not in src:
            v.err(f"{block}.source", "must be an object with label, url and retrieved_at")
        else:
            _text(v, f"{block}.source.label", src["label"], lim["label"])
            if src.get("url") is not None:
                problem = url_problem(src["url"], policy, preview)
                if problem:
                    v.err(f"{block}.source.url", problem)
            if src.get("retrieved_at") is not None:
                _ts(v, f"{block}.source.retrieved_at", src["retrieved_at"])
        if not has_figure and data.get("as_of") is not None:
            v.err(f"{block}.as_of", "must be null when no figure is given")

    mc = alert["market_cap"]
    if isinstance(mc, dict):
        cap = mc.get("value_usd")
        t = policy["thresholds"]
        if cap is None:
            if t["require_verified_market_cap"]:
                v.err("market_cap.value_usd", "a verified market cap is required to confirm micro/small-cap status")
        elif _is_num(cap):
            if t["market_cap_usd"]["max"] is not None and cap > t["market_cap_usd"]["max"]:
                v.err("market_cap.value_usd", "is above the small-cap ceiling")
            if t["market_cap_usd"]["min"] is not None and cap < t["market_cap_usd"]["min"]:
                v.err("market_cap.value_usd", "is below the minimum market cap")

    pm = alert["price_move"]
    if isinstance(pm, dict) and all(_is_num(pm.get(k)) for k in ("pct", "from_price_usd", "to_price_usd")) and pm["from_price_usd"] > 0:
        expected = (pm["to_price_usd"] / pm["from_price_usd"] - 1) * 100
        if abs(expected - pm["pct"]) > 0.15:
            v.err("price_move.pct", f"does not match from/to prices (expected about {expected:.1f})")
    pa = alert["price_at_alert"]
    if isinstance(pa, dict) and isinstance(pm, dict) and _is_num(pa.get("value_usd")) and _is_num(pm.get("to_price_usd")):
        if pm["to_price_usd"] != pa["value_usd"]:
            v.err("price_move.to_price_usd", "must equal price_at_alert.value_usd")

    expected_timing = compute_timing(alert, policy)
    if alert["timing"] not in policy["timing_labels"]:
        v.err("timing", "must be early, update or unconfirmed")
    elif alert["timing"] != expected_timing:
        v.err("timing", f"must be '{expected_timing}' given price_move.pct and the already-moved threshold")
    if alert_type == "new_catalyst" and alert["timing"] != "early":
        v.err("alert_type", "a stock that already moved, or whose move is unconfirmed, is an update (follow_up or risk_update), not a New Catalyst")

    evidence = alert["evidence"]
    kinds = {k["id"]: k for k in policy["evidence"]["kinds"]}
    if not isinstance(evidence, list) or not 1 <= len(evidence) <= lim["evidence_max"]:
        v.err("evidence", f"must list 1-{lim['evidence_max']} public sources")
    else:
        primary = False
        seen = set()
        for i, item in enumerate(evidence):
            p = f"evidence[{i}]"
            if not isinstance(item, dict) or set(item) != EVIDENCE_KEYS:
                v.err(p, "must have exactly kind, label, url, published_at")
                continue
            if item["kind"] not in kinds:
                v.err(f"{p}.kind", "must be sec_filing, company_ir, customer_release, government_release or other_public (rumors and social posts are private leads, not evidence)")
                continue
            _text(v, f"{p}.label", item["label"], lim["label"])
            _ts(v, f"{p}.published_at", item["published_at"])
            problem = url_problem(item["url"], policy, preview)
            if problem:
                v.err(f"{p}.url", problem)
                continue
            host = host_of(item["url"])
            if host_blocked(host, policy):
                v.err(f"{p}.url", f"{host} is a social or rumor source; keep it as a private lead")
            if item["kind"] == "sec_filing" and host not in policy["evidence"]["sec_hosts"]:
                v.err(f"{p}.url", "an SEC filing must link to sec.gov")
            if item["kind"] == "government_release" and not any(host.endswith(s) for s in policy["evidence"]["government_host_suffixes"]):
                v.err(f"{p}.url", "a government release must link to a government domain")
            if item["url"] in seen:
                v.err(f"{p}.url", "is listed twice")
            seen.add(item["url"])
            if kinds[item["kind"]]["primary"]:
                primary = True
        if not primary:
            v.err("evidence", "needs at least one SEC filing, company IR page, customer release or government release")

    if not v.errors:
        copy_fields = [alert["headline"], alert["what_changed"], alert["why_now"], alert["already_moved"], alert["company"]]
        copy_fields += alert["risks"] + alert["invalidation"]
        for block in ("financing",):
            if alert[block].get("dilution_note"):
                copy_fields.append(alert[block]["dilution_note"])
        copy_fields += [e["label"] for e in evidence]
        patterns = [re.compile(p, re.IGNORECASE) for p in policy["forbidden_copy_patterns"]]
        for text in copy_fields:
            for pat in patterns:
                hit = pat.search(text)
                if hit:
                    v.err("copy", f"contains advice, return-multiple, holdings or chat wording ({hit.group(0)!r})")
                    break
    return v.errors
