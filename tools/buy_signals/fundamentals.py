from __future__ import annotations

from typing import Any

from .net import cache_json, http_json
from .util import finite, parse_date

REVENUE_TAGS = [
    "RevenueFromContractWithCustomerIncludingAssessedTax",
    "RevenueFromContractWithCustomerExcludingAssessedTax",
    "Revenues",
    "SalesRevenueNet",
    "SalesRevenueGoodsNet",
    "RevenueFromContractWithCustomerIncludingAssessedTax",
]
CASH_TAGS = [
    "CashAndCashEquivalentsAtCarryingValue",
    "CashCashEquivalentsAndShortTermInvestments",
    "Cash",
]
OCF_TAGS = ["NetCashProvidedByUsedInOperatingActivities"]
CURRENT_ASSET_TAGS = ["AssetsCurrent"]
CURRENT_LIAB_TAGS = ["LiabilitiesCurrent"]
SHARE_TAGS_GAAP = ["CommonStockSharesOutstanding"]
SHARE_TAGS_DEI = ["EntityCommonStockSharesOutstanding"]
RPO_TAGS = ["RevenueRemainingPerformanceObligation"]

TECH_SIC = {
    "3674": "semiconductors",
    "3670": "semiconductors",
    "3672": "semiconductors",
    "3679": "semiconductors",
    "3661": "emerging_technology",
    "3663": "emerging_technology",
    "3669": "emerging_technology",
    "3570": "emerging_technology",
    "3571": "data_center_infrastructure",
    "3572": "data_center_infrastructure",
    "3575": "emerging_technology",
    "3576": "data_center_infrastructure",
    "3577": "emerging_technology",
    "7370": "emerging_technology",
    "7371": "emerging_technology",
    "7372": "emerging_technology",
    "7373": "emerging_technology",
    "7374": "data_center_infrastructure",
    "7379": "emerging_technology",
    "3559": "automation",
    "3569": "automation",
    "3823": "automation",
    "3825": "automation",
    "3812": "autonomous_technology",
    "3829": "emerging_technology",
}

KEYWORD_INDUSTRY = [
    ("robot", "robotics"),
    ("semiconductor", "semiconductors"),
    ("chip", "semiconductors"),
    ("autonom", "autonomous_technology"),
    ("lidar", "autonomous_technology"),
    ("data center", "data_center_infrastructure"),
    ("datacenter", "data_center_infrastructure"),
    ("artificial intelligence", "artificial_intelligence"),
    ("machine learning", "artificial_intelligence"),
    (" tempus ai", "artificial_intelligence"),
    ("soundhound", "artificial_intelligence"),
    ("automation", "automation"),
]


def cik10(cik: int | str) -> str:
    return f"{int(cik):010d}"


def fetch_submissions(cik: int | str) -> dict[str, Any]:
    key = cik10(cik)
    return cache_json(
        f"sub_{key}.json",
        lambda: http_json(f"https://data.sec.gov/submissions/CIK{key}.json"),
        max_age_sec=12 * 3600,
    )


