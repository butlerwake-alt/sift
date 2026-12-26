#!/usr/bin/env python3
"""Enrich Follow the Money cards with real price returns, trade stories, leaderboard, and copy paper bots.

Paper only. Prices from Yahoo Finance public chart API (no keys). Does not place orders.
"""

from __future__ import annotations

import datetime as dt
import json
import math
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from zoneinfo import ZoneInfo
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
FM_PATH = DATA / "follow_money.json"
STORIES_PATH = DATA / "trade_stories.json"
BOTS_PATH = DATA / "follow_money_bots.json"
CACHE = Path(os.environ.get("FM_CACHE", "/workspace/sift_follow_money/cache")) / "prices"
UA = "SIFT research siftstrategy@gmail.com"

# Frozen paper-bot rules (do not retune after seeing results).
FORWARD_START = dt.date(2026, 11, 30)  # merge / first publish day for these bots
CAPITAL = 10_000.0
STOCK_FEE = 0.0005 * 1.5  # 0.075% per side — same 1.5× desk fee as new stock tests
MIN_TRADES_LEADERBOARD = 3
MIN_TRADES_COPY = 3
TRAILING_DAYS = 365
STORY_LOOKBACK_DAYS = 30
STORY_COUNT = 3
CHART_PAD_DAYS = 45

NFA = (
    "Past performance is not indicative of future results. "
    "Research and education only — not financial advice. "
    "Disclosures are delayed; SIFT places no orders."
)

BUY_ACTIONS = {"buy", "open-market buy", "new position", "added"}
SELL_ACTIONS = {"sell", "partial sell", "sold out", "trimmed"}
TRACK_SECTIONS = {"congress", "insiders", "funds"}


def log(msg: str) -> None:
    print("fm_performance: " + msg, flush=True)


class NotFound(RuntimeError):
    """Permanent miss (delisted / unknown symbol): do not retry."""


def http_json(url: str, tries: int = 4):
    last = None
    for attempt in range(tries):
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            last = e
            if e.code in (400, 404, 410):
                raise NotFound(f"HTTP {e.code}") from None
            # 429 / 5xx: exponential backoff 2, 4, 8 s
            time.sleep(2 * 2 ** attempt if e.code in (429, 500, 502, 503, 504) else 1.5)
        except Exception as e:
            last = e
            time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"fetch failed {url}: {last}")


def parse_date(value) -> dt.date | None:
    if value is None:
        return None
    s = str(value).strip()
    if not s or s in ("—", "-", "sample", "n/a", "N/A"):
        return None
    # Range like "2026-11-23 to 2026-11-24" → use the last day.
    if " to " in s:
        s = s.split(" to ")[-1].strip()
    for fmt in ("%Y-%m-%d", "%m/%d/%Y", "%Y/%m/%d"):
        try:
            return dt.datetime.strptime(s[:10] if fmt == "%Y-%m-%d" else s, fmt).date()
        except ValueError:
            continue
    m = re.match(r"^(\d{4}-\d{2}-\d{2})", s)
    if m:
        try:
            return dt.date.fromisoformat(m.group(1))
        except ValueError:
            return None
    return None


def is_equity_ticker(ticker: str) -> bool:
    t = (ticker or "").strip().upper()
    if not t or t in ("—", "-", "SAMPLE", "BTC", "ETH", "NONE", "N/A"):
        return False
    if len(t) > 8:
        return False
    return bool(re.match(r"^[A-Z][A-Z0-9.\-]{0,7}$", t))


def yahoo_symbol(ticker: str) -> str:
    return ticker.strip().upper().replace(".", "-")


def load_price_cache(sym: str) -> dict:
    CACHE.mkdir(parents=True, exist_ok=True)
    p = CACHE / f"{sym}.json"
    if p.is_file():
        try:
            return json.loads(p.read_text())
        except Exception:
            pass
    return {}


def save_price_cache(sym: str, obj: dict) -> None:
    CACHE.mkdir(parents=True, exist_ok=True)
    tmp = CACHE / f"{sym}.json.tmp"
    tmp.write_text(json.dumps(obj))
    tmp.replace(CACHE / f"{sym}.json")


MISSING_RETRY_DAYS = 7


def _et_now() -> dt.datetime:
    return dt.datetime.now(ZoneInfo("America/New_York"))


def last_completed_session(now: dt.datetime | None = None) -> dt.date:
    """Latest weekday whose regular session has closed (4:15 PM ET buffer). Holidays are not modeled:
    on a holiday this asks for a bar Yahoo never prints, which only costs one extra fetch per run."""
    now = now or _et_now()
    d = now.date()
    if d.weekday() >= 5 or (now.hour, now.minute) < (16, 15):
        d -= dt.timedelta(days=1)
    while d.weekday() >= 5:
        d -= dt.timedelta(days=1)
    return d


