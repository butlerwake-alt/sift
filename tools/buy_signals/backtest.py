"""Historical tests for SIFT Buy Signals. Results are computed, never typed in."""
from __future__ import annotations

import datetime as dt
import hashlib
import json
from typing import Any

from .fundamentals import (
    CASH_TAGS,
    OCF_TAGS,
    REVENUE_TAGS,
    fetch_companyfacts,
    latest_fact,
    prior_year_fact,
    shares_outstanding,
)
from .net import cache_json, http_json
from .paths import DATA
from .prices import (
    avg_dollar_volume,
    bars_from_chart,
    fetch_chart,
    max_drawdown,
    next_bar_after,
    trailing_return,
    unusual_volume_ratio,
)
from .util import finite, iso_now, read_json, write_json

HORIZONS = {
    "30d": 21,
    "90d": 63,
    "6m": 126,
    "1y": 252,
    "3y": 756,
    "5y": 1260,
    "10y": 2520,
}

WINNERS = ["NVDA", "AMD", "PLTR", "AXON", "SMCI", "AVGO", "AMAT", "ANET", "CRWD", "NOW", "ISRG", "MU", "KLAC", "LRCX", "SNPS", "CDNS"]
FAILURES = ["HYLN", "SPCE", "CLOV", "PLUG", "FCEL", "BLNK", "CHPT", "QS", "OPEN", "GOGO", "WKHS", "RIDE", "NKLA", "GOEV"]
STUDY = sorted(set(WINNERS + FAILURES + ["SOUN", "BBAI", "PATH", "AI", "IONQ", "RKLB"]))

RULES = {
    "momentum_6m": "Six-month price return above 20 percent, using only closes on or before the evaluation date.",
    "unusual_volume": "Evaluation-date volume at least 2 times the prior 20-session average.",
    "revenue_acceleration": "Latest SEC revenue filed on or before the evaluation date is at least 25 percent above the year-ago figure.",
    "financial_health": "Cash runway of at least 12 months or non-negative operating cash flow, from filings available on the evaluation date.",
        "low_dilution": "Share count not more than 10 percent above the year-ago figure, using filings available on the evaluation date. Missing share history fails the rule.",
    "combo_momo_health": "Momentum and financial-health rules both true.",
    "combo_revenue_health": "Revenue-acceleration and financial-health rules both true.",
    "model_v1_proxy": "Experimental proxy: momentum, liquidity, and verified financial health. Full live score needs current news fields that cannot be reconstructed historically.",
}


def _month_ends(bars: list[dict[str, Any]], start: str, end: str) -> list[str]:
    chosen = []
    last = None
    for row in bars:
        if row["date"] < start or row["date"] > end:
            continue
        month = row["date"][:7]
        if last and last[:7] != month:
            chosen.append(last)
        last = row["date"]
    if last:
        chosen.append(last)
    return chosen


def _forward(bars: list[dict[str, Any]], entry_idx: int, horizon: int, fee: float, slip: float) -> dict[str, Any] | None:
    if entry_idx >= len(bars):
        return None
    raw = finite(bars[entry_idx].get("open")) or finite(bars[entry_idx].get("close"))
    if raw is None or raw <= 0:
        return None
    entry = raw * (1.0 + slip) * (1.0 + fee)
    exit_idx = entry_idx + horizon
    if exit_idx >= len(bars):
        return {"complete": False, "entry": entry, "entry_date": bars[entry_idx]["date"]}
    exit_px = bars[exit_idx]["close"] * (1.0 - slip) * (1.0 - fee)
    path = [bars[i]["close"] for i in range(entry_idx, exit_idx + 1)]
    ret = exit_px / entry - 1.0
    return {
        "complete": True,
        "entry": entry,
        "exit": exit_px,
        "entry_date": bars[entry_idx]["date"],
        "exit_date": bars[exit_idx]["date"],
        "return": ret,
        "max_drawdown": max_drawdown(path),
        "win": ret > 0,
    }


def _bench_return(bars: list[dict[str, Any]], entry_date: str, exit_date: str) -> float | None:
    start = next((row["close"] for row in bars if row["date"] >= entry_date), None)
    end = None
    for row in bars:
        if row["date"] <= exit_date:
            end = row["close"]
        else:
            break
    if not start or not end:
        return None
    return end / start - 1.0


