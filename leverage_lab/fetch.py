#!/usr/bin/env python3
"""Leverage Lab data loader. Free public data only: Binance USDT-M perp archives (data.binance.vision)
and, for the current month's funding only, OKX public funding-rate history. Paper research, no keys."""
import csv, io, json, os, sys, time, zipfile, urllib.request, datetime as dt
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.environ.get("LL_CACHE", os.path.join(HERE, "cache"))
BASE = "https://data.binance.vision/data/futures/um"
UA = {"User-Agent": "SIFT-leverage-lab/1.0 (paper research)"}

def _get(url, timeout=30):
    req = urllib.request.Request(url, headers=UA)
    for n in range(3):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code == 404: return None
            if n == 2: raise
        except Exception:
            if n == 2: raise
        time.sleep(1 + n * 2)

def _cached_zip(url, path, immutable=True):
    if os.path.exists(path) and immutable:
        with open(path, "rb") as f: return f.read()
    if os.path.exists(path + ".404") and immutable: return None
    b = _get(url)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if b is None:
        open(path + ".404", "w").close(); return None
    with open(path, "wb") as f: f.write(b)
    return b

def _rows(zbytes):
    if not zbytes: return []
    z = zipfile.ZipFile(io.BytesIO(zbytes))
    txt = z.read(z.namelist()[0]).decode()
    out = []
    for row in csv.reader(io.StringIO(txt)):
        if not row or not row[0][:1].isdigit(): continue
        out.append(row)
    return out

def months(start, end):
    y, m = start.year, start.month
    while (y, m) <= (end.year, end.month):
        yield y, m
        m += 1
        if m == 13: y, m = y + 1, 1

def _ms(t):
    t = int(float(t))
    return t // 1000 if t > 10**14 else t

def klines(sym, interval, start, end):
    """List of dicts t(ms),o,h,l,c,v for [start, end] dates (UTC). Monthly archives for finished months, daily zips after."""
    today = dt.datetime.now(dt.timezone.utc).date()
    jobs = []
    for y, m in months(start, end):
        last_complete = (y, m) < (today.year, today.month)
        if last_complete:
            jobs.append((f"{BASE}/monthly/klines/{sym}/{interval}/{sym}-{interval}-{y}-{m:02d}.zip",
                         os.path.join(CACHE, "klines", sym, interval, f"{y}-{m:02d}.zip"), True, (y, m)))
        else:
            d = dt.date(y, m, 1)
            while d.month == m and d <= min(end, today):
                jobs.append((f"{BASE}/daily/klines/{sym}/{interval}/{sym}-{interval}-{d.isoformat()}.zip",
                             os.path.join(CACHE, "klines", sym, interval, "daily", d.isoformat() + ".zip"), d < today - dt.timedelta(days=2), d))
                d += dt.timedelta(days=1)
    res = {}
    def run(j):
        url, path, imm, key = j
        b = _cached_zip(url, path, imm)
        if b is None and not imm and os.path.exists(path + ".404"): os.remove(path + ".404")
        return key, _rows(b)
    with ThreadPoolExecutor(8) as ex:
        for key, rows in ex.map(run, jobs): res[key] = rows
    bars = {}
    for rows in res.values():
        for r in rows:
            t = _ms(r[0]); bars[t] = dict(t=t, o=float(r[1]), h=float(r[2]), l=float(r[3]), c=float(r[4]), v=float(r[5]))
    s = int(dt.datetime(start.year, start.month, start.day, tzinfo=dt.timezone.utc).timestamp() * 1000)
    e = int((dt.datetime(end.year, end.month, end.day, tzinfo=dt.timezone.utc) + dt.timedelta(days=1)).timestamp() * 1000)
    return [bars[k] for k in sorted(bars) if s <= k < e]

OKX_ID = {"BTCUSDT": "BTC-USDT-SWAP", "ETHUSDT": "ETH-USDT-SWAP", "SOLUSDT": "SOL-USDT-SWAP", "XRPUSDT": "XRP-USDT-SWAP", "DOGEUSDT": "DOGE-USDT-SWAP"}

def _okx_funding(sym, since_ms):
    out, after = {}, None
    for _ in range(10):
        url = f"https://www.okx.com/api/v5/public/funding-rate-history?instId={OKX_ID[sym]}&limit=100" + (f"&after={after}" if after else "")
        b = _get(url)
        if not b: break
        data = json.loads(b).get("data") or []
        if not data: break
        for d in data:
            t = int(d["fundingTime"]); out[t] = float(d.get("realizedRate") or d["fundingRate"])
        after = min(int(d["fundingTime"]) for d in data)
        if after <= since_ms: break
    return out

def funding(sym, start, end):
    """Dict funding_time_ms -> rate. Binance monthly archives; the current month (not archived yet) from OKX."""
    today = dt.datetime.now(dt.timezone.utc).date()
    out, missing = {}, []
    for y, m in months(start, end):
        if (y, m) < (today.year, today.month):
            b = _cached_zip(f"{BASE}/monthly/fundingRate/{sym}/{sym}-fundingRate-{y}-{m:02d}.zip",
                            os.path.join(CACHE, "funding", sym, f"{y}-{m:02d}.zip"), True)
            for r in _rows(b): out.setdefault(round(_ms(r[0]) / 3600000) * 3600000, float(r[2]))
        else:
            missing.append((y, m))   # current month: not archived yet
    if missing:
        since = int(dt.datetime(missing[0][0], missing[0][1], 1, tzinfo=dt.timezone.utc).timestamp() * 1000)
        try:
            for t, v in _okx_funding(sym, since).items():
                t = round(t / 3600000) * 3600000
                if t >= since and t not in out: out[t] = v
        except Exception as e:
            print(f"funding: OKX fallback failed for {sym}: {e}", file=sys.stderr)
    return out

if __name__ == "__main__":
    a = klines("BTCUSDT", "1d", dt.date(2026, 11, 28), dt.date(2026, 12, 12))
    print(len(a), a[-1])
    f = funding("BTCUSDT", dt.date(2026, 11, 1), dt.date(2026, 12, 12))
    print(len(f), max(f))
