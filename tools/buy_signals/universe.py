from __future__ import annotations

from typing import Any
from urllib.parse import urlencode

from .fundamentals import TECH_SIC, industry_from_profile
from .net import cache_json, http_json, http_text
from .prices import fetch_chart, meta_snapshot
from .util import finite

# Discovery inputs only. Each name is re-checked against live prices and SEC data.
# Inclusion here is not a signal and is not a recommendation.
SEED_TICKERS = [
    "SOUN", "BBAI", "AI", "PATH", "AISP", "CXAI", "KSCP", "SERV", "RR", "TEM",
    "RXRX", "SDGR", "EXAI", "AITX", "GFAI", "DUOT", "PRE", "BIGB",
    "IRBT", "KTOS", "AVAV", "TER", "ROK", "CGNX", "ISRG",
    "AEHR", "AXTI", "COHU", "FORM", "WOLF", "AMBA", "LSCC", "RMBS", "CRUS",
    "SLAB", "SITM", "ALGM", "NVTS", "POWI", "DIOD", "ACLS", "ONTO", "UCTT",
    "AUR", "INVZ", "OUST", "AEVA", "MBLY", "LAZR",
    "VRT", "SMCI", "CLS", "APLD", "IREN", "CIFR", "WULF", "CORZ", "GLXY",
    "IONQ", "RGTI", "QUBT", "QBTS", "RKLB", "ASTS", "LUNR", "RDW", "PL", "BKSY",
    "PLUG", "FCEL", "BLNK", "CHPT", "QS", "HYLN", "SPCE", "CLOV",
]

SCREENER_IDS = [
    "growth_technology_stocks",
    "aggressive_small_caps",
    "small_cap_gainers",
    "most_actives",
]


def load_sec_exchange_map() -> dict[str, dict[str, Any]]:
    payload = cache_json(
        "company_tickers_exchange.json",
        lambda: http_json("https://www.sec.gov/files/company_tickers_exchange.json"),
        max_age_sec=24 * 3600,
    )
    out = {}
    for cik, name, ticker, exchange in payload.get("data") or []:
        if not ticker:
            continue
        out[str(ticker).upper()] = {"cik": int(cik), "name": name, "exchange": exchange}
    return out


def load_nasdaq_listed() -> set[str]:
    text = cache_json(
        "nasdaqlisted.json",
        lambda: {"text": http_text("https://www.nasdaqtrader.com/dynamic/SymDir/nasdaqlisted.txt")},
        max_age_sec=24 * 3600,
    )["text"]
    symbols = set()
    for line in text.splitlines()[1:]:
        parts = line.split("|")
        if len(parts) < 7:
            continue
        symbol, name, _cat, test, _fin, _lot, etf = parts[:7]
        if test == "Y" or etf == "Y":
            continue
        if any(token in name.upper() for token in (" ETF", " FUND", " WARRANT", " UNIT", " RIGHT")):
            continue
        symbols.add(symbol.strip().upper())
    return symbols


def yahoo_screener(scr_id: str, count: int = 50) -> list[dict[str, Any]]:
    query = urlencode({"scrIds": scr_id, "count": count})
    url = f"https://query1.finance.yahoo.com/v1/finance/screener/predefined/saved?{query}"
    try:
        payload = http_json(url)
    except Exception:
        return []
    result = ((payload.get("finance") or {}).get("result") or [{}])[0]
    return result.get("quotes") or []


def discover_tickers() -> dict[str, Any]:
    exchange_map = load_sec_exchange_map()
    nasdaq = load_nasdaq_listed()
    found: dict[str, dict[str, Any]] = {}

    def add(ticker: str, source: str, extra: dict[str, Any] | None = None):
        symbol = ticker.upper().replace("/", "-")
        if not symbol:
            return
        row = found.setdefault(symbol, {"ticker": symbol, "sources": []})
        if source not in row["sources"]:
            row["sources"].append(source)
        if extra:
            row.update({k: v for k, v in extra.items() if v is not None})

    for ticker in SEED_TICKERS:
        add(ticker, "seed_industry_list")
    for scr_id in SCREENER_IDS:
        for quote in yahoo_screener(scr_id):
            if quote.get("quoteType") not in (None, "EQUITY"):
                continue
            add(
                str(quote.get("symbol") or ""),
                f"yahoo_screener:{scr_id}",
                {
                    "yahoo_price": finite(quote.get("regularMarketPrice")),
                    "yahoo_market_cap": finite(quote.get("marketCap")),
                    "yahoo_name": quote.get("shortName") or quote.get("longName"),
                    "yahoo_exchange": quote.get("exchange"),
                },
            )

    verified = []
    skipped = []
    for ticker, row in sorted(found.items()):
        sec = exchange_map.get(ticker)
        if not sec:
            skipped.append({"ticker": ticker, "reason": "not in SEC exchange ticker map"})
            continue
        if sec.get("exchange") not in {"Nasdaq", "NYSE", "NYSE American"}:
            skipped.append({"ticker": ticker, "reason": f"exchange {sec.get('exchange')} is outside the US common-stock list"})
            continue
        try:
            chart = fetch_chart(ticker, "3mo")
            meta = meta_snapshot(chart)
        except Exception as err:  # noqa: BLE001
            skipped.append({"ticker": ticker, "reason": f"price unavailable ({err})"})
            continue
        if meta.get("instrument_type") not in (None, "EQUITY"):
            skipped.append({"ticker": ticker, "reason": f"instrument type {meta.get('instrument_type')}"})
            continue
        verified.append(
            {
                **row,
                "cik": sec["cik"],
                "company": meta.get("name") or sec.get("name"),
                "exchange": sec.get("exchange"),
                "price": meta.get("price"),
                "listed_on": meta.get("listed_on"),
                "volume": meta.get("volume"),
                "in_nasdaq_list": ticker in nasdaq,
            }
        )
    return {"candidates": verified, "skipped": skipped, "discovered": len(found)}


def industry_ok(industry: str | None, sic: str | None, name: str | None) -> bool:
    if industry:
        return True
    guessed = industry_from_profile(sic, None, name)
    return guessed is not None or (sic in TECH_SIC)
