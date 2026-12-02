#!/usr/bin/env python3
"""Follow the Money outcome scoring: "Which disclosed trades paid off?"

Reads data/follow_money.json (disclosures) and public daily closes, then writes:

  data/disclosure_outcomes.json  one row per underlying event, scored over 5/20/60 trading sessions
  data/home_feed.json            the newest filings, for the homepage "What changed today?" section
  data/share_links.json          stable deep links for the top story and the bot replay

Paper and research only. No orders, no keys. Conventions (also printed on the site):

* Prices are Yahoo Finance daily adjusted closes (splits and dividends adjusted).
* "Reported trade" entry = close of the first session on or after the reported trade date
  (for 13F rows: the quarter-end date, because 13F filings do not give trade dates).
* "If you copied" entry = close of the first session strictly AFTER the earliest public filing
  date. Filing times are not recorded, so the filing day itself is never assumed tradable.
* A window of N sessions exits N sessions after the entry session, on that session's close.
* Hypothetical copy returns subtract the desk's assumed 0.075% per side (1.5x desk fee/slippage).
  Price changes after the reported trade are gross price moves with no fees.
* A sale is scored as the price change after the sale (a decline is "good timing"). That is a price
  move, never realized profit. Realized profit needs verified cost basis and proceeds (see
  verified_exits), and no current record qualifies.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import re
import sys
from bisect import bisect_left, bisect_right
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
FM_PATH = DATA / "follow_money.json"
OUTCOMES_PATH = DATA / "disclosure_outcomes.json"
HOME_FEED_PATH = DATA / "home_feed.json"
SHARE_PATH = DATA / "share_links.json"

SCHEMA = 1
WINDOWS = (5, 20, 60)
DEFAULT_WINDOW = 20
FEE_PER_SIDE = 0.00075
PRICE_SOURCE = "Yahoo Finance public daily chart API (adjusted close)"
MAX_ENTRY_GAP_DAYS = 5
PRICE_MISMATCH = 0.25
FEATURE_MAX_AGE_DAYS = 120
ARCHIVE_LIMIT = 700
HISTORY_PAD_SESSIONS = 12
FEED_SIZE = 8
SESSION_CLOSE_ET = (16, 15)

TRACK_SECTIONS = ("congress", "insiders", "funds")
BUY_ACTIONS = {"buy", "open-market buy", "new position", "added"}
SELL_ACTIONS = {"sell", "partial sell", "sold out", "trimmed"}
POSITION_CHANGE_LABELS = {
    "new position": "New position",
    "added": "Added to position",
    "trimmed": "Trimmed position",
    "sold out": "Sold out of position",
}
TRADE_LABELS = {
    "buy": "Buy",
    "open-market buy": "Open-market buy",
    "sell": "Sale",
    "partial sell": "Partial sale",
}

CONVENTIONS = {
    "price": "Daily adjusted closes (splits and dividends adjusted) from Yahoo Finance.",
    "reported": (
        "Price after the reported trade: close of the first session on or after the reported trade date "
        "to the close N sessions later. Gross price change, no fees. For 13F rows the start is the "
        "quarter-end date because 13F filings do not give trade dates."
    ),
    "modeled": (
        "If you copied: entry at the close of the first session strictly after the earliest public "
        "filing date (filing times are not recorded, so the filing day is not assumed tradable), "
        "exit at the close N sessions later. Net of an assumed 0.075% per side (1.5x the desk fee); "
        "the gross price change is shown too."
    ),
    "sales": (
        "Sales are scored by the price change after the sale. A decline means the seller avoided a "
        "drop. That is a price move, not a realized profit."
    ),
    "exits": (
        "A realized gain is shown only when records give exact shares and prices for both the sale "
        "and the earlier purchase lots it is matched to. Matching a ticker and a person is not enough. "
        "Congress amount ranges, 13F position changes and filings without share prices do not qualify."
    ),
    "grouping": (
        "Duplicate records of one underlying event are grouped (same member, ticker, action and trade "
        "date for Congress; same ticker, action and trade date for Form 4; same fund, ticker, action and "
        "quarter for 13F). Every filing link stays on the story."
    ),
}


def log(msg: str) -> None:
    print("fm_outcomes: " + msg, flush=True)


def parse_date(value) -> dt.date | None:
    if value is None:
        return None
    s = str(value).strip()
    if not s or s in ("—", "-"):
        return None
    if " to " in s:
        s = s.split(" to ")[-1].strip()
    m = re.match(r"^(\d{4}-\d{2}-\d{2})", s)
    if not m:
        return None
    try:
        return dt.date.fromisoformat(m.group(1))
    except ValueError:
        return None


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
    parts = s.split()
    if len(parts) >= 2 and parts[0].isupper() and parts[0] != parts[0].title():
        return " ".join(p.title() for p in parts[:2])
    return " ".join(parts[:3]) if parts else "Unknown"


def initials(name: str) -> str:
    parts = [p for p in re.split(r"\s+", short_name(name)) if p and p[0].isalnum()]
    if not parts:
        return "?"
    if len(parts) == 1:
        return parts[0][:2].upper()
    return (parts[0][0] + parts[-1][0]).upper()


def is_equity_ticker(ticker: str) -> bool:
    t = (ticker or "").strip().upper()
    if not t or t in ("—", "-", "SAMPLE", "BTC", "ETH", "NONE", "N/A"):
        return False
    return len(t) <= 8 and bool(re.match(r"^[A-Z][A-Z0-9.\-]{0,7}$", t))


def yahoo_symbol(ticker: str) -> str:
    return ticker.strip().upper().replace(".", "-")


def pct_change(entry, exit_):
    if entry is None or exit_ is None or entry <= 0:
        return None
    return exit_ / entry - 1.0


def net_copy_return(entry: float, exit_: float, fee: float = FEE_PER_SIDE):
    """Buy at entry paying `fee`, sell at exit paying `fee`."""
    if entry is None or exit_ is None or entry <= 0:
        return None
    return (exit_ * (1 - fee)) / (entry * (1 + fee)) - 1.0


# --------------------------------------------------------------------------- series


class Series:
    """Sorted trading sessions with closes for one ticker."""

    def __init__(self, closes: dict[dt.date, float]):
        self.dates = sorted(closes)
        self.px = [float(closes[d]) for d in self.dates]

    def __len__(self):
        return len(self.dates)

    def on_or_after(self, day: dt.date):
        if not self.dates or day < self.dates[0]:
            return None
        i = bisect_left(self.dates, day)
        if i >= len(self.dates) or (self.dates[i] - day).days > MAX_ENTRY_GAP_DAYS:
            return None
        return i

    def after(self, day: dt.date):
        if not self.dates or day < self.dates[0]:
            return None
        i = bisect_right(self.dates, day)
        if i >= len(self.dates) or (self.dates[i] - day).days > MAX_ENTRY_GAP_DAYS + 3:
            return None
        return i


def now_et(now: dt.datetime | None = None) -> dt.datetime:
    try:
        from zoneinfo import ZoneInfo
        et = ZoneInfo("America/New_York")
    except Exception:  # pragma: no cover
        return now or dt.datetime.now()
    now = now or dt.datetime.now(et)
    if now.tzinfo is None:
        now = now.replace(tzinfo=et)
    return now.astimezone(et)


def today_et(now: dt.datetime | None = None) -> dt.date:
    return now_et(now).date()


def completed_closes(closes: dict[dt.date, float], now: dt.datetime | None = None) -> dict[dt.date, float]:
    """Drop a same-day bar before the close so an intraday price is never scored as a close."""
    if not closes:
        return {}
    try:
        from zoneinfo import ZoneInfo
        et = ZoneInfo("America/New_York")
    except Exception:  # pragma: no cover
        return dict(closes)
    now = now or dt.datetime.now(et)
    if now.tzinfo is None:
        now = now.replace(tzinfo=et)
    now_et = now.astimezone(et)
    out = dict(closes)
    last = max(out)
    if last == now_et.date() and (now_et.hour, now_et.minute) < SESSION_CLOSE_ET:
        del out[last]
    return out


def leg(series: Series, i: int | None, n: int):
    """Entry index i -> exit N sessions later. Returns (dict | None, sessions_available)."""
    if i is None:
        return None, 0
    avail = len(series) - 1 - i
    entry = {"entry_date": series.dates[i].isoformat(), "entry_px": round(series.px[i], 4)}
    if avail < n:
        return entry, max(avail, 0)
    j = i + n
    entry.update({
        "exit_date": series.dates[j].isoformat(),
        "exit_px": round(series.px[j], 4),
        "ret": round(series.px[j] / series.px[i] - 1.0, 6),
    })
    return entry, n


def score_windows(series: Series | None, trade_date: dt.date | None, public_date: dt.date | None,
                  excluded_reason: str | None, windows=WINDOWS, fee: float = FEE_PER_SIDE) -> dict:
    """Per-window cells. status: scored | insufficient | excluded.

    A scored cell always has `reported` (price change after the reported trade). `modeled` (the
    first modeled entry after the filing) is present only when its own window is complete;
    otherwise `modeled_reason` says why it is unavailable."""
    out = {}
    for n in windows:
        key = str(n)
        if excluded_reason:
            out[key] = {"status": "excluded", "reason": excluded_reason}
            continue
        if series is None or not len(series):
            out[key] = {"status": "insufficient", "reason": "No public daily prices found for this ticker."}
            continue
        i0 = series.on_or_after(trade_date) if trade_date else None
        ie = series.after(public_date) if public_date else None
        rep, rep_avail = leg(series, i0, n)
        mod, mod_avail = leg(series, ie, n)
        cell: dict = {}
        if rep is None:
            cell = {"status": "insufficient", "reason": "No close found on or near the reported trade date."}
        elif "ret" not in rep:
            cell = {"status": "insufficient", "sessions_available": rep_avail,
                    "reason": f"Needs {n} sessions after the reported trade; only {rep_avail} so far."}
        else:
            cell = {"status": "scored", "reported": rep}
        if cell["status"] == "scored":
            if mod is None:
                cell["modeled_reason"] = ("No session after the filing date has a close yet."
                                          if public_date else "Filing date missing.")
            elif "ret" not in mod:
                cell["modeled_reason"] = f"Needs {n} sessions after the modeled entry; only {mod_avail} so far."
                cell["modeled_entry"] = mod
            else:
                mod = dict(mod)
                mod["ret_gross"] = mod.pop("ret")
                mod["ret_net"] = round(net_copy_return(mod["entry_px"], mod["exit_px"], fee), 6)
                cell["modeled"] = mod
        out[key] = cell
    return out


def latest_block(series: Series | None, trade_date, public_date) -> dict | None:
    if series is None or not len(series):
        return None
    last_i = len(series) - 1
    block = {"as_of": series.dates[last_i].isoformat(), "px": round(series.px[last_i], 4)}
    i0 = series.on_or_after(trade_date) if trade_date else None
    ie = series.after(public_date) if public_date else None
    if i0 is not None:
        block["reported_ret"] = round(series.px[last_i] / series.px[i0] - 1.0, 6)
        block["reported_entry_date"] = series.dates[i0].isoformat()
        block["sessions_since_report"] = last_i - i0
    if ie is not None:
        block["modeled_entry_date"] = series.dates[ie].isoformat()
        block["sessions_since_modeled"] = last_i - ie
        if last_i > ie:
            block["modeled_ret_gross"] = round(series.px[last_i] / series.px[ie] - 1.0, 6)
            block["modeled_ret_net"] = round(net_copy_return(series.px[ie], series.px[last_i]), 6)
    return block


# --------------------------------------------------------------------------- grouping


def story_id(ticker: str, kind: str, trade_date: str, key: tuple) -> str:
    digest = hashlib.sha1("|".join(str(k) for k in key).encode("utf-8")).hexdigest()[:6]
    return f"{ticker.lower().replace('.', '-')}-{kind}-{trade_date.replace('-', '')}-{digest}"


def group_key(section_id: str, card: dict, ticker: str, kind: str, trade_date: str) -> tuple:
    who = card.get("who") or card.get("entity") or ""
    if section_id == "congress":
        return (section_id, who, ticker, kind, trade_date)
    if section_id == "insiders":
        return (section_id, ticker, kind, trade_date)
    return (section_id, card.get("entity") or who, ticker, card.get("action") or kind, trade_date)


def record_from_card(section_id: str, card: dict) -> dict:
    csv = card.get("csv") or {}
    rec = {
        "card_id": card.get("id"),
        "who": card.get("who") or card.get("entity"),
        "action": card.get("action"),
        "public_date": card.get("public_date"),
        "source_url": card.get("source_url") or "",
    }
    if section_id == "congress":
        rec["amount_range"] = csv.get("amount_range")
    if section_id == "insiders":
        rec["shares"] = csv.get("shares")
        rec["price"] = csv.get("avg_price")
        rec["role"] = csv.get("role")
    if section_id == "funds":
        rec["weight_pct"] = csv.get("weight_pct")
        rec["shares"] = csv.get("shares")
        rec["quarter_end"] = csv.get("quarter_end") or card.get("trade_date")
    return rec


def extract_events(doc: dict) -> list[dict]:
    """Raw grouped events (no prices yet)."""
    groups: dict[tuple, dict] = {}
    for section in doc.get("sections", []):
        sid = section.get("id")
        if sid not in TRACK_SECTIONS:
            continue
        for card in section.get("cards") or []:
            kind = action_kind(card.get("action", ""))
            if kind == "other":
                continue
            tickers = [t for t in (card.get("tickers") or []) if is_equity_ticker(t)]
            ticker = tickers[0] if tickers else (card.get("what") if is_equity_ticker(card.get("what", "")) else "")
            if not ticker:
                continue
            ticker = ticker.strip().upper()
            trade_d = parse_date(card.get("trade_date"))
            public_d = parse_date(card.get("public_date"))
            if not trade_d or not public_d:
                continue
            key = group_key(sid, card, ticker, kind, trade_d.isoformat())
            g = groups.get(key)
            if g is None:
                g = groups[key] = {
                    "id": story_id(ticker, kind, trade_d.isoformat(), key),
                    "source": sid,
                    "ticker": ticker,
                    "kind": kind,
                    "action": card.get("action"),
                    "issuer": (card.get("csv") or {}).get("company") or (card.get("csv") or {}).get("issuer") or ticker,
                    "trade_date": trade_d.isoformat(),
                    "public_date": public_d.isoformat(),
                    "records": [],
                    "people": [],
                }
            g["records"].append(record_from_card(sid, card))
            who = card.get("who") or card.get("entity") or "Unknown"
            if who not in g["people"]:
                g["people"].append(who)
            if public_d.isoformat() < g["public_date"]:
                g["public_date"] = public_d.isoformat()
    return list(groups.values())


def flags_for(event: dict, series: Series | None) -> tuple[list[str], str | None]:
    """Data-quality flags. The second value is a reason the event is excluded from scoring."""
    flags: list[str] = []
    trade_d = parse_date(event["trade_date"])
    public_d = parse_date(event["public_date"])
    reason = None
    if not trade_d or not public_d:
        return ["missing_date"], "Trade or filing date missing."
    if trade_d > public_d:
        flags.append("trade_after_filing")
        reason = "Trade date is after the filing date; the record looks inconsistent."
    elif trade_d.year < public_d.year - 1:
        flags.append("trade_date_implausible")
        reason = "Trade date is more than a year before the filing date; likely a data-entry error."
    if event["source"] == "insiders" and series is not None and not reason:
        i0 = series.on_or_after(trade_d)
        if i0 is not None:
            close = series.px[i0]
            for rec in event["records"]:
                price = rec.get("price")
                if price and close and abs(price / close - 1.0) > PRICE_MISMATCH:
                    flags.append("reported_price_mismatch")
                    reason = (f"Reported price ${price:,.2f} is far from the {series.dates[i0].isoformat()} close "
                              f"(${close:,.2f}). It may be a placement or allocation price, not an open-market "
                              "fill, so close-to-close returns would mislead.")
                    break
    return flags, reason


def action_label_for(event: dict) -> tuple[str, bool]:
    a = (event.get("action") or "").lower()
    if event["source"] == "funds":
        return POSITION_CHANGE_LABELS.get(a, "Position change"), True
    return TRADE_LABELS.get(a, "Buy" if event["kind"] == "buy" else "Sale"), False


def person_label(event: dict) -> str:
    people = event.get("people") or []
    if not people:
        return "Unknown"
    first = people[0] if event["source"] == "funds" else short_name(people[0])
    extra = len(people) - 1
    return first if extra <= 0 else f"{first} + {extra} other{'s' if extra > 1 else ''}"


def finalize_event(event: dict, series: Series | None) -> dict:
    out = dict(event)
    flags, reason = flags_for(event, series)
    trade_d = parse_date(event["trade_date"])
    public_d = parse_date(event["public_date"])
    label, is_change = action_label_for(event)
    out["action_label"] = label
    out["is_position_change"] = is_change
    out["who"] = person_label(event)
    out["initials"] = initials(person_label(event).split(" + ")[0])
    out["trade_date_label"] = "Quarter-end" if event["source"] == "funds" else "Reported trade date"
    implausible = {"trade_after_filing", "trade_date_implausible", "missing_date"} & set(flags)
    out["lag_days"] = None if implausible or not (trade_d and public_d) else max(0, (public_d - trade_d).days)
    out["flags"] = flags
    out["windows"] = score_windows(series, trade_d, public_d, reason)
    out["latest"] = None if reason else latest_block(series, trade_d, public_d)
    if reason:
        out["excluded_reason"] = reason
    return out


# --------------------------------------------------------------------------- verified exits


def _exact(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and v > 0


def verified_exits(sales: list[dict], buys: list[dict]) -> tuple[list[dict], dict]:
    """Realized gains only where exact records exist for both the sale and the matched buy lots.

    Each input row: {person_id, ticker, date, shares, price, link}. A person_id must be a stable
    identifier (for Form 4: the reporting owner's CIK), not a display name. Lots are matched FIFO
    to the sale; the sale must be fully covered by lots dated on or before it.
    Returns (exits, audit) where audit counts what was examined.
    """
    exits = []
    sales_ok = [s for s in sales if _exact(s.get("shares")) and _exact(s.get("price")) and s.get("person_id")]
    buys_ok = [b for b in buys if _exact(b.get("shares")) and _exact(b.get("price")) and b.get("person_id")]
    remaining = {id(b): float(b["shares"]) for b in buys_ok}
    for sale in sorted(sales_ok, key=lambda s: (s.get("date") or "", s.get("link") or "")):
        lots = sorted(
            [b for b in buys_ok
             if b["person_id"] == sale["person_id"] and b["ticker"] == sale["ticker"]
             and b.get("date") and sale.get("date") and b["date"] <= sale["date"]
             and remaining[id(b)] > 0],
            key=lambda b: (b["date"], b.get("link") or ""),
        )
        need = float(sale["shares"])
        if sum(remaining[id(b)] for b in lots) + 1e-9 < need:
            continue
        cost = 0.0
        used = []
        for lot in lots:
            take = min(need, remaining[id(lot)])
            if take <= 0:
                continue
            cost += take * float(lot["price"])
            remaining[id(lot)] -= take
            used.append({"date": lot["date"], "shares": take, "price": lot["price"], "link": lot.get("link")})
            need -= take
            if need <= 1e-9:
                break
        proceeds = float(sale["shares"]) * float(sale["price"])
        exits.append({
            "ticker": sale["ticker"],
            "person_id": sale["person_id"],
            "sale_date": sale["date"],
            "sale_link": sale.get("link"),
            "shares": sale["shares"],
            "proceeds": round(proceeds, 2),
            "cost_basis": round(cost, 2),
            "realized_gain": round(proceeds - cost, 2),
            "realized_return": round(proceeds / cost - 1.0, 6) if cost else None,
            "lots": used,
        })
    audit = {
        "sales_examined": len(sales),
        "sales_with_exact_proceeds": len(sales_ok),
        "buy_lots_with_exact_cost": len(buys_ok),
        "qualifying_exits": len(exits),
    }
    return exits, audit


def collect_exit_inputs(doc: dict) -> tuple[list[dict], list[dict]]:
    """Pull exact-share, exact-price rows from the feed. Form 4 rows lack a stable owner id here,
    so they never qualify for matching; Congress ranges and 13F deltas are not exact."""
    sales, buys = [], []
    for section in doc.get("sections", []):
        sid = section.get("id")
        if sid not in TRACK_SECTIONS:
            continue
        for card in section.get("cards") or []:
            kind = action_kind(card.get("action", ""))
            if kind == "other":
                continue
            row = {
                "person_id": (card.get("csv") or {}).get("owner_cik"),
                "ticker": (card.get("what") or "").upper(),
                "date": card.get("trade_date"),
                "shares": (card.get("csv") or {}).get("shares") if sid == "insiders" else None,
                "price": (card.get("csv") or {}).get("avg_price") if sid == "insiders" else None,
                "link": card.get("source_url"),
            }
            (sales if kind == "sell" else buys).append(row)
    return sales, buys


# --------------------------------------------------------------------------- build


def trim_prices(series: Series, start: dt.date) -> list[list]:
    i = max(0, bisect_left(series.dates, start) - HISTORY_PAD_SESSIONS)
    return [[series.dates[k].isoformat(), round(series.px[k], 4)] for k in range(i, len(series))]


def rank_events(events: list[dict], view: str = "buys", window: int = DEFAULT_WINDOW,
                source: str = "all", side: str = "all", as_of: dt.date | None = None) -> list[dict]:
    """Same ordering the page uses for the featured views. view: buys | sales.

    Featured stories use filings made public within FEATURE_MAX_AGE_DAYS of `as_of`;
    older filings stay in the full disclosure list."""
    want = "buy" if view == "buys" else "sell"
    key = str(window)
    rows = []
    for e in events:
        if e["kind"] != want:
            continue
        if as_of is not None:
            pub = parse_date(e.get("public_date"))
            if pub is None or (as_of - pub).days > FEATURE_MAX_AGE_DAYS:
                continue
        if source != "all" and e["source"] != source:
            continue
        if side not in ("all", want):
            continue
        cell = (e.get("windows") or {}).get(key) or {}
        if cell.get("status") != "scored" or not cell.get("reported"):
            continue
        ret = cell["reported"]["ret"]
        if want == "buy" and ret <= 0:
            continue
        if want == "sell" and ret >= 0:
            continue
        rows.append((ret, e))
    rows.sort(key=lambda r: (-r[0], r[1]["id"]) if want == "buy" else (r[0], r[1]["id"]))
    return [e for _, e in rows]


def build_outcomes(doc: dict, price_map: dict[str, dict[dt.date, float]], previous: dict | None = None,
                   now: dt.datetime | None = None) -> dict:
    raw = extract_events(doc)
    prev_events = {e["id"]: e for e in (previous or {}).get("events", [])}
    prev_prices = (previous or {}).get("prices") or {}
    today = today_et(now)

    seen = {e["id"] for e in raw}
    for pid, pe in prev_events.items():
        if pid not in seen:
            archived = {k: pe[k] for k in (
                "id", "source", "ticker", "kind", "action", "issuer", "trade_date", "public_date", "records", "people",
            ) if k in pe}
            archived["archived"] = True
            raw.append(archived)
    for e in raw:
        old = prev_events.get(e["id"])
        e.setdefault("first_seen", (old or {}).get("first_seen") or today.isoformat())

    series_map: dict[str, Series] = {}
    for t in sorted({e["ticker"] for e in raw}):
        sym = yahoo_symbol(t)
        closes = dict(price_map.get(sym) or {})
        for d, px in (prev_prices.get(t) or []):
            dd = parse_date(d)
            if dd and dd not in closes:
                closes[dd] = float(px)
        closes = completed_closes(closes, now)
        if closes:
            series_map[t] = Series(closes)

    events = [finalize_event(e, series_map.get(e["ticker"])) for e in raw]
    events.sort(key=lambda e: (e.get("public_date") or "", e["id"]), reverse=True)
    if len(events) > ARCHIVE_LIMIT:
        events = events[:ARCHIVE_LIMIT]

    first_day: dict[str, str] = {}
    for e in events:
        if e.get("excluded_reason") or e["ticker"] not in series_map:
            continue
        cur = first_day.get(e["ticker"])
        if cur is None or e["trade_date"] < cur:
            first_day[e["ticker"]] = e["trade_date"]
    price_out = {t: trim_prices(series_map[t], dt.date.fromisoformat(d)) for t, d in sorted(first_day.items())}

    sales, buys = collect_exit_inputs(doc)
    exits, audit = verified_exits(sales, buys)
    scored20 = sum(1 for e in events if (e["windows"].get("20") or {}).get("status") == "scored")
    latest_dates = [s.dates[-1].isoformat() for s in series_map.values() if len(s)]
    out = {
        "schema": SCHEMA,
        "as_of": now_et(now).isoformat(timespec="seconds"),
        "price_source": PRICE_SOURCE,
        "latest_price_date": max(latest_dates) if latest_dates else None,
        "windows": list(WINDOWS),
        "default_window": DEFAULT_WINDOW,
        "feature_max_age_days": FEATURE_MAX_AGE_DAYS,
        "fee_per_side": FEE_PER_SIDE,
        "conventions": CONVENTIONS,
        "disclaimer": ("Past performance is not indicative of future results. Research and education only, "
                       "not financial advice. Disclosures are delayed; SIFT places no orders. "
                       "Returns are price-based estimates and hypotheticals, not results anyone earned."),
        "verified_exits": {"exits": exits, "audit": audit},
        "counts": {"events": len(events), "scored_20": scored20},
        "events": events,
        "prices": price_out,
    }
    return out


def build_home_feed(outcomes: dict, size: int = FEED_SIZE) -> dict:
    rows = []
    for e in outcomes["events"]:
        if e.get("archived") or e.get("excluded_reason"):
            continue
        rows.append(e)
    rows.sort(key=lambda e: (e["public_date"], e["id"]), reverse=True)
    items = []
    for e in rows[:size]:
        items.append({
            "id": e["id"],
            "source": e["source"],
            "ticker": e["ticker"],
            "who": e["who"],
            "action_label": e["action_label"],
            "is_position_change": e["is_position_change"],
            "kind": e["kind"],
            "trade_date": e["trade_date"],
            "trade_date_label": e["trade_date_label"],
            "public_date": e["public_date"],
            "lag_days": e["lag_days"],
            "filings": len(e["records"]),
            "latest": e.get("latest"),
            "href": f"follow_money.html?story={e['id']}",
        })
    return {"schema": SCHEMA, "as_of": outcomes["as_of"], "items": items}


def build_share_links(outcomes: dict, replay_ids: list[str] | None = None) -> dict:
    as_of = parse_date(outcomes.get("latest_price_date") or outcomes["as_of"])
    ranked = rank_events([e for e in outcomes["events"] if not e.get("archived")], "buys", DEFAULT_WINDOW,
                         as_of=as_of)
    story = ranked[0] if ranked else None
    base = "follow_money.html?story="
    out = {
        "schema": SCHEMA,
        "as_of": outcomes["as_of"],
        "note": "Stable URLs. Story ids are derived from the underlying event, so they keep working after the feed rolls.",
        "disclosure_story": None,
        "bot_replay": None,
    }
    if story:
        out["disclosure_story"] = {
            "id": story["id"],
            "path": f"{base}{story['id']}&w={DEFAULT_WINDOW}",
            "title": f"{story['who']} {story['action_label'].lower()} ${story['ticker']}",
        }
    if replay_ids:
        out["bot_replay"] = {"id": replay_ids[0], "path": f"replay.html?bot={replay_ids[0]}"}
    return out


def write_json(path: Path, obj: dict) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, separators=(",", ":")) + "\n")
    tmp.replace(path)


def load_previous() -> dict | None:
    if OUTCOMES_PATH.is_file():
        try:
            return json.loads(OUTCOMES_PATH.read_text())
        except Exception:
            return None
    return None


def write_all(doc: dict, price_map: dict[str, dict[dt.date, float]]) -> dict:
    outcomes = build_outcomes(doc, price_map, load_previous())
    replay_ids = []
    rp = DATA / "replay" / "index.json"
    if rp.is_file():
        try:
            replay_ids = [r["id"] for r in json.loads(rp.read_text()).get("replays", [])]
        except Exception:
            replay_ids = []
    write_json(OUTCOMES_PATH, outcomes)
    write_json(HOME_FEED_PATH, build_home_feed(outcomes))
    write_json(SHARE_PATH, build_share_links(outcomes, replay_ids))
    return outcomes


def main(argv: list[str] | None = None) -> int:
    if not FM_PATH.is_file():
        print("missing data/follow_money.json", flush=True)
        return 1
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import fm_performance as fmp  # network fetch + on-disk cache

    doc = json.loads(FM_PATH.read_text())
    raw = extract_events(doc)
    tickers = sorted({e["ticker"] for e in raw})
    days = [parse_date(e["trade_date"]) for e in raw if parse_date(e["trade_date"])]
    days = [d for d in days if d.year >= dt.date.today().year - 3]
    start = (min(days) if days else dt.date.today() - dt.timedelta(days=120)) - dt.timedelta(days=30)
    price_map = {}
    for i, t in enumerate(tickers):
        price_map[yahoo_symbol(t)] = fmp.fetch_closes(t, start)
    outcomes = write_all(doc, price_map)
    c = outcomes["counts"]
    log(f"OK {c['events']} events, {c['scored_20']} scored at 20 sessions; "
        f"verified exits: {outcomes['verified_exits']['audit']['qualifying_exits']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