def _facts_as_of(cik: int | None, as_of: str) -> dict[str, Any]:
    if not cik:
        return {}
    try:
        blob = fetch_companyfacts(cik)
    except Exception:
        return {}
    revenue = latest_fact(blob, REVENUE_TAGS, as_of)
    prior = prior_year_fact(blob, revenue, REVENUE_TAGS, as_of)
    growth = None
    if revenue and prior and prior["val"]:
        growth = revenue["val"] / abs(prior["val"]) - 1.0
    shares = shares_outstanding(blob, as_of)
    prior_shares = prior_year_fact(blob, shares, ["CommonStockSharesOutstanding", "WeightedAverageNumberOfSharesOutstandingBasic"], as_of) if shares else None
    dilution = None
    if shares and prior_shares and prior_shares["val"]:
        dilution = shares["val"] / prior_shares["val"] - 1.0
    cash = latest_fact(blob, CASH_TAGS, as_of)
    ocf = latest_fact(blob, OCF_TAGS, as_of)
    return {
        "revenue": revenue,
        "revenue_growth": growth,
        "shares": shares,
        "dilution": dilution,
        "cash": cash,
        "operating_cash_flow": ocf,
    }


def _cik_map() -> dict[str, int]:
    payload = cache_json(
        "company_tickers.json",
        lambda: http_json("https://www.sec.gov/files/company_tickers.json"),
        max_age_sec=24 * 3600,
    )
    return {str(row["ticker"]).upper(): int(row["cik_str"]) for row in payload.values()}


def evaluate_rules(price_bars: list[dict[str, Any]], day: str, facts: dict[str, Any], params: dict[str, Any]) -> dict[str, bool]:
    mom = trailing_return(price_bars, day, 126)
    vol = unusual_volume_ratio(price_bars, day, 20)
    adv = avg_dollar_volume(price_bars, day, 20)
    growth = finite(facts.get("revenue_growth"))
    cash = finite((facts.get("cash") or {}).get("val") if isinstance(facts.get("cash"), dict) else None)
    ocf = finite((facts.get("operating_cash_flow") or {}).get("val") if isinstance(facts.get("operating_cash_flow"), dict) else None)
    health = bool(cash and cash > 0 and (ocf is None or ocf >= 0 or cash / max(abs(ocf), 1) >= 1))
    dilution = finite(facts.get("dilution"))
    dilution_ok = bool(dilution is not None and dilution <= 0.10)
    return {
        "momentum_6m": bool(mom is not None and mom > 0.20),
        "unusual_volume": bool(vol is not None and vol >= 2.0),
        "revenue_acceleration": bool(growth is not None and growth >= 0.25),
        "financial_health": health and (adv or 0) >= params["buy_gates"]["min_avg_daily_dollar_volume_usd"],
        "low_dilution": dilution_ok and bool(facts.get("shares")),
        "combo_momo_health": bool(mom is not None and mom > 0.20 and health),
        "combo_revenue_health": bool(growth is not None and growth >= 0.25 and health),
        "model_v1_proxy": bool(
            mom is not None
            and mom > 0.10
            and health
            and (adv or 0) >= params["buy_gates"]["min_avg_daily_dollar_volume_usd"]
        ),
    }