def fetch_companyfacts(cik: int | str) -> dict[str, Any]:
    key = cik10(cik)
    return cache_json(
        f"facts_{key}.json",
        lambda: http_json(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{key}.json"),
        max_age_sec=12 * 3600,
    )


def _facts_for(blob: dict[str, Any], taxonomy: str, tag: str) -> list[dict[str, Any]]:
    node = ((blob.get("facts") or {}).get(taxonomy) or {}).get(tag) or {}
    units = node.get("units") or {}
    rows = []
    for unit_rows in units.values():
        rows.extend(unit_rows)
    return rows


def latest_fact(
    blob: dict[str, Any],
    tags: list[str],
    as_of: str,
    taxonomy: str = "us-gaap",
    forms: tuple[str, ...] = ("10-K", "10-Q", "10-K/A", "10-Q/A", "20-F", "20-F/A", "40-F", "6-K"),
) -> dict[str, Any] | None:
    best = None
    for tag in tags:
        for row in _facts_for(blob, taxonomy, tag):
            filed = str(row.get("filed") or "")[:10]
            form = str(row.get("form") or "")
            if not filed or filed > as_of:
                continue
            if forms and form not in forms:
                continue
            val = finite(row.get("val"))
            if val is None:
                continue
            candidate = {
                "tag": tag,
                "val": val,
                "end": str(row.get("end") or "")[:10],
                "filed": filed,
                "form": form,
                "fp": row.get("fp"),
                "fy": row.get("fy"),
            }
            if best is None or (candidate["end"], candidate["filed"]) > (best["end"], best["filed"]):
                best = candidate
    return best


def prior_year_fact(blob: dict[str, Any], current: dict[str, Any] | None, tags: list[str], as_of: str) -> dict[str, Any] | None:
    if not current or not current.get("end"):
        return None
    end = parse_date(current["end"])
    if not end:
        return None
    target_year = end.year - 1
    best = None
    for tag in tags:
        for row in _facts_for(blob, "us-gaap", tag):
            filed = str(row.get("filed") or "")[:10]
            row_end = parse_date(row.get("end"))
            if not filed or filed > as_of or not row_end:
                continue
            if row_end.year != target_year:
                continue
            month_gap = abs(row_end.month - end.month)
            if month_gap > 1 and month_gap < 11:
                continue
            val = finite(row.get("val"))
            if val is None:
                continue
            candidate = {"tag": tag, "val": val, "end": row_end.isoformat(), "filed": filed, "form": row.get("form")}
            if best is None or candidate["filed"] > best["filed"]:
                best = candidate
    return best


def shares_outstanding(blob: dict[str, Any], as_of: str) -> dict[str, Any] | None:
    candidates = []
    dei = latest_fact(blob, SHARE_TAGS_DEI, as_of, taxonomy="dei", forms=())
    gaap = latest_fact(blob, SHARE_TAGS_GAAP, as_of)
    weighted = latest_fact(blob, ["WeightedAverageNumberOfSharesOutstandingBasic"], as_of)
    for item in (dei, gaap, weighted):
        if item and item["val"] and item["val"] > 0:
            candidates.append(item)
    if not candidates:
        return None
    candidates.sort(key=lambda item: (item.get("filed") or "", item.get("end") or ""), reverse=True)
    chosen = dict(candidates[0])
    if chosen.get("tag") == "WeightedAverageNumberOfSharesOutstandingBasic":
        chosen["note"] = "Weighted-average basic shares used because they were the newest available share count."
    # Some filings report share counts in thousands. A listed common stock with
    # fewer than 1 million reported shares is treated as a units error when the
    # thousands figure produces a plausible share count.
    if 1_000 <= chosen["val"] < 1_000_000:
        scaled = dict(chosen)
        scaled["val"] = chosen["val"] * 1000.0
        scaled["note"] = "Share count scaled by 1,000 because the filing figure was below 1 million shares."
        return scaled
    return chosen


def industry_from_profile(sic: str | None, sic_desc: str | None, name: str | None) -> str | None:
    text = f"{sic_desc or ''} {name or ''}".lower()
    for needle, industry in KEYWORD_INDUSTRY:
        if needle in text:
            return industry
    if sic and str(sic) in TECH_SIC:
        return TECH_SIC[str(sic)]
    return None


def recent_filings(submissions: dict[str, Any], as_of: str, forms: set[str], limit: int = 12) -> list[dict[str, Any]]:
    recent = (submissions.get("filings") or {}).get("recent") or {}
    out = []
    for i, form in enumerate(recent.get("form") or []):
        filed = (recent.get("filingDate") or [None])[i]
        if not filed or filed > as_of or form not in forms:
            continue
        accession = (recent.get("accessionNumber") or [""])[i]
        primary = (recent.get("primaryDocument") or [""])[i]
        cik = str(submissions.get("cik") or "").lstrip("0")
        acc_path = accession.replace("-", "")
        url = f"https://www.sec.gov/Archives/edgar/data/{cik}/{acc_path}/{primary}" if cik and acc_path and primary else None
        out.append(
            {
                "form": form,
                "filed": filed,
                "accession": accession,
                "url": url,
                "description": (recent.get("primaryDocDescription") or [""])[i],
            }
        )
        if len(out) >= limit:
            break
    return out


def insider_purchases(submissions: dict[str, Any], as_of: str, lookback_days: int = 90) -> dict[str, Any]:
    as_of_date = parse_date(as_of)
    filings = recent_filings(submissions, as_of, {"4", "4/A"}, limit=40)
    recent = []
    if as_of_date:
        for item in filings:
            filed = parse_date(item["filed"])
            if filed and (as_of_date - filed).days <= lookback_days:
                recent.append(item)
    return {"form4_count": len(recent), "filings": recent[:8]}


def snapshot(cik: int | str, as_of: str) -> dict[str, Any]:
    submissions = fetch_submissions(cik)
    facts = fetch_companyfacts(cik)
    revenue = latest_fact(facts, REVENUE_TAGS, as_of)
    revenue_year_ago = prior_year_fact(facts, revenue, REVENUE_TAGS, as_of)
    cash = latest_fact(facts, CASH_TAGS, as_of)
    ocf = latest_fact(facts, OCF_TAGS, as_of)
    assets_current = latest_fact(facts, CURRENT_ASSET_TAGS, as_of)
    liab_current = latest_fact(facts, CURRENT_LIAB_TAGS, as_of)
    shares = shares_outstanding(facts, as_of)
    shares_year_ago = prior_year_fact(facts, shares, SHARE_TAGS_GAAP, as_of) if shares else None
    rpo = latest_fact(facts, RPO_TAGS, as_of)
    revenue_growth = None
    if revenue and revenue_year_ago and revenue_year_ago["val"]:
        revenue_growth = revenue["val"] / abs(revenue_year_ago["val"]) - 1.0
    dilution = None
    if shares and shares_year_ago and shares_year_ago["val"]:
        dilution = shares["val"] / shares_year_ago["val"] - 1.0
    runway_months = None
    if cash and ocf and ocf["val"] < 0:
        runway_months = (cash["val"] / abs(ocf["val"])) * 12.0 if ocf.get("fp") == "FY" else cash["val"] / (abs(ocf["val"]) / 3.0)
        # quarterly OCF is a 3-month figure when fp is Q1-Q3; 10-Q YTD is not always 3 months.
        # Use a conservative conversion: if form is 10-Q, treat the reported OCF as year-to-date only when fp is Q2/Q3.
        if ocf.get("form", "").startswith("10-Q") and ocf.get("fp") in {"Q2", "Q3"}:
            months = {"Q2": 6, "Q3": 9}[ocf["fp"]]
            runway_months = cash["val"] / (abs(ocf["val"]) / months)
        elif ocf.get("form", "").startswith("10-Q"):
            runway_months = cash["val"] / abs(ocf["val"]) * 3.0
        else:
            runway_months = cash["val"] / abs(ocf["val"]) * 12.0
    elif cash and ocf and ocf["val"] >= 0:
        runway_months = 999.0
    current_ratio = None
    if assets_current and liab_current and liab_current["val"]:
        current_ratio = assets_current["val"] / liab_current["val"]
    sic = str(submissions.get("sic") or "")
    name = submissions.get("name")
    return {
        "cik": cik10(cik),
        "name": name,
        "sic": sic,
        "sic_description": submissions.get("sicDescription"),
        "tickers": submissions.get("tickers") or [],
        "exchanges": submissions.get("exchanges") or [],
        "industry": industry_from_profile(sic, submissions.get("sicDescription"), name),
        "revenue": revenue,
        "revenue_year_ago": revenue_year_ago,
        "revenue_growth": revenue_growth,
        "cash": cash,
        "operating_cash_flow": ocf,
        "runway_months": runway_months,
        "current_ratio": current_ratio,
        "shares": shares,
        "dilution": dilution,
        "rpo": rpo,
        "filings_8k": recent_filings(submissions, as_of, {"8-K", "8-K/A"}, limit=8),
        "filings_10": recent_filings(submissions, as_of, {"10-K", "10-Q", "20-F"}, limit=4),
        "insiders": insider_purchases(submissions, as_of),
        "source_url": f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik10(cik)}.json",
    }
