from __future__ import annotations

import datetime as dt
from typing import Any
from urllib.parse import urlencode

from .net import cache_json, http_json
from .util import finite


def _chart_url(symbol: str, range_: str = "max") -> str:
    # range=max with interval=1d is downsampled by Yahoo to monthly bars.
    # period1/period2 keeps daily bars, which the backtest requires.
    if range_ == "max":
        query = urlencode(
            {
                "interval": "1d",
                "period1": 0,
                "period2": 4102444800,
                "events": "div,split",
                "includeAdjustedClose": "true",
            }
        )
    else:
        query = urlencode(
            {
                "interval": "1d",
                "range": range_,
                "events": "div,split",
                "includeAdjustedClose": "true",
            }
        )
    return f"https://query2.finance.yahoo.com/v8/finance/chart/{symbol}?{query}"


def fetch_chart(symbol: str, range_: str = "max", max_age_sec: int = 6 * 3600) -> dict[str, Any]:
    def loader():
        payload = http_json(_chart_url(symbol, range_))
        result = ((payload.get("chart") or {}).get("result") or [None])[0]
        if not result:
            raise RuntimeError(f"no chart for {symbol}")
        return result

    safe = symbol.replace("/", "_")
    return cache_json(f"chart_daily_{safe}_{range_}.json", loader, max_age_sec=max_age_sec)


def bars_from_chart(chart: dict[str, Any]) -> list[dict[str, Any]]:
    stamps = chart.get("timestamp") or []
    quote = ((chart.get("indicators") or {}).get("quote") or [{}])[0]
    adj = ((chart.get("indicators") or {}).get("adjclose") or [{}])[0].get("adjclose") or []
    opens = quote.get("open") or []
    highs = quote.get("high") or []
    lows = quote.get("low") or []
    closes = quote.get("close") or []
    volumes = quote.get("volume") or []
    rows = []
    for i, stamp in enumerate(stamps):
        close = finite(closes[i] if i < len(closes) else None)
        if close is None or close <= 0:
            continue
        day = dt.datetime.fromtimestamp(stamp, dt.timezone.utc).date().isoformat()
        rows.append(
            {
                "date": day,
                "open": finite(opens[i] if i < len(opens) else None),
                "high": finite(highs[i] if i < len(highs) else None),
                "low": finite(lows[i] if i < len(lows) else None),
                "close": close,
                "adjclose": finite(adj[i] if i < len(adj) else None) or close,
                "volume": finite(volumes[i] if i < len(volumes) else None) or 0.0,
            }
        )
    return rows


def splits_from_chart(chart: dict[str, Any]) -> list[dict[str, Any]]:
    events = ((chart.get("events") or {}).get("splits") or {})
    out = []
    for item in events.values():
        stamp = item.get("date")
        if not stamp:
            continue
        numer = finite(item.get("numerator")) or 1.0
        denom = finite(item.get("denominator")) or 1.0
        if denom == 0:
            continue
        out.append(
            {
                "date": dt.datetime.fromtimestamp(stamp, dt.timezone.utc).date().isoformat(),
                "ratio": numer / denom,
            }
        )
    out.sort(key=lambda row: row["date"])
    return out


def split_factor_after(splits: list[dict[str, Any]], entry_date: str) -> float:
    factor = 1.0
    for item in splits:
        if item["date"] > entry_date:
            factor *= item["ratio"]
    return factor


def meta_snapshot(chart: dict[str, Any]) -> dict[str, Any]:
    meta = chart.get("meta") or {}
    first = meta.get("firstTradeDate")
    listed = None
    if first:
        listed = dt.datetime.fromtimestamp(int(first), dt.timezone.utc).date().isoformat()
    price = finite(meta.get("regularMarketPrice"))
    volume = finite(meta.get("regularMarketVolume"))
    return {
        "symbol": meta.get("symbol"),
        "name": meta.get("longName") or meta.get("shortName"),
        "instrument_type": meta.get("instrumentType"),
        "exchange": meta.get("exchangeName"),
        "exchange_name": meta.get("fullExchangeName"),
        "currency": meta.get("currency"),
        "price": price,
        "volume": volume,
        "listed_on": listed,
        "regular_market_time": meta.get("regularMarketTime"),
    }


def bar_on_or_before(bars: list[dict[str, Any]], day: str) -> dict[str, Any] | None:
    chosen = None
    for row in bars:
        if row["date"] <= day:
            chosen = row
        else:
            break
    return chosen


def next_bar_after(bars: list[dict[str, Any]], day: str) -> dict[str, Any] | None:
    for row in bars:
        if row["date"] > day:
            return row
    return None


def trailing_return(bars: list[dict[str, Any]], day: str, lookback: int) -> float | None:
    window = [row for row in bars if row["date"] <= day]
    if len(window) <= lookback:
        return None
    start = window[-1 - lookback]["close"]
    end = window[-1]["close"]
    if not start:
        return None
    return end / start - 1.0


def avg_dollar_volume(bars: list[dict[str, Any]], day: str, lookback: int = 20) -> float | None:
    window = [row for row in bars if row["date"] <= day][-lookback:]
    if len(window) < max(5, lookback // 2):
        return None
    values = [row["close"] * row["volume"] for row in window if row["close"] and row["volume"]]
    if not values:
        return None
    return sum(values) / len(values)


def unusual_volume_ratio(bars: list[dict[str, Any]], day: str, lookback: int = 20) -> float | None:
    window = [row for row in bars if row["date"] <= day]
    if len(window) < lookback + 1:
        return None
    latest = window[-1]["volume"]
    prior = [row["volume"] for row in window[-1 - lookback : -1] if row["volume"]]
    if not prior or not latest:
        return None
    avg = sum(prior) / len(prior)
    if avg <= 0:
        return None
    return latest / avg


def max_drawdown(values: list[float]) -> float | None:
    if not values:
        return None
    peak = values[0]
    worst = 0.0
    for value in values:
        peak = max(peak, value)
        if peak > 0:
            worst = min(worst, value / peak - 1.0)
    return worst


def max_gain(values: list[float], entry: float) -> float | None:
    if not values or not entry:
        return None
    return max(values) / entry - 1.0