def summarize(trades: list[dict[str, Any]]) -> dict[str, Any]:
    complete = [item for item in trades if item.get("complete")]
    rets = [item["return"] for item in complete]
    dds = [item["max_drawdown"] for item in complete if item.get("max_drawdown") is not None]
    vs_qqq = [item["vs_qqq"] for item in complete if item.get("vs_qqq") is not None]
    vs_iwm = [item["vs_iwm"] for item in complete if item.get("vs_iwm") is not None]
    n = len(complete)
    return {
        "signals": len(trades),
        "complete": n,
        "incomplete": len(trades) - n,
        "win_rate": (sum(1 for item in complete if item["win"]) / n) if n else None,
        "failure_rate": (sum(1 for item in complete if not item["win"]) / n) if n else None,
        "average_return": (sum(rets) / n) if n else None,
        "median_return": (sorted(rets)[n // 2] if n else None),
        "max_drawdown": min(dds) if dds else None,
        "average_vs_qqq": (sum(vs_qqq) / len(vs_qqq)) if vs_qqq else None,
        "average_vs_iwm": (sum(vs_iwm) / len(vs_iwm)) if vs_iwm else None,
        "beat_qqq_rate": (sum(1 for item in vs_qqq if item > 0) / len(vs_qqq)) if vs_qqq else None,
    }


def run_backtest(params: dict[str, Any], force: bool = False) -> dict[str, Any]:
    out_path = DATA / "backtest.json"
    existing = read_json(out_path)
    rules_hash = hashlib.sha256(json.dumps({"rules": RULES, "study": STUDY, "horizons": HORIZONS}, sort_keys=True).encode()).hexdigest()
    if existing and existing.get("rules_hash") == rules_hash and not force:
        return existing

    fee = float(params["execution"]["fee_rate"])
    slip = float(params["execution"]["slippage_rate"])
    qqq = bars_from_chart(fetch_chart("QQQ", "max"))
    iwm = bars_from_chart(fetch_chart("IWM", "max"))
    cik_map = _cik_map()
    loaded = {}
    unavailable = []
    for ticker in STUDY:
        try:
            loaded[ticker] = bars_from_chart(fetch_chart(ticker, "max"))
        except Exception as err:  # noqa: BLE001
            unavailable.append({"ticker": ticker, "reason": str(err), "role": "winner" if ticker in WINNERS else "failure_or_other"})

    end = min(qqq[-1]["date"], dt.date.today().isoformat()) if qqq else dt.date.today().isoformat()
    start = "2012-01-01"
    split = "2020-01-01"
    calendar = _month_ends(qqq, start, end)

    results: dict[str, Any] = {}
    fact_cache: dict[tuple[str, str], dict[str, Any]] = {}
    for rule in RULES:
        results[rule] = {"in_sample": {}, "out_of_sample": {}, "full": {}}
        buckets = {"in_sample": [], "out_of_sample": [], "full": []}
        trades_by_h = {period: {h: [] for h in HORIZONS} for period in buckets}
        for day in calendar:
            period = "in_sample" if day < split else "out_of_sample"
            for ticker, bars in loaded.items():
                idx = next((i for i, row in enumerate(bars) if row["date"] == day), None)
                if idx is None:
                    # use last bar on or before day
                    prior = [i for i, row in enumerate(bars) if row["date"] <= day]
                    if not prior:
                        continue
                    idx = prior[-1]
                    day_used = bars[idx]["date"]
                else:
                    day_used = day
                facts = fact_cache.setdefault((ticker, day_used), _facts_as_of(cik_map.get(ticker), day_used))
                flags = evaluate_rules(bars, day_used, facts, params)
                if not flags.get(rule):
                    continue
                entry_bar = next_bar_after(bars, day_used)
                if not entry_bar:
                    continue
                entry_idx = bars.index(entry_bar)
                for horizon, sessions in HORIZONS.items():
                    fwd = _forward(bars, entry_idx, sessions, fee, slip)
                    if not fwd:
                        continue
                    trade = {"ticker": ticker, "signal_date": day_used, **fwd}
                    if fwd.get("complete"):
                        qret = _bench_return(qqq, fwd["entry_date"], fwd["exit_date"])
                        iret = _bench_return(iwm, fwd["entry_date"], fwd["exit_date"])
                        trade["qqq_return"] = qret
                        trade["iwm_return"] = iret
                        trade["vs_qqq"] = (fwd["return"] - qret) if qret is not None else None
                        trade["vs_iwm"] = (fwd["return"] - iret) if iret is not None else None
                    trades_by_h[period][horizon].append(trade)
                    trades_by_h["full"][horizon].append(trade)
        for period in ("in_sample", "out_of_sample", "full"):
            results[rule][period] = {horizon: summarize(trades_by_h[period][horizon]) for horizon in HORIZONS}

    payload = {
        "generated_at": iso_now(),
        "label": "Historical backtest, not forward results",
        "rules_hash": rules_hash,
        "model_version_tested": "v1",
        "active_model_unchanged": True,
        "in_sample_end": "2019-12-31",
        "out_of_sample_start": split,
        "evaluation": "Month-end dates. Features use only prices and filings available on the evaluation date. Entry is the next session open plus costs.",
        "costs": params["execution"],
        "benchmarks": params["benchmarks"],
        "study_universe": {
            "winners": WINNERS,
            "failures_requested": FAILURES,
            "loaded": sorted(loaded),
            "unavailable": unavailable,
        },
        "survivorship_note": (
            " several requested bankrupt or delisted tickers returned no price history from the public chart source. "
            "Those names are listed under unavailable and are not replaced with invented prices. Failure rates therefore still carry residual survivorship bias."
        ).strip(),
        "untested_live_fields": [
            "commercial contracts reconstructed from historical 8-K text",
            "government contract awards",
            "patent grants",
            "institutional 13F accumulation",
            "open-market insider purchase direction",
        ],
        "rules": RULES,
        "results": results,
        "lookahead_controls": [
            "Price and volume windows end on the evaluation date.",
            "SEC facts are used only when the filing date is on or before the evaluation date.",
            "Entry uses the next session open, not the signal-day close.",
        ],
    }
    write_json(out_path, payload)
    return payload
