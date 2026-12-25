from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))

from tools.buy_signals.importer import validate_payload
from tools.buy_signals.performance import _return_from_entry, build_portfolios
from tools.buy_signals.prices import max_drawdown, split_factor_after
from tools.buy_signals.scoring import classify, score_candidate
from tools.buy_signals.util import https_url_ok, read_json, signal_id

PARAMS = read_json(HERE / "data" / "buy_signals" / "parameters.json")
MODEL = read_json(HERE / "data" / "buy_signals" / "models" / "v1.json")


def test_classification_bands():
    assert classify(85, MODEL) == "buy_signal"
    assert classify(70, MODEL) == "watchlist"
    assert classify(50, MODEL) == "monitoring"
    assert classify(49.9, MODEL) == "does_not_qualify"


def test_low_price_is_not_undervaluation():
    features = {
        "industry": "artificial_intelligence",
        "listed_years": 2,
        "market_cap": 120_000_000,
        "price": 2.5,
        "revenue": {"val": 10_000_000},
        "revenue_growth": 0.3,
        "cash": {"val": 40_000_000},
        "runway_months": 24,
        "current_ratio": 2.0,
        "operating_cash_flow": {"val": -5_000_000},
        "avg_daily_dollar_volume": 1_000_000,
        "momentum_6m": 0.2,
        "unusual_volume_ratio": 2.0,
        "cik": 1,
        "filings_10": [{"form": "10-Q"}],
        "filings_8k": [],
        "insiders": {"form4_count": 0},
    }
    scored = score_candidate(features, MODEL, PARAMS)
    assert "undervaluation" in " ".join(scored["notes"]["valuation"]).lower() or "not treated as evidence of undervaluation" in " ".join(scored["notes"]["valuation"])
    cheap = dict(features)
    cheap["price"] = 1.0
    scored_cheap = score_candidate(cheap, MODEL, PARAMS)
    assert scored_cheap["parts"]["valuation"] == scored["parts"]["valuation"]


def test_buy_requires_financial_health_gate():
    features = {
        "industry": "artificial_intelligence",
        "listed_years": 2,
        "market_cap": 120_000_000,
        "price": 4.0,
        "revenue": {"val": 20_000_000},
        "revenue_growth": 0.4,
        "cash": {"val": 1_000_000},
        "runway_months": 3,
        "current_ratio": 0.6,
        "operating_cash_flow": {"val": -8_000_000},
        "avg_daily_dollar_volume": 2_000_000,
        "momentum_6m": 0.3,
        "cik": 1,
        "filings_10": [{"form": "10-Q"}],
        "filings_8k": [{"description": "customer contract award"}],
        "insiders": {"form4_count": 2},
        "rpo": {"val": 5_000_000},
    }
    scored = score_candidate(features, MODEL, PARAMS)
    assert scored["gates"]["passed"] is False
    assert scored["classification"] != "buy_signal"


def test_import_rejects_social_only_and_unknown_fields():
    payload = {
        "schema_version": 1,
        "source": "chatgpt_early_ai_stock_alerts",
        "ticker": "TEST",
        "company": "Test Co",
        "industry": "artificial_intelligence",
        "signal_type": "buy",
        "opportunity_score": 90,
        "reason": "Example",
        "sources": [{"label": "post", "url": "https://x.com/example/status/1"}],
        "risks": ["Example risk"],
    }
    errors = validate_payload(payload, PARAMS)
    assert errors
    payload["sources"] = [{"label": "10-Q", "url": "https://www.sec.gov/Archives/edgar/data/1/x.htm"}]
    payload["secret"] = "nope"
    errors = validate_payload(payload, PARAMS)
    assert any("unknown fields" in item for item in errors)
    payload.pop("secret")
    assert validate_payload(payload, PARAMS) == []


def test_https_source_rules():
    assert https_url_ok("https://www.sec.gov/x")
    assert not https_url_ok("http://www.sec.gov/x")
    assert not https_url_ok("https://user:pass@www.sec.gov/x")


def test_returns_and_splits():
    assert abs(_return_from_entry(12, 10, 1) - 0.2) < 1e-9
    assert abs(_return_from_entry(6, 10, 2) - 0.2) < 1e-9
    assert split_factor_after([{"date": "2024-01-02", "ratio": 2}], "2024-01-01") == 2
    assert max_drawdown([10, 12, 9, 11]) == 9 / 12 - 1


def test_empty_portfolio_stays_at_starting_cash():
    port = build_portfolios(PARAMS, {"signals": {}})
    assert port["restricted"]["equity"] == 10000
    assert port["restricted"]["total_return"] == 0.0


def test_signal_id_stable():
    assert signal_id("SOUN", "2026-12-24", "v1") == signal_id("SOUN", "2026-12-24", "v1")


def test_homepage_card_and_pages_exist():
    home = (HERE / "index.html").read_text(encoding="utf-8")
    assert 'id="buy-signals-home"' in home
    assert "SIFT Buy Signals" in home
    assert (HERE / "buy-signals.html").exists()
    assert (HERE / "buy-signal.html").exists()
    chrome = (HERE / "site-chrome.js").read_text(encoding="utf-8")
    assert "buy-signals.html" in chrome
