from __future__ import annotations

import datetime as dt
from typing import Any

from .fundamentals import snapshot
from .prices import (
    avg_dollar_volume,
    bars_from_chart,
    fetch_chart,
    trailing_return,
    unusual_volume_ratio,
)
from .scoring import score_candidate
from .universe import discover_tickers, industry_ok
from zoneinfo import ZoneInfo

from .util import finite, iso_now, parse_date


def _listed_years(listed_on: str | None, as_of: str) -> float | None:
    start = parse_date(listed_on)
    end = parse_date(as_of)
    if not start or not end:
        return None
    return (end - start).days / 365.25


def screen_candidate(row: dict[str, Any], params: dict[str, Any], as_of: str) -> dict[str, Any]:
    screening = params["screening"]
    reasons = []
    price = finite(row.get("price"))
    if price is None:
        reasons.append("price unavailable")
    chart = fetch_chart(row["ticker"], "1y")
    bars = bars_from_chart(chart)
    adv = avg_dollar_volume(bars, as_of, 20)
    mom = trailing_return(bars, as_of, 126)
    vol_ratio = unusual_volume_ratio(bars, as_of, 20)
    facts = {}
    try:
        facts = snapshot(row["cik"], as_of)
    except Exception as err:  # noqa: BLE001
        reasons.append(f"SEC facts unavailable ({err})")
    shares = finite((facts.get("shares") or {}).get("val") if facts else None)
    market_cap = price * shares if price and shares else finite(row.get("yahoo_market_cap"))
    industry = facts.get("industry") if facts else None
    seed = "seed_industry_list" in (row.get("sources") or [])
    if not seed and not industry_ok(industry, facts.get("sic") if facts else None, row.get("company")):
        reasons.append("industry is outside the configured technology research set")
    if seed and not industry:
        industry = "emerging_technology"
    listed_years = _listed_years(row.get("listed_on"), as_of)
    preferences = {
        "price_below_preference": bool(price is not None and price < screening["price_usd_max_preference"]),
        "market_cap_in_band": bool(
            market_cap is not None
            and screening["market_cap_usd_min"] <= market_cap <= screening["market_cap_usd_max"]
        ),
        "market_cap_preferred": bool(market_cap is not None and market_cap <= screening["market_cap_usd_preference_max"]),
        "listed_within_preference": bool(
            listed_years is not None and listed_years <= screening["listed_within_years_preference"]
        ),
    }
    # Preferences are recorded, not treated as proven hard requirements.
    if price is None:
        reasons.append("price unavailable")
    if market_cap is None:
        reasons.append("market capitalization unavailable")
    features = {
        "ticker": row["ticker"],
        "company": row.get("company") or facts.get("name"),
        "cik": row.get("cik"),
        "industry": industry or ("emerging_technology" if seed else None),
        "price": price,
        "market_cap": market_cap,
        "listed_on": row.get("listed_on"),
        "listed_years": listed_years,
        "avg_daily_dollar_volume": adv,
        "momentum_6m": mom,
        "unusual_volume_ratio": vol_ratio,
        "revenue": facts.get("revenue"),
        "revenue_growth": facts.get("revenue_growth"),
        "cash": facts.get("cash"),
        "operating_cash_flow": facts.get("operating_cash_flow"),
        "runway_months": facts.get("runway_months"),
        "current_ratio": facts.get("current_ratio"),
        "dilution": facts.get("dilution"),
        "rpo": facts.get("rpo"),
        "filings_8k": facts.get("filings_8k") or [],
        "filings_10": facts.get("filings_10") or [],
        "insiders": facts.get("insiders") or {},
        "exchange": row.get("exchange"),
    }
    passed_screen = not reasons
    return {
        "ticker": row["ticker"],
        "company": features["company"],
        "as_of": as_of,
        "screen_passed": passed_screen,
        "screen_reasons": reasons,
        "preferences": preferences,
        "features": features,
        "sources": _sources(row, facts),
        "generated_at": iso_now(),
    }


def _sources(row: dict[str, Any], facts: dict[str, Any]) -> list[dict[str, Any]]:
    sources = [
        {
            "label": "Yahoo Finance daily chart",
            "url": f"https://finance.yahoo.com/quote/{row['ticker']}",
            "kind": "market_data",
        }
    ]
    if row.get("cik"):
        sources.append(
            {
                "label": "SEC company facts",
                "url": f"https://data.sec.gov/api/xbrl/companyfacts/CIK{int(row['cik']):010d}.json",
                "kind": "sec_filing",
            }
        )
        sources.append(
            {
                "label": "SEC company filings",
                "url": f"https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK={int(row['cik']):010d}&owner=exclude&count=10",
                "kind": "sec_filing",
            }
        )
    for item in (facts.get("filings_10") or [])[:2]:
        if item.get("url"):
            sources.append({"label": f"Form {item['form']} filed {item['filed']}", "url": item["url"], "kind": "sec_filing"})
    return sources


def run_screen(params: dict[str, Any], model: dict[str, Any]) -> dict[str, Any]:
    as_of = dt.datetime.now(ZoneInfo("America/New_York")).date().isoformat()
    discovered = discover_tickers()
    scored = []
    errors = []
    for row in discovered["candidates"]:
        try:
            screened = screen_candidate(row, params, as_of)
            scored_row = score_candidate(screened["features"], model, params)
            scored.append({**screened, "scoring": scored_row})
        except Exception as err:  # noqa: BLE001
            errors.append({"ticker": row.get("ticker"), "error": str(err)})
    scored.sort(key=lambda item: (-(item["scoring"]["score"]), item["ticker"]))
    return {
        "generated_at": iso_now(),
        "as_of": as_of,
        "discovered": discovered["discovered"],
        "verified_candidates": len(discovered["candidates"]),
        "skipped": discovered["skipped"],
        "errors": errors,
        "rows": scored,
        "screen_passed": [item for item in scored if item["screen_passed"]],
        "note": params["note"],
    }
