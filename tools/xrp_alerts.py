#!/usr/bin/env python3
"""Record public XRP balance observations and publish source-linked alerts."""

from datetime import date, datetime, timedelta, timezone
import json
from pathlib import Path
import re
from urllib.request import Request, urlopen

DATA = Path(__file__).resolve().parents[1] / "data"
SCAN = "https://api.xrpscan.com/api/v1"
BITWISE = "https://www.bitwiseetfs.com/single-asset/xrp"
DROPS = 1_000_000
VENUES = {"Binance", "Bitstamp", "Kraken", "Coinbase", "Bitfinex", "Upbit"}


def fetch(url):
    request = Request(url, headers={"User-Agent": "SIFT XRP research monitor"})
    with urlopen(request, timeout=20) as response:
        return response.read().decode()


def ledger_snapshot():
    rows = json.loads(fetch(f"{SCAN}/balances"))
    labels = {row["account"]: row["name"] for row in json.loads(fetch(f"{SCAN}/names/well-known"))}
    if len(rows) < 5000 or len(labels) < 100:
        raise ValueError("Incomplete XRPScan response")
    wallets = {}
    exchanges = {}
    for row in rows:
        address = row["account"]
        balance = int(row["balance"]) // DROPS
        name = (row.get("name") or {}).get("name") or labels.get(address)
        if name in VENUES:
            exchanges[address] = [name, balance]
        if not name and not row.get("escrow") and 500_000 <= balance <= 150_000_000:
            wallets[address] = balance
    return {"wallets": wallets, "exchanges": exchanges}


def fund_snapshot():
    page = fetch(BITWISE).replace(r'\"', '"')
    match = re.search(r'"holdings":(\{"asOfDate":"[^"]+","basket":\[.*?\]\})', page)
    if not match:
        raise ValueError("Bitwise holdings were not found")
    data = json.loads(match[1])
    day = date.fromisoformat(data["asOfDate"])
    units = next(int(item["assetInTrust"]) for item in data["basket"] if item["ticker"] == "XRP")
    if units <= 0:
        raise ValueError("Invalid Bitwise XRP holdings")
    return day.isoformat(), units


def ledger_alerts(history, day):
    latest = history[day.isoformat()]
    for window in (7, 30):
        old = history.get((day - timedelta(days=window)).isoformat())
        if old is None:
            continue

        # Fix membership at the start of the window. Compare only addresses
        # visible and unlabeled in both observations.
        before, after = old["wallets"], latest["wallets"]
        cohort = [address for address in before.keys() & after.keys()
                  if 1_000_000 <= before[address] < 100_000_000]
        changes = sorted(((after[a] - before[a], a) for a in cohort), reverse=True)
        net = sum(delta for delta, _ in changes)
        sizable_gains = [(delta, a) for delta, a in changes if delta >= 1_000_000]
        if net >= 10_000_000 and len(sizable_gains) >= 3:
            yield {
                "type": f"wallets-{window}", "title": "Large-wallet balances rose",
                "detail": (f"Matched unlabeled addresses gained {net:,} XRP net over {window} days. "
                           f"{len(sizable_gains)} addresses added at least 1 million XRP each. "
                           "Wallet ownership and purchase activity are unknown."),
                "links": [[f"Wallet {a[:8]}… (+{delta:,} XRP)", f"https://xrpscan.com/account/{a}"]
                          for delta, a in sizable_gains[:3]],
            }

        before, after = old["exchanges"], latest["exchanges"]
        changes = {}
        for address in before.keys() & after.keys():
            venue, balance = after[address]
            if before[address][0] == venue:
                changes[venue] = changes.get(venue, 0) + balance - before[address][1]
        falling = [venue for venue, change in sorted(changes.items()) if change <= -1_000_000]
        net = sum(changes.values())
        if len(falling) >= 2 and net <= -10_000_000:
            yield {
                "type": f"exchanges-{window}", "title": "Tracked exchange balances fell",
                "detail": (f"Matched exchange addresses lost {-net:,} XRP net over {window} days. "
                           f"Declines included {', '.join(falling)}. "
                           "The sample covers labeled addresses present in both snapshots."),
                "links": [["XRPScan balance data", "https://docs.xrpscan.com/api-documentation/balance/balances"]],
            }


def load(path, default):
    return json.loads(path.read_text()) if path.exists() else default


def save(path, data):
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(data, separators=(",", ":"), sort_keys=True) + "\n")
    temporary.replace(path)


def main():
    today = datetime.now(timezone.utc).date()
    day = today.isoformat()
    timestamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
    state_path = DATA / "xrp_alert_history.json"
    feed_path = DATA / "xrp_alerts.json"
    state = load(state_path, {"ledger": {}, "fund": {}})
    feed = load(feed_path, {"alerts": [], "sources": {}, "active": {}})
    alerts = []

    try:
        observation = ledger_snapshot()
        history = state["ledger"]
        new_snapshot = observation != history.get(max(history, default=""))
        if new_snapshot:
            history[day] = observation
            feed["sources"]["ledger"] = timestamp
            matches = list(ledger_alerts(history, today))
            previous = set(feed["active"].get("ledger", []))
            alerts.extend((day, event) for event in matches if event["type"] not in previous)
            feed["active"]["ledger"] = [event["type"] for event in matches]
    except (OSError, ValueError, TypeError, KeyError) as error:
        print(f"XRPScan refresh skipped: {error}")

    try:
        fund_day, units = fund_snapshot()
        history = state["fund"]
        previous_day = max(history, default="")
        if fund_day > previous_day and fund_day <= day:
            if previous_day and units - history[previous_day] >= 1_000_000:
                alerts.append((fund_day, {
                    "type": "bitwise", "title": "Bitwise XRP ETF holdings rose",
                    "detail": (f"The fund reported {units:,} XRP as of {fund_day}, up "
                               f"{units - history[previous_day]:,} XRP since {previous_day}."),
                    "links": [["Bitwise fund holdings", BITWISE]],
                }))
            history[fund_day] = units
            feed["sources"]["fund"] = fund_day
    except (OSError, ValueError, TypeError, KeyError, StopIteration) as error:
        print(f"Bitwise refresh skipped: {error}")

    existing = {event["id"]: event for event in feed["alerts"]}
    for source_day, event in alerts:
        key = f"{event['type']}:{source_day}"
        existing.setdefault(key, {**event, "id": key, "observed_at": timestamp})
    feed["alerts"] = sorted(existing.values(), key=lambda event: event["observed_at"], reverse=True)[:40]
    for key in state:
        state[key] = {d: value for d, value in state[key].items()
                      if d >= (today - timedelta(days=35)).isoformat()}
    save(state_path, state)
    save(feed_path, feed)


if __name__ == "__main__":
    main()
