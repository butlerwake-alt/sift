"""Refresh SIFT's public, USD daily closing-price snapshot."""
import json
import math
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

ASSETS = {
    "SPY": ("S&P 500 ETF", "etf"),
    "QQQ": ("Nasdaq-100 ETF", "etf"),
    "DIA": ("Dow Jones ETF", "etf"),
    "IWM": ("Russell 2000 ETF", "etf"),
    "AAPL": ("Apple", "stocks"),
    "MSFT": ("Microsoft", "stocks"),
    "NVDA": ("Nvidia", "stocks"),
    "AMZN": ("Amazon", "stocks"),
    "GOOGL": ("Alphabet", "stocks"),
    "TSLA": ("Tesla", "stocks"),
    "BTC": ("Bitcoin", "crypto"),
    "ETH": ("Ethereum", "crypto"),
    "SOL": ("Solana", "crypto"),
    "XRP": ("XRP", "crypto"),
    "DOGE": ("Dogecoin", "crypto"),
}
DESTINATION = Path(__file__).resolve().parents[1] / "data" / "markets.json"


def fetch_json(url):
    request = Request(url, headers={"User-Agent": "Mozilla/5.0", "Accept": "application/json"})
    with urlopen(request, timeout=15) as response:
        return json.load(response)


def closes(symbol, kind, now):
    if kind == "crypto":
        url = f"https://api.exchange.coinbase.com/products/{symbol}-USD/candles?granularity=86400"
        rows = fetch_json(url)
        points = [(datetime.fromtimestamp(row[0], timezone.utc).date(), row[4]) for row in rows]
        # Coinbase timestamps the opening of each UTC day. Skip incomplete days.
        cutoff = now.date() - timedelta(days=1)
    else:
        today = now.astimezone(ZoneInfo("America/New_York")).date()
        query = urlencode({"assetclass": kind, "fromdate": today - timedelta(days=100),
                           "todate": today, "limit": 100})
        url = f"https://api.nasdaq.com/api/quote/{symbol}/historical?{query}"
        payload = fetch_json(url)["data"]
        if payload["symbol"] != symbol:
            raise ValueError("unexpected Nasdaq symbol")
        rows = payload["tradesTable"]["rows"]
        points = [(datetime.strptime(row["date"], "%m/%d/%Y").date(),
                   float(row["close"].replace("$", "").replace(",", ""))) for row in rows]
        cutoff = today
    valid = {day.isoformat(): price for day, price in points
             if cutoff - timedelta(days=95) <= day <= cutoff and math.isfinite(price) and price > 0}
    if len(valid) < 2:
        raise ValueError("too few closing prices")
    return sorted(valid.items())


def append_verified(symbol, kind, points, now):
    """Extend only from an overlapping close through completed NYSE sessions."""
    if kind == "crypto" or not points:
        return points
    from exchange_calendars import get_calendar
    sessions = get_calendar("XNYS").schedule["close"]
    days = [str(d.date()) for d in sessions.index[sessions + timedelta(minutes=30) <= now]
            if str(d.date()) >= points[-1][0]]
    if len(days) < 2 or days[0] != points[-1][0]:
        return points
    kind_code = "e" if kind == "etf" else "s"
    url = f"https://api.stockanalysis.com/api/symbol/{kind_code}/{symbol}/history?range=2Y"
    rows = fetch_json(url)["data"]
    price = {r["t"]:float(r["c"]) for r in rows}
    if len(price) != len(rows) or not all(d in price and math.isfinite(price[d]) and price[d]>0 for d in days):
        raise ValueError("incomplete backup prices")
    if abs(price[days[0]] - points[-1][1]) > .011:
        raise ValueError("backup disagrees with last close")
    # A second vendor must confirm each added raw close. Never backfill a disagreement.
    chart = fetch_json(f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}?range=1mo&interval=1d")["chart"]["result"][0]
    if chart["meta"]["symbol"] != symbol or chart["meta"]["dataGranularity"] != "1d":
        raise ValueError("unexpected backup instrument")
    check = {datetime.fromtimestamp(t, timezone.utc).date().isoformat(): c for t, c in
             zip(chart["timestamp"], chart["indicators"]["quote"][0]["close"], strict=True)}
    if any(check.get(d) is None or not math.isfinite(check[d]) or round(check[d], 2) != round(price[d], 2)
           for d in days[1:]):
        raise ValueError("backup prices disagree")
    return [*points, *[(d, price[d]) for d in days[1:]]][-96:]


def main():
    previous = json.loads(DESTINATION.read_text()) if DESTINATION.exists() else {"assets": {}}
    now = datetime.now(timezone.utc)
    assets = {}
    with ThreadPoolExecutor(max_workers=5) as pool:
        requests = {symbol: pool.submit(closes, symbol, kind, now)
                    for symbol, (_, kind) in ASSETS.items()}
        for symbol, request in requests.items():
            name, kind = ASSETS[symbol]
            prior = previous["assets"].get(symbol, {})
            points = prior.get("points", [])
            try:
                incoming = request.result()
                if points and incoming[-1][0] < points[-1][0]:
                    raise ValueError("provider returned an older close")
                points = incoming
            except Exception as error:
                print(f"{symbol}: keeping previous closes ({error})")

            assets[symbol] = {"name": name, "kind": kind, "points": points}
    with ThreadPoolExecutor(max_workers=4) as pool:
        backups = {s:pool.submit(append_verified, s, a["kind"], a["points"], now)
                   for s, a in assets.items() if a["kind"] != "crypto"}
        for symbol, job in backups.items():
            try:
                assets[symbol]["points"] = job.result()
            except Exception as error:
                print(f"{symbol}: backup unavailable ({error})")
    if not any(asset["points"] for asset in assets.values()):
        raise SystemExit("No market data available")
    temporary = DESTINATION.with_suffix(".tmp")
    temporary.write_text(json.dumps({"assets": assets}, indent=2) + "\n")
    temporary.replace(DESTINATION)


if __name__ == "__main__":
    main()
