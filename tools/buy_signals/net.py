from __future__ import annotations

import json
import threading
import time
import urllib.error
import urllib.request
from typing import Any

from .paths import CACHE

UA_SEC = "SIFT research siftstrategy@gmail.com"
UA_YAHOO = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)
UA_DEFAULT = "Mozilla/5.0 (SIFT paper research; read-only)"

GAP = {
    "www.sec.gov": 0.15,
    "data.sec.gov": 0.15,
    "efts.sec.gov": 0.25,
    "query1.finance.yahoo.com": 0.2,
    "query2.finance.yahoo.com": 0.2,
    "www.nasdaqtrader.com": 0.3,
}
TRANSIENT = {408, 425, 429, 500, 502, 503, 504}

_last: dict[str, float] = {}
_lock = threading.Lock()


def _ua_for(url: str) -> str:
    host = url.split("/")[2]
    if "sec.gov" in host:
        return UA_SEC
    if "yahoo.com" in host:
        return UA_YAHOO
    return UA_DEFAULT


def http_bytes(url: str, tries: int = 5, timeout: int = 40) -> bytes:
    host = url.split("/")[2]
    last_err: Exception | None = None
    for attempt in range(tries):
        with _lock:
            slot = max(time.time(), _last.get(host, 0) + GAP.get(host, 0.2))
            _last[host] = slot
        wait = slot - time.time()
        if wait > 0:
            time.sleep(wait)
        req = urllib.request.Request(
            url,
            headers={
                "User-Agent": _ua_for(url),
                "Accept": "application/json,text/plain,*/*",
                "Accept-Encoding": "identity",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read()
        except urllib.error.HTTPError as err:
            last_err = err
            if err.code in (404, 410):
                raise
            if attempt == tries - 1 or (err.code not in TRANSIENT and attempt >= 1):
                raise
            time.sleep(2 ** attempt)
        except Exception as err:  # noqa: BLE001
            last_err = err
            if attempt == tries - 1:
                raise
            time.sleep(2 ** attempt)
    raise RuntimeError(f"request failed: {url}: {last_err}")


def http_json(url: str, **kwargs: Any) -> Any:
    return json.loads(http_bytes(url, **kwargs).decode("utf-8"))


def http_text(url: str, **kwargs: Any) -> str:
    return http_bytes(url, **kwargs).decode("utf-8", "replace")


_MEM: dict[str, tuple[float, object]] = {}


def cache_json(name: str, loader, max_age_sec: int = 6 * 3600):
    now = time.time()
    hit = _MEM.get(name)
    if hit and (now - hit[0]) < max_age_sec:
        return hit[1]
    CACHE.mkdir(parents=True, exist_ok=True)
    path = CACHE / name
    if path.exists() and (now - path.stat().st_mtime) < max_age_sec:
        data = json.loads(path.read_text(encoding="utf-8"))
        _MEM[name] = (now, data)
        return data
    data = loader()
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data), encoding="utf-8")
    tmp.replace(path)
    _MEM[name] = (now, data)
    return data
