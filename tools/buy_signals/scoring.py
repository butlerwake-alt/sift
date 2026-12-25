from __future__ import annotations

from typing import Any

from .util import finite


def _clamp(value: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, value))


def classify(score: float, model: dict[str, Any]) -> str:
    bands = model.get("classifications") or {}
    buy = bands.get("buy_signal") or [85, 100]
    watch = bands.get("watchlist") or [70, 84]
    monitoring = bands.get("monitoring") or [50, 69]
    if buy[0] <= score <= buy[1]:
        return "buy_signal"
    if watch[0] <= score <= watch[1]:
        return "watchlist"
    if monitoring[0] <= score <= monitoring[1]:
        return "monitoring"
    return "does_not_qualify"


def score_candidate(features: dict[str, Any], model: dict[str, Any], params: dict[str, Any]) -> dict[str, Any]:
    weights = model["weights"]
    screening = params["screening"]
    notes: dict[str, list[str]] = {key: [] for key in weights}

    tech = 0.0
    if features.get("industry"):
        tech += 8
        notes["technology_growth"].append(f"Industry mapped to {features['industry']}.")
    listed_years = finite(features.get("listed_years"))
    if listed_years is not None and listed_years <= screening["listed_within_years_preference"]:
        tech += 4
        notes["technology_growth"].append("Listed within the preferred five-year window.")
    mcap = finite(features.get("market_cap"))
    if mcap is not None and mcap <= screening["market_cap_usd_preference_max"]:
        tech += 4
        notes["technology_growth"].append("Market capitalization is inside the preferred sub-$500 million band.")
    growth = finite(features.get("revenue_growth"))
    if growth is not None and growth > 0.15:
        tech += 4
        notes["technology_growth"].append("Latest reported revenue is more than 15 percent above the year-ago figure.")
    elif growth is None:
        notes["technology_growth"].append("Revenue growth was not verified from a filing available on the score date.")
    tech = _clamp(tech, 0, weights["technology_growth"])

    revenue = 0.0
    rev = features.get("revenue") or {}
    rev_val = finite(rev.get("val") if isinstance(rev, dict) else None)
    if rev_val and rev_val > 0:
        revenue += 6
        notes["revenue_traction"].append("A positive revenue figure was verified from an SEC filing.")
    if growth is not None and growth >= 0.25:
        revenue += 8
        notes["revenue_traction"].append("Revenue growth is at least 25 percent versus the year-ago period.")
    elif growth is not None and growth > 0:
        revenue += 4
        notes["revenue_traction"].append("Revenue grew versus the year-ago period.")
    rpo = features.get("rpo") or {}
    if finite(rpo.get("val") if isinstance(rpo, dict) else None):
        revenue += 4
        notes["revenue_traction"].append("Remaining performance obligations were disclosed.")
    if features.get("filings_8k"):
        revenue += 2
        notes["revenue_traction"].append("A recent Form 8-K is on file.")
    revenue = _clamp(revenue, 0, weights["revenue_traction"])

    health = 0.0
    cash = finite((features.get("cash") or {}).get("val") if isinstance(features.get("cash"), dict) else None)
    runway = finite(features.get("runway_months"))
    current_ratio = finite(features.get("current_ratio"))
    ocf = finite((features.get("operating_cash_flow") or {}).get("val") if isinstance(features.get("operating_cash_flow"), dict) else None)
    dilution = finite(features.get("dilution"))
    if cash and cash > 0:
        health += 3
        notes["financial_health"].append("Cash was verified from an SEC filing.")
    if runway is not None and runway >= 18:
        health += 5
        notes["financial_health"].append("Cash runway is at least 18 months on the latest reported burn.")
    elif runway is not None and runway >= 12:
        health += 3
        notes["financial_health"].append("Cash runway is at least 12 months on the latest reported burn.")
    elif runway is not None:
        notes["financial_health"].append("Cash runway is under 12 months.")
    if current_ratio is not None and current_ratio >= 1.5:
        health += 4
        notes["financial_health"].append("Current ratio is at least 1.5.")
    elif current_ratio is not None and current_ratio >= 1.0:
        health += 2
        notes["financial_health"].append("Current ratio is at least 1.0.")
    if ocf is not None and ocf >= 0:
        health += 3
        notes["financial_health"].append("Operating cash flow is non-negative.")
    if dilution is not None and dilution > 0.20:
        health = max(0.0, health - 3)
        notes["financial_health"].append("Share count rose more than 20 percent versus the year-ago figure.")
    health = _clamp(health, 0, weights["financial_health"])

    contracts = 0.0
    eightk = features.get("filings_8k") or []
    descriptions = " ".join(str(item.get("description") or "") for item in eightk).lower()
    if eightk:
        contracts += 4
        notes["contracts_partnerships"].append("Recent Form 8-K filings were reviewed as public evidence.")
    if any(word in descriptions for word in ("contract", "agreement", "award", "partnership", "customer")):
        contracts += 6
        notes["contracts_partnerships"].append("An 8-K description mentions a contract, award, agreement, partnership, or customer.")
    if features.get("rpo"):
        contracts += 3
        notes["contracts_partnerships"].append("Disclosed remaining performance obligations support commercial backlog.")
    if not eightk:
        notes["contracts_partnerships"].append("No recent Form 8-K was available. Unverified news is not scored.")
    contracts = _clamp(contracts, 0, weights["contracts_partnerships"])

    valuation = 0.0
    price = finite(features.get("price"))
    if price is not None:
        notes["valuation"].append("Share price is recorded for screening only and is not treated as evidence of undervaluation.")
    sales = None
    if mcap and rev_val and rev_val > 0:
        sales = mcap / rev_val
        if sales <= 8:
            valuation += 6
            notes["valuation"].append("Market capitalization to latest revenue is 8 or lower.")
        elif sales <= 15:
            valuation += 3
            notes["valuation"].append("Market capitalization to latest revenue is 15 or lower.")
        else:
            notes["valuation"].append("Market capitalization to latest revenue is above 15.")
    else:
        notes["valuation"].append("A sales multiple could not be verified.")
    if mcap is not None and screening["market_cap_usd_min"] <= mcap <= screening["market_cap_usd_max"]:
        valuation += 4
        notes["valuation"].append("Market capitalization is inside the configured research band.")
    valuation = _clamp(valuation, 0, weights["valuation"])

    pv = 0.0
    mom = finite(features.get("momentum_6m"))
    vol_ratio = finite(features.get("unusual_volume_ratio"))
    adv = finite(features.get("avg_daily_dollar_volume"))
    if mom is not None and 0.0 < mom <= 0.80:
        pv += 4
        notes["price_volume"].append("Six-month price change is positive and not more than 80 percent.")
    elif mom is not None and mom > 0.80:
        notes["price_volume"].append("The stock has already risen more than 80 percent in six months.")
    if vol_ratio is not None and vol_ratio >= 1.8:
        pv += 3
        notes["price_volume"].append("Latest volume is at least 1.8 times the prior 20-session average.")
    if adv is not None and adv >= params["buy_gates"]["min_avg_daily_dollar_volume_usd"]:
        pv += 3
        notes["price_volume"].append("Average daily dollar volume meets the liquidity gate.")
    pv = _clamp(pv, 0, weights["price_volume"])

    insider = 0.0
    form4 = int(((features.get("insiders") or {}).get("form4_count") or 0))
    if form4:
        insider += 4
        notes["insider_institutional"].append("Recent Form 4 filings exist. Open-market purchase direction is not assumed from the form count alone.")
    else:
        notes["insider_institutional"].append("No recent Form 4 filing was found. Institutional 13F history is not scored in model v1.")
    insider = _clamp(insider, 0, weights["insider_institutional"])

    parts = {
        "technology_growth": round(tech, 2),
        "revenue_traction": round(revenue, 2),
        "financial_health": round(health, 2),
        "contracts_partnerships": round(contracts, 2),
        "valuation": round(valuation, 2),
        "price_volume": round(pv, 2),
        "insider_institutional": round(insider, 2),
    }
    total = round(sum(parts.values()), 2)
    classification = classify(total, model)
    gates = buy_gates(features, parts, total, params)
    if classification == "buy_signal" and not gates["passed"]:
        classification = "watchlist" if total >= 70 else classification
        if classification == "buy_signal":
            classification = "watchlist"
    return {
        "score": total,
        "parts": parts,
        "notes": notes,
        "classification": classification,
        "raw_classification": classify(total, model),
        "gates": gates,
        "model_version": model["model_version"],
        "model_status": model.get("status"),
    }


def buy_gates(features: dict[str, Any], parts: dict[str, float], score: float, params: dict[str, Any]) -> dict[str, Any]:
    gates_cfg = params["buy_gates"]
    reasons = []
    if score < gates_cfg["min_score"]:
        reasons.append("Score is below the buy-signal threshold.")
    if parts.get("financial_health", 0) < gates_cfg["min_financial_health"]:
        reasons.append("Financial-health score is below the minimum required for a buy signal.")
    adv = finite(features.get("avg_daily_dollar_volume"))
    if adv is None or adv < gates_cfg["min_avg_daily_dollar_volume_usd"]:
        reasons.append("Liquidity is missing or below the minimum average daily dollar volume.")
    if gates_cfg.get("require_verified_price") and finite(features.get("price")) is None:
        reasons.append("Price is not verified.")
    if gates_cfg.get("require_verified_market_cap") and finite(features.get("market_cap")) is None:
        reasons.append("Market capitalization is not verified.")
    if gates_cfg.get("require_sec_source") and not features.get("cik"):
        reasons.append("SEC identity is not verified.")
    if not (features.get("revenue") or features.get("cash") or features.get("filings_10")):
        reasons.append("Verified financial information is incomplete.")
    return {"passed": not reasons, "reasons": reasons}