def fetch_closes(ticker: str, start: dt.date) -> dict[dt.date, float]:
    """Daily adjusted closes from Yahoo chart API. Cached under FM_CACHE/prices.
    Only completed sessions are stored: a still-forming bar is never recorded as a close."""
    sym = yahoo_symbol(ticker)
    cached = load_price_cache(sym)
    now_et = _et_now()
    if cached.get("missing"):
        # delisted / unknown on Yahoo (e.g. GEHCV): skip quietly, re-check weekly
        try:
            age = dt.datetime.now(dt.timezone.utc) - dt.datetime.fromisoformat(cached["retrieved_at"])
        except Exception:
            age = dt.timedelta(days=MISSING_RETRY_DAYS)
        if age < dt.timedelta(days=MISSING_RETRY_DAYS):
            return {}
    closes: dict[dt.date, float] = {}
    for d, px in (cached.get("closes") or {}).items():
        try:
            closes[dt.date.fromisoformat(d)] = float(px)
        except Exception:
            continue
    newest = max(closes) if closes else None
    want = last_completed_session(now_et)
    try:
        fresh = dt.datetime.now(dt.timezone.utc) - dt.datetime.fromisoformat(cached.get("retrieved_at")) < dt.timedelta(hours=1)
    except Exception:
        fresh = False
    # complete_through = last completed session when the cache was written; older caches may hold a
    # forming-bar price as a close, so anything after their mark is refetched
    ct = cached.get("complete_through")
    if ct:
        closes = {d: px for d, px in closes.items() if d.isoformat() <= ct}
        newest = max(closes) if closes else None
    stale = (ct or "") < want.isoformat() and (newest is None or newest < want or not ct)
    need = newest is None or min(closes) > start or (stale and not fresh)
    if need:
        period1 = int(dt.datetime.combine(start - dt.timedelta(days=5), dt.time()).timestamp())
        period2 = int(dt.datetime.now(dt.timezone.utc).timestamp())
        q = urllib.parse.urlencode({
            "period1": period1, "period2": period2, "interval": "1d",
            "includePrePost": "false", "events": "div,splits",
        })
        url = f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(sym)}?{q}"
        try:
            payload = http_json(url)
            result = (payload.get("chart") or {}).get("result") or []
            if not result:
                raise RuntimeError("empty chart")
            r0 = result[0]
            meta = r0.get("meta") or {}
            ts = r0.get("timestamp") or []
            adj = ((r0.get("indicators") or {}).get("adjclose") or [{}])[0].get("adjclose")
            quote = ((r0.get("indicators") or {}).get("quote") or [{}])[0]
            closes_list = adj if adj else (quote.get("close") or [])
            opens_list = quote.get("open") or []
            today = now_et.date()
            for i, t in enumerate(ts):
                day = dt.datetime.fromtimestamp(t, dt.timezone.utc).date()
                if day > want:
                    continue  # session still forming: never store an intraday price as a close
                c = closes_list[i] if i < len(closes_list) else None
                if (c is None or not math.isfinite(c)) and day == today == want:
                    # Yahoo often leaves today's daily close null for hours after the bell; use the
                    # official close from meta when it is stamped at/after the regular-session end
                    end = ((meta.get("currentTradingPeriod") or {}).get("regular") or {}).get("end") or 0
                    mt = meta.get("regularMarketTime") or 0
                    if mt and end and mt >= end - 60:
                        c = meta.get("regularMarketPrice")
                if c is None or not math.isfinite(c) or c <= 0:
                    continue
                closes[day] = float(c)
                # stash opens alongside for paper fills
            open_map = dict(cached.get("opens") or {})
            for i, t in enumerate(ts):
                day = dt.datetime.fromtimestamp(t, dt.timezone.utc).date()
                if day > want:
                    continue
                o = opens_list[i] if i < len(opens_list) else None
                if o is not None and math.isfinite(o) and o > 0:
                    open_map[day.isoformat()] = float(o)
            save_price_cache(sym, {
                "closes": {d.isoformat(): px for d, px in sorted(closes.items())},
                "opens": open_map,
                "retrieved_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
                "complete_through": want.isoformat(),
            })
        except NotFound as e:
            save_price_cache(sym, dict(cached, missing=True, missing_reason=str(e),
                                       retrieved_at=dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")))
            log(f"price {sym}: not on Yahoo ({e}); skipped (likely delisted), re-checked in {MISSING_RETRY_DAYS} days")
        except Exception as e:
            log(f"price {sym} failed: {e}")
    return {d: px for d, px in closes.items() if d >= start - dt.timedelta(days=7) and d <= want}


def load_opens(ticker: str) -> dict[dt.date, float]:
    sym = yahoo_symbol(ticker)
    cached = load_price_cache(sym)
    out = {}
    for d, px in (cached.get("opens") or {}).items():
        try:
            out[dt.date.fromisoformat(d)] = float(px)
        except Exception:
            continue
    return out


def first_on_or_after(series: dict[dt.date, float], day: dt.date) -> tuple[dt.date, float] | None:
    for d in sorted(series):
        if d >= day:
            return d, series[d]
    return None


def last_point(series: dict[dt.date, float]) -> tuple[dt.date, float] | None:
    if not series:
        return None
    d = max(series)
    return d, series[d]


def pct_change(entry: float, exit_: float) -> float | None:
    if entry is None or exit_ is None or entry <= 0:
        return None
    return (exit_ - entry) / entry


def action_kind(action: str) -> str:
    a = (action or "").lower().strip()
    if a in BUY_ACTIONS or a.startswith("buy"):
        return "buy"
    if a in SELL_ACTIONS or "sell" in a or a.startswith("trim"):
        return "sell"
    return "other"


def short_name(who: str) -> str:
    s = re.sub(r"^(Rep\.|Sen\.|Mr\.|Mrs\.|Ms\.|Dr\.)\s+", "", (who or "").strip())
    s = re.split(r",|\(|·", s)[0].strip()
    # Drop trailing role crumbs like "CFO Schmid..."
    parts = s.split()
    if len(parts) >= 2 and parts[0].isupper() and parts[0] != parts[0].title():
        # "SCHUETZ ARTHUR..." style → title case first two
        return " ".join(p.title() for p in parts[:2])
    return " ".join(parts[:3]) if parts else "Unknown"


def initials(name: str) -> str:
    parts = [p for p in re.split(r"\s+", short_name(name)) if p and p[0].isalnum()]
    if not parts:
        return "?"
    if len(parts) == 1:
        return parts[0][:2].upper()
    return (parts[0][0] + parts[-1][0]).upper()


def trader_slug(entity: str, section: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", (entity or "").lower()).strip("-")
    return f"{section}-{base}"[:80]


def fmt_day(d: dt.date) -> str:
    return d.strftime("%b %-d")


def approx_pct(x: float) -> str:
    """Human result figure: whole % when |x|>=0.1, else one decimal; leading ~ for rounded."""
    if x is None or not math.isfinite(x):
        return "n/a"
    pct = abs(x) * 100
    if pct >= 10:
        n = round(pct)
        return f"~{n}%"
    if pct >= 1:
        n = round(pct)
        return f"~{n}%"
    return f"{pct:.1f}%"


def result_line(kind: str, ret: float, trade_date: dt.date, action_label: str) -> str:
    when = fmt_day(trade_date)
    if ret is None:
        return "Price history unavailable for this ticker"
    direction = "Up" if ret > 0.0005 else "Down" if ret < -0.0005 else "Flat"
    mag = approx_pct(ret)
    if kind == "sell":
        noun = "sale" if "partial" not in action_label else "partial sale"
        if direction == "Flat":
            return f"Flat since their {when} {noun}"
        return f"{direction} {mag} since their {when} {noun}"
    noun = "buy" if kind == "buy" else "trade"
    if direction == "Flat":
        return f"Flat since their {when} {noun}"
    return f"{direction} {mag} since their {when} {noun}"


def copy_line(ret: float | None, public_date: dt.date | None) -> str:
    if public_date is None:
        return "Disclosure date missing — copy return not computed"
    if ret is None:
        return f"If you copied on disclosure ({fmt_day(public_date)}): price unavailable"
    sign = "+" if ret > 0.0005 else "−" if ret < -0.0005 else ""
    pct = abs(ret) * 100
    body = f"{sign}{pct:.1f}%" if pct < 10 else f"{sign}{pct:.0f}%"
    return f"If you copied on disclosure ({fmt_day(public_date)}): {body}"


def win_score(kind: str, stock_return: float | None) -> float | None:
    """Positive = good call. Buys win when stock rises; sells win (loss avoided) when stock falls."""
    if stock_return is None or not math.isfinite(stock_return):
        return None
    if kind == "buy":
        return stock_return
    if kind == "sell":
        return -stock_return
    return None


def enrich_card(card: dict, section_id: str, price_map: dict[str, dict[dt.date, float]]) -> dict:
    tickers = [t for t in (card.get("tickers") or []) if is_equity_ticker(t)]
    ticker = tickers[0] if tickers else (card.get("what") if is_equity_ticker(card.get("what", "")) else "")
    kind = action_kind(card.get("action", ""))
    trade_d = parse_date(card.get("trade_date"))
    public_d = parse_date(card.get("public_date"))
    perf = {
        "ticker": ticker or None,
        "action_kind": kind,
        "price_missing": True,
        "return_from_trade": None,
        "return_from_disclosure": None,
        "days_since_trade": None,
        "days_since_disclosure": None,
        "trade_close": None,
        "trade_close_date": None,
        "disclosure_close": None,
        "disclosure_close_date": None,
        "latest_close": None,
        "latest_close_date": None,
        "win_score_trade": None,
        "win_score_disclosure": None,
        "note": "",
    }
    if section_id not in TRACK_SECTIONS or kind == "other" or not ticker:
        perf["note"] = "Not scored (non-trade row, crypto, or missing ticker)."
        card["performance"] = perf
        return card
    if trade_d is None or public_d is None:
        perf["note"] = "Missing trade or disclosure date."
        card["performance"] = perf
        return card
    # Guard against obvious parse errors (e.g. Form 4 year typo decades back).
    if trade_d.year < public_d.year - 1:
        perf["note"] = "Trade date looks inconsistent with filing date; not scored."
        card["performance"] = perf
        return card
    closes = price_map.get(yahoo_symbol(ticker)) or {}
    if not closes:
        perf["note"] = "No public daily prices found for this ticker."
        card["performance"] = perf
        return card
    t_pt = first_on_or_after(closes, trade_d)
    d_pt = first_on_or_after(closes, public_d)
    latest = last_point(closes)
    if not latest:
        perf["note"] = "No public daily prices found for this ticker."
        card["performance"] = perf
        return card
    latest_d, latest_px = latest
    perf["latest_close"] = round(latest_px, 4)
    perf["latest_close_date"] = latest_d.isoformat()
    if t_pt:
        perf["trade_close_date"], perf["trade_close"] = t_pt[0].isoformat(), round(t_pt[1], 4)
        perf["return_from_trade"] = pct_change(t_pt[1], latest_px)
        perf["days_since_trade"] = (latest_d - t_pt[0]).days
        perf["win_score_trade"] = win_score(kind, perf["return_from_trade"])
    else:
        perf["note"] = (perf["note"] + " No close on/after trade date.").strip()
    if d_pt:
        perf["disclosure_close_date"], perf["disclosure_close"] = d_pt[0].isoformat(), round(d_pt[1], 4)
        perf["return_from_disclosure"] = pct_change(d_pt[1], latest_px)
        perf["days_since_disclosure"] = (latest_d - d_pt[0]).days
        perf["win_score_disclosure"] = win_score(kind, perf["return_from_disclosure"])
    else:
        perf["note"] = (perf["note"] + " No close on/after disclosure date.").strip()
    if t_pt or d_pt:
        perf["price_missing"] = False
        lag = max(0, (public_d - trade_d).days)
        perf["disclosure_lag_days"] = lag
        if not perf["note"]:
            if lag == 0:
                perf["note"] = "Filed the same day as the trade."
            else:
                perf["note"] = f"Filed {lag} day{'s' if lag != 1 else ''} after the trade."
    card["performance"] = perf
    return card


def chart_payload(closes: dict[dt.date, float], trade_d: dt.date, trade_px: float | None,
                  latest_px: float, direction: str) -> dict:
    start = trade_d - dt.timedelta(days=CHART_PAD_DAYS)
    pts = [{"d": d.isoformat(), "c": round(px, 4)} for d, px in sorted(closes.items()) if d >= start]
    # Downsample long series for the JSON/UI.
    if len(pts) > 90:
        step = max(1, len(pts) // 80)
        keep = pts[::step]
        if keep[-1] != pts[-1]:
            keep.append(pts[-1])
        pts = keep
    return {
        "points": pts,
        "trade_date": trade_d.isoformat(),
        "trade_price": None if trade_px is None else round(trade_px, 4),
        "latest_price": round(latest_px, 4),
        "direction": direction,
    }


def build_stories(doc: dict, price_map: dict) -> dict:
    today = dt.date.today()
    cutoff = today - dt.timedelta(days=STORY_LOOKBACK_DAYS)
    candidates = []
    for section in doc.get("sections", []):
        sid = section["id"]
        if sid not in ("congress", "insiders"):
            continue
        for card in section.get("cards") or []:
            perf = card.get("performance") or {}
            if perf.get("price_missing"):
                continue
            kind = perf.get("action_kind")
            if kind not in ("buy", "sell"):
                continue
            public_d = parse_date(card.get("public_date"))
            trade_d = parse_date(card.get("trade_date"))
            if not public_d or not trade_d or public_d < cutoff:
                continue
            score = perf.get("win_score_disclosure")
            if score is None:
                score = perf.get("win_score_trade")
            if score is None:
                continue
            stock_ret = perf.get("return_from_trade")
            if stock_ret is None:
                continue
            ticker = perf.get("ticker") or card.get("what")
            closes = price_map.get(yahoo_symbol(ticker)) or {}
            direction = "up" if stock_ret > 0.0005 else "down" if stock_ret < -0.0005 else "flat"
            who = card.get("who") or card.get("entity") or "Unknown"
            # Person key: insiders/congress use the reporting person (`who`);
            # funds stay grouped by manager entity.
            person_key = who if sid in ("congress", "insiders") else (card.get("entity") or who)
            action = card.get("action") or kind
            headline_verb = {
                "buy": "bought", "open-market buy": "bought",
                "sell": "sold", "partial sell": "sold",
            }.get(action, "traded")
            if kind == "sell" and "partial" in action:
                headline_verb = "sold"
            name = short_name(who)
            story = {
                "id": f"story-{card['id']}",
                "card_id": card["id"],
                "section": sid,
                "headline": f"{name} {headline_verb} ${ticker} on {fmt_day(trade_d)}",
                "who": who,
                "who_short": name,
                "entity": card.get("entity") or who,
                "initials": initials(name),
                "ticker": ticker,
                "action": action,
                "action_kind": kind,
                "trade_date": trade_d.isoformat(),
                "public_date": public_d.isoformat(),
                "result_line": result_line(kind, stock_ret, trade_d, action),
                "copy_line": copy_line(perf.get("return_from_disclosure"), public_d),
                "return_from_trade": perf.get("return_from_trade"),
                "return_from_disclosure": perf.get("return_from_disclosure"),
                "win_score": score,
                "days_since_trade": perf.get("days_since_trade"),
                "days_since_disclosure": perf.get("days_since_disclosure"),
                "disclosure_lag_days": perf.get("disclosure_lag_days"),
                "chart": chart_payload(closes, trade_d, perf.get("trade_close"),
                                       perf.get("latest_close") or 0, direction),
                "trader_id": trader_slug(person_key, sid),
                "source_url": card.get("source_url") or "",
            }
            candidates.append(story)
    # Biggest real wins / losses avoided = highest win_score.
    candidates.sort(key=lambda s: (s["win_score"], abs(s.get("return_from_trade") or 0)), reverse=True)
    # One story per trader so the top strip isn't three prints from the same person.
    picked, seen = [], set()
    for s in candidates:
        if s["trader_id"] in seen:
            continue
        seen.add(s["trader_id"])
        picked.append(s)
        if len(picked) >= STORY_COUNT:
            break
    return {
        "schema": 1,
        "as_of": dt.datetime.now(dt.timezone.utc).astimezone().isoformat(timespec="seconds"),
        "window_days": STORY_LOOKBACK_DAYS,
        "disclaimer": NFA,
        "stories": picked,
    }


def build_leaderboard(doc: dict) -> dict:
    buckets: dict[str, dict] = {}
    for section in doc.get("sections", []):
        sid = section["id"]
        if sid not in TRACK_SECTIONS:
            continue
        for card in section.get("cards") or []:
            perf = card.get("performance") or {}
            if perf.get("price_missing"):
                continue
            kind = perf.get("action_kind")
            if kind not in ("buy", "sell"):
                continue
            score = perf.get("win_score_disclosure")
            if score is None:
                score = perf.get("win_score_trade")
            if score is None:
                continue
            who = card.get("who") or card.get("entity") or "Unknown"
            person_key = who if sid in ("congress", "insiders") else (card.get("entity") or who)
            key = trader_slug(person_key, sid)
            b = buckets.setdefault(key, {
                "id": key, "entity": person_key, "who": who,
                "section": sid, "initials": initials(short_name(person_key)),
                "scores": [], "buy_scores": [], "sell_scores": [],
                "trade_count": 0, "priced_count": 0, "missing_price_count": 0,
                "trades": [],
            })
            b["trade_count"] += 1
            b["priced_count"] += 1
            b["scores"].append(score)
            if kind == "buy":
                b["buy_scores"].append(score)
            else:
                b["sell_scores"].append(score)
            b["trades"].append({
                "card_id": card["id"],
                "ticker": perf.get("ticker") or card.get("what"),
                "action": card.get("action"),
                "trade_date": card.get("trade_date"),
                "public_date": card.get("public_date"),
                "return_from_trade": perf.get("return_from_trade"),
                "return_from_disclosure": perf.get("return_from_disclosure"),
                "days_since_trade": perf.get("days_since_trade"),
                "days_since_disclosure": perf.get("days_since_disclosure"),
                "win_score": score,
                "price_missing": False,
                "source_url": card.get("source_url") or "",
            })
        # Count missing-price trades for honesty on the person page.
        for card in section.get("cards") or []:
            perf = card.get("performance") or {}
            if not perf.get("price_missing"):
                continue
            if action_kind(card.get("action", "")) not in ("buy", "sell"):
                continue
            who = card.get("who") or card.get("entity") or "Unknown"
            person_key = who if sid in ("congress", "insiders") else (card.get("entity") or who)
            key = trader_slug(person_key, sid)
            if key not in buckets:
                continue
            buckets[key]["missing_price_count"] += 1
            buckets[key]["trade_count"] += 1

    rows = []
    for b in buckets.values():
        n = len(b["scores"])
        if n < MIN_TRADES_LEADERBOARD:
            b["eligible"] = False
            b["avg_return"] = None
            b["win_rate"] = None
        else:
            b["eligible"] = True
            b["avg_return"] = sum(b["scores"]) / n
            b["win_rate"] = sum(1 for s in b["scores"] if s > 0) / n
        b["n_scored"] = n
        # Drop bulky score lists from public JSON.
        public = {k: v for k, v in b.items() if k not in ("scores", "buy_scores", "sell_scores")}
        rows.append(public)

    eligible = [r for r in rows if r.get("eligible")]
    eligible.sort(key=lambda r: (r["avg_return"], r["win_rate"], r["n_scored"]), reverse=True)
    rest = [r for r in rows if not r.get("eligible")]
    rest.sort(key=lambda r: (r.get("n_scored") or 0, r.get("entity") or ""), reverse=True)

    top_cards = []
    for rank, r in enumerate(eligible[:5], 1):
        top_cards.append({
            "rank": rank,
            "id": r["id"],
            "entity": r["entity"],
            "who": r["who"],
            "section": r["section"],
            "initials": r["initials"],
            "avg_return": r["avg_return"],
            "win_rate": r["win_rate"],
            "n_scored": r["n_scored"],
            "trade_count": r["trade_count"],
            "missing_price_count": r["missing_price_count"],
        })

    return {
        "min_trades": MIN_TRADES_LEADERBOARD,
        "metric": "Average win-score from disclosure close to latest close "
                  "(buys: stock return; sells: loss avoided = −stock return).",
        "top": top_cards,
        "traders": eligible + rest,
    }


FRESH_BUY_MAX_DAYS = 5
FAST_FILER_MAX_LAG = 7
CLUSTER_WINDOW_DAYS = 7


def card_ticker(card: dict) -> str:
    perf = card.get("performance") or {}
    ticker = (perf.get("ticker") or "").strip().upper()
    if is_equity_ticker(ticker):
        return ticker
    for t in card.get("tickers") or []:
        if is_equity_ticker(t):
            return str(t).strip().upper()
    what = str(card.get("what") or "").strip().upper()
    return what if is_equity_ticker(what) else ""


def insider_key(card: dict) -> str:
    return re.sub(r"\s+", " ", (card.get("who") or card.get("entity") or "").strip().lower())


def dates_consistent(card: dict) -> bool:
    trade_d = parse_date(card.get("trade_date"))
    public_d = parse_date(card.get("public_date"))
    if not trade_d or not public_d:
        return False
    if trade_d > public_d:
        return False
    if trade_d.year < public_d.year - 1:
        return False
    return True


def annotate_buy_signals(doc: dict, leaderboard: dict | None = None) -> dict:
    """Stamp freshness, fast-filer, cluster, and leaderboard stats onto open-market buy cards."""
    board = leaderboard if leaderboard is not None else ((doc.get("performance") or {}).get("leaderboard") or {})
    by_id = {row.get("id"): row for row in (board.get("traders") or []) if row.get("id")}
    insider_buys: list[tuple[dict, str, dt.date, str]] = []

    for section in doc.get("sections", []):
        sid = section.get("id") or ""
        for card in section.get("cards") or []:
            perf = card.get("performance") or {}
            kind = perf.get("action_kind") or action_kind(card.get("action", ""))
            days = perf.get("days_since_disclosure")
            lag = perf.get("disclosure_lag_days")
            is_buy = kind == "buy"
            consistent = dates_consistent(card)
            card["is_fresh_buy"] = bool(is_buy and consistent and days is not None and days <= FRESH_BUY_MAX_DAYS)
            card["is_fast_filer"] = bool(is_buy and consistent and lag is not None and lag <= FAST_FILER_MAX_LAG)
            card["is_cluster_buy"] = False
            card["cluster_count"] = 0
            card.pop("leaderboard_stats", None)
            if not is_buy:
                continue
            who = card.get("who") or card.get("entity") or "Unknown"
            person_key = who if sid in ("congress", "insiders") else (card.get("entity") or who)
            row = by_id.get(trader_slug(person_key, sid))
            if row:
                card["leaderboard_stats"] = {
                    "avg_return": row.get("avg_return"),
                    "win_rate": row.get("win_rate"),
                    "trade_count": row.get("trade_count"),
                    "n_scored": row.get("n_scored"),
                    "eligible": bool(row.get("eligible")),
                }
            ticker = card_ticker(card)
            trade_d = parse_date(card.get("trade_date"))
            if sid == "insiders" and ticker and trade_d and insider_key(card):
                insider_buys.append((card, ticker, trade_d, insider_key(card)))
            elif sid == "insiders":
                card["cluster_count"] = 1

    for card, ticker, trade_d, who in insider_buys:
        peers = {
            other_who
            for _, other_ticker, other_d, other_who in insider_buys
            if other_ticker == ticker and abs((other_d - trade_d).days) <= CLUSTER_WINDOW_DAYS
        }
        count = len(peers) if peers else 1
        card["cluster_count"] = count
        card["is_cluster_buy"] = count >= 2
    return doc


def _bot_meta(bot_id: str, name: str, rules: list[str], why: str) -> dict:
    return {
        "id": bot_id,
        "name": name,
        "display_name": name,
        "category": "Stock Strategy",
        "family": "Stock Strategy",
        "experiment_label": f"Paper Trail copy bot, forward from {FORWARD_START.isoformat()}",
        "source": "data/follow_money.json disclosures + Yahoo daily prices",
        "why": why,
        "why_fail": "Disclosure lag, amount ranges, and sparse filers can make copy returns differ sharply from the original trade.",
        "rules": rules,
        "badge": "Paper Trail",
        "viral_prompt_check": False,
        "viral_claim_check": False,
        "forward_start": FORWARD_START.isoformat(),
        "capital": CAPITAL,
        "desk_dd_limit": 0.10,
        "benchmark_key": "benchmark_spy",
        "paper_only": True,
        "disclaimer": NFA,
    }


def simulate_copy_bot(
    bot_id: str,
    name: str,
    why: str,
    rules: list[str],
    signals: list[dict],
    spy_closes: dict[dt.date, float],
    spy_opens: dict[dt.date, float],
    price_opens: dict[str, dict[dt.date, float]],
    price_closes: dict[str, dict[dt.date, float]],
) -> dict:
    """Equal-weight next-open fills on disclosure for frozen copy rules. Paper only."""
    meta = _bot_meta(bot_id, name, rules, why)
    cash = CAPITAL
    positions: dict[str, dict] = {}  # ticker -> {shares, cost}
    equity_rows = []
    fills = []
    # Schedule: disclosure day → fill at next session open strictly after public_date.
    pending = []
    for sig in signals:
        pub = parse_date(sig["public_date"])
        if not pub or pub < FORWARD_START:
            continue
        pending.append(sig)

    # Trading calendar from SPY opens.
    sessions = sorted(spy_opens)
    if not sessions:
        sessions = sorted(spy_closes)

    def next_open_after(day: dt.date) -> dt.date | None:
        for s in sessions:
            if s > day:
                return s
        return None

    # Build fill schedule date -> list of signals
    schedule: dict[dt.date, list] = defaultdict(list)
    for sig in pending:
        pub = parse_date(sig["public_date"])
        fill_day = next_open_after(pub)
        if fill_day:
            schedule[fill_day].append(sig)

    mark_days = [d for d in sorted(spy_closes) if d >= FORWARD_START]
    if not mark_days and spy_closes:
        mark_days = [max(spy_closes)]

    for day in mark_days:
        # Execute pending fills this open.
        for sig in schedule.get(day, []):
            ticker = sig["ticker"]
            opens = price_opens.get(yahoo_symbol(ticker)) or {}
            px = opens.get(day)
            if px is None:
                # Fall back to that day's close if open missing.
                closes = price_closes.get(yahoo_symbol(ticker)) or {}
                px = closes.get(day)
            if px is None or px <= 0 or cash <= 1:
                continue
            # Equal slice: target ~1/5 of current equity into this name if new, else skip duplicate.
            if ticker in positions:
                continue
            equity_now = cash + sum(
                positions[t]["shares"] * ((price_closes.get(yahoo_symbol(t)) or {}).get(day)
                                          or positions[t]["cost"])
                for t in positions
            )
            target = equity_now / 5.0
            spend = min(cash * 0.99, target)
            if spend < 50:
                continue
            fee = spend * STOCK_FEE
            qty = (spend - fee) / px
            if qty <= 0:
                continue
            cash -= spend
            positions[ticker] = {"shares": qty, "cost": px, "opened": day.isoformat(),
                                 "source": sig.get("who"), "card_id": sig.get("card_id")}
            fills.append({
                "timestamp": day.isoformat(),
                "side": "buy",
                "symbol": ticker,
                "price": round(px, 4),
                "qty": round(qty, 6),
                "fees": round(fee, 4),
                "pnl": 0,
                "reason": f"copy disclosure {sig.get('public_date')} ({sig.get('who')})",
            })

        # Mark equity at close.
        eq = cash
        for t, pos in positions.items():
            closes = price_closes.get(yahoo_symbol(t)) or {}
            px = closes.get(day)
            if px is None:
                # last known
                earlier = [c for c in closes if c <= day]
                px = closes[max(earlier)] if earlier else pos["cost"]
            eq += pos["shares"] * px
        equity_rows.append({"date": day.isoformat(), "equity": round(eq, 2)})

    latest_eq = equity_rows[-1]["equity"] if equity_rows else CAPITAL
    ret = (latest_eq / CAPITAL) - 1.0

    # SPY benchmark: buy at first open on/after FORWARD_START with same fee.
    spy_eq = CAPITAL
    spy_shares = 0.0
    spy_curve = []
    first_fill = next_open_after(FORWARD_START - dt.timedelta(days=1))
    if first_fill and first_fill in spy_opens:
        px = spy_opens[first_fill]
        fee = CAPITAL * STOCK_FEE
        spy_shares = (CAPITAL - fee) / px
        spy_eq = spy_shares * spy_closes.get(first_fill, px)
    for day in mark_days:
        if spy_shares > 0 and day in spy_closes:
            spy_eq = spy_shares * spy_closes[day]
        spy_curve.append({"date": day.isoformat(), "equity": round(spy_eq, 2)})
    spy_ret = (spy_eq / CAPITAL) - 1.0 if spy_shares else 0.0

    # Max drawdown on forward equity.
    peak, max_dd = CAPITAL, 0.0
    for row in equity_rows:
        peak = max(peak, row["equity"])
        dd = (row["equity"] / peak) - 1.0
        max_dd = min(max_dd, dd)

    as_of = equity_rows[-1]["date"] if equity_rows else FORWARD_START.isoformat()
    exposure = 0.0 if latest_eq <= 0 else max(0.0, 1.0 - cash / latest_eq)
    status = "In cash" if exposure < 0.005 else ("Live" if fills else "Awaiting first mark")

    out = dict(meta)
    out.update({
        "as_of": as_of,
        "days_running": max(0, (parse_date(as_of) - FORWARD_START).days) if parse_date(as_of) else 0,
        "equity": round(latest_eq, 2),
        "return": ret,
        "benchmark_equity": round(spy_eq, 2),
        "benchmark_return": spy_ret,
        "beat_benchmark": ret > spy_ret,
        "max_drawdown": max_dd,
        "over_10pct_dd": abs(max_dd) > 0.10 + 1e-9,
        "forward_trades": len(fills),
        "exposure": round(exposure, 4),
        "status": status,
        "last_signal": "cash" if exposure < 0.005 else "holding copies",
        "latest_decision": {
            "holding": sorted(positions.keys()) or ["CASH"],
            "cash": round(cash, 2),
            "positions": {t: {"shares": round(p["shares"], 6), "opened": p["opened"],
                              "source": p.get("source")} for t, p in positions.items()},
            "note": "Next-day open fills after disclosure; 0.075% fee/side; SPY buy-and-hold benchmark.",
        },
        "last_data_update": as_of,
        "data_failure": None,
        "fills": fills[-12:],
        "equity_curve": [{"date": r["date"], "equity": r["equity"]} for r in equity_rows],
        "benchmark_curve": spy_curve,
    })
    return out


def collect_copy_signals(doc: dict, rank_metric: str = "avg") -> tuple[list[dict], list[dict]]:
    """Build disclosure buy signals for top congress traders and top insider buyers."""
    # Score traders from already-enriched performance.
    by_section: dict[str, dict[str, dict]] = {"congress": {}, "insiders": {}}
    for section in doc.get("sections", []):
        sid = section["id"]
        if sid not in by_section:
            continue
        for card in section.get("cards") or []:
            perf = card.get("performance") or {}
            kind = perf.get("action_kind")
            if kind != "buy" or perf.get("price_missing"):
                continue
            score = perf.get("win_score_disclosure")
            if score is None:
                continue
            who = card.get("who") or card.get("entity")
            person_key = who if sid in ("congress", "insiders") else (card.get("entity") or who)
            key = trader_slug(person_key, sid)
            b = by_section[sid].setdefault(key, {"entity": person_key, "who": who, "scores": [], "buys": []})
            b["scores"].append(score)
            b["buys"].append({
                "ticker": perf.get("ticker") or card.get("what"),
                "public_date": card.get("public_date"),
                "trade_date": card.get("trade_date"),
                "who": who,
                "card_id": card["id"],
            })

    def top_keys(bucket: dict, n: int = 5) -> set[str]:
        ranked = []
        for k, b in bucket.items():
            if len(b["scores"]) < MIN_TRADES_COPY:
                continue
            avg = sum(b["scores"]) / len(b["scores"])
            wr = sum(1 for s in b["scores"] if s > 0) / len(b["scores"])
            ranked.append((k, avg, wr, len(b["scores"])))
        if rank_metric == "win_rate":
            ranked.sort(key=lambda x: (x[2], x[1], x[3]), reverse=True)
        else:
            ranked.sort(key=lambda x: (x[1], x[2], x[3]), reverse=True)
        return {k for k, *_ in ranked[:n]}

    congress_top = top_keys(by_section["congress"], 5)
    insider_top = top_keys(by_section["insiders"], 5)

    congress_sigs, insider_sigs = [], []
    for k in congress_top:
        congress_sigs.extend(by_section["congress"][k]["buys"])
    for k in insider_top:
        insider_sigs.extend(by_section["insiders"][k]["buys"])
    return congress_sigs, insider_sigs


def build_bots(doc: dict, price_map: dict) -> dict:
    congress_sigs, insider_sigs = collect_copy_signals(doc)
    # Ensure SPY + signal tickers have opens cached (fetch_closes writes opens).
    tickers = {"SPY"}
    for sig in congress_sigs + insider_sigs:
        if sig.get("ticker"):
            tickers.add(yahoo_symbol(sig["ticker"]))
    start = FORWARD_START - dt.timedelta(days=40)
    for t in sorted(tickers):
        if yahoo_symbol(t) not in price_map or not price_map[yahoo_symbol(t)]:
            price_map[yahoo_symbol(t)] = fetch_closes(t, start)
        else:
            # Refresh opens into cache if needed.
            if not load_opens(t):
                fetch_closes(t, start)

    price_opens = {sym: load_opens(sym) for sym in price_map}
    spy_closes = price_map.get("SPY") or fetch_closes("SPY", start)
    spy_opens = load_opens("SPY")

    bot1 = simulate_copy_bot(
        "FM-COPY-1",
        "Copy Top 5 Congress (trailing return)",
        "Paper-copies open-market House buys from the five members with the best average disclosure-to-date win-score (min 3 scored buys).",
        [
            "Universe: U.S. House PTR buy rows in data/follow_money.json with priced tickers.",
            f"Rank members by average disclosure-close → latest-close return; require ≥{MIN_TRADES_COPY} scored buys.",
            "Take the top 5. When one of them discloses a buy on or after the forward start, buy that ticker.",
            "Fill at the next regular-session open after the public filing date (never the trade date).",
            f"Equal-weight up to 5 names (~1/5 of book each). Cost {STOCK_FEE*100:.3f}% per side.",
            f"$10,000 paper book from {FORWARD_START.isoformat()}. SPY buy-and-hold benchmark with the same fee.",
            "Paper only — no broker keys, no live orders.",
        ],
        congress_sigs, spy_closes, spy_opens, price_opens, price_map,
    )
    bot2 = simulate_copy_bot(
        "FM-COPY-2",
        "Copy Top 5 Insiders (trailing win rate)",
        "Paper-copies Form 4 code-P buys from the five insiders/funds with the best disclosure-to-date win rate (min 3 scored buys).",
        [
            "Universe: SEC Form 4 open-market buys (code P) in data/follow_money.json with priced tickers.",
            f"Rank reporting owners by win rate of disclosure-close → latest-close returns; require ≥{MIN_TRADES_COPY} scored buys.",
            "Take the top 5. When one of them discloses a buy on or after the forward start, buy that ticker.",
            "Fill at the next regular-session open after the public filing date (never the trade date).",
            f"Equal-weight up to 5 names (~1/5 of book each). Cost {STOCK_FEE*100:.3f}% per side.",
            f"$10,000 paper book from {FORWARD_START.isoformat()}. SPY buy-and-hold benchmark with the same fee.",
            "Paper only — no broker keys, no live orders.",
        ],
        insider_sigs, spy_closes, spy_opens, price_opens, price_map,
    )
    return {
        "schema": 1,
        "as_of": dt.datetime.now(dt.timezone.utc).astimezone().isoformat(timespec="seconds"),
        "forward_start": FORWARD_START.isoformat(),
        "disclaimer": NFA,
        "bots": [bot1, bot2],
    }


def gather_tickers(doc: dict) -> set[str]:
    out = set()
    for section in doc.get("sections", []):
        if section["id"] not in TRACK_SECTIONS:
            continue
        for card in section.get("cards") or []:
            for t in card.get("tickers") or []:
                if is_equity_ticker(t):
                    out.add(yahoo_symbol(t))
            if is_equity_ticker(card.get("what", "")):
                out.add(yahoo_symbol(card["what"]))
    out.add("SPY")
    return out


def earliest_date(doc: dict) -> dt.date:
    """Oldest trade/public date worth pricing. Ignore absurd parse errors (e.g. wrong century)."""
    today = dt.date.today()
    floor = today - dt.timedelta(days=800)  # ~2.2 years is enough for trailing rankings
    days = []
    for section in doc.get("sections", []):
        for card in section.get("cards") or []:
            trade_d = parse_date(card.get("trade_date"))
            public_d = parse_date(card.get("public_date"))
            for d in (trade_d, public_d):
                if d and d >= floor:
                    days.append(d)
            # If trade year is wildly before filing, ignore the trade date.
            if trade_d and public_d and trade_d.year < public_d.year - 1:
                continue
    return min(days) if days else today - dt.timedelta(days=120)


def enrich(doc: dict) -> tuple[dict, dict, dict]:
    tickers = gather_tickers(doc)
    start = earliest_date(doc) - dt.timedelta(days=CHART_PAD_DAYS + 5)
    log(f"fetching prices for {len(tickers)} tickers from {start}")
    price_map: dict[str, dict[dt.date, float]] = {}
    for i, t in enumerate(sorted(tickers)):
        price_map[t] = fetch_closes(t, start)
        if (i + 1) % 20 == 0:
            log(f"  {i+1}/{len(tickers)}")
        time.sleep(0.05)

    for section in doc.get("sections", []):
        sid = section["id"]
        section["cards"] = [enrich_card(c, sid, price_map) for c in section.get("cards") or []]

    leaderboard = build_leaderboard(doc)
    annotate_buy_signals(doc, leaderboard)
    doc["performance"] = {
        "as_of": dt.datetime.now(dt.timezone.utc).astimezone().isoformat(timespec="seconds"),
        "price_source": "Yahoo Finance public daily chart API (adjusted close)",
        "method": "Return from first close on/after the trade date, and separately from the first close "
                  "on/after the public disclosure date, to the latest close. "
                  "Sells use the same stock path for display; win-score for ranking is −stock return (loss avoided).",
        "disclaimer": NFA,
        "leaderboard": leaderboard,
    }
    stories = build_stories(doc, price_map)
    bots = build_bots(doc, price_map)
    return doc, stories, bots


def write_json(path: Path, obj: dict) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, separators=(",", ":")) + "\n")
    tmp.replace(path)


def main(argv: list[str] | None = None) -> int:
    argv = list(argv or [])
    if not FM_PATH.is_file():
        print("missing data/follow_money.json", flush=True)
        return 1
    doc = json.loads(FM_PATH.read_text())
    doc, stories, bots = enrich(doc)
    write_json(FM_PATH, doc)
    write_json(STORIES_PATH, stories)
    write_json(BOTS_PATH, bots)
    n_perf = sum(
        1 for s in doc["sections"] for c in s.get("cards") or []
        if c.get("performance") and not c["performance"].get("price_missing")
    )
    print(
        f"OK enriched follow_money.json ({n_perf} priced trades); "
        f"stories={len(stories.get('stories') or [])}; "
        f"bots={len(bots.get('bots') or [])}",
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
