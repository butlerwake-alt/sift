from __future__ import annotations

import datetime as dt
import hashlib
import json
import math
import re
from pathlib import Path
from typing import Any
from urllib.parse import urlparse
from zoneinfo import ZoneInfo

NY = ZoneInfo("America/New_York")
TICKER_RE = re.compile(r"^[A-Z][A-Z0-9.\-]{0,9}$")


def now_ny() -> dt.datetime:
    return dt.datetime.now(NY)


def iso_now() -> str:
    return now_ny().isoformat(timespec="seconds")


def parse_date(value: str | None) -> dt.date | None:
    if not value:
        return None
    text = str(value)[:10]
    try:
        return dt.date.fromisoformat(text)
    except ValueError:
        return None


def read_json(path: Path, default: Any = None) -> Any:
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(path)


def finite(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(number):
        return None
    return number


def pct_change(new: float | None, old: float | None) -> float | None:
    if new is None or old is None or old == 0:
        return None
    return new / old - 1.0


def sha16(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def signal_id(ticker: str, signal_date: str, model_version: str) -> str:
    digest = sha16(f"{ticker}|{signal_date}|{model_version}|buy")[:8]
    return f"sbs_{signal_date.replace('-', '')}_{ticker}_{digest}"


def https_url_ok(url: str, blocked_hosts: list[str] | None = None) -> bool:
    try:
        parsed = urlparse(url)
    except Exception:
        return False
    if parsed.scheme != "https" or not parsed.hostname:
        return False
    if parsed.username or parsed.password or parsed.port:
        return False
    host = parsed.hostname.lower()
    if host in {"localhost", "127.0.0.1"} or host.endswith(".local"):
        return False
    for blocked in blocked_hosts or []:
        if host == blocked or host.endswith("." + blocked):
            return False
    return True


def is_social_host(url: str, blocked_hosts: list[str]) -> bool:
    try:
        host = (urlparse(url).hostname or "").lower()
    except Exception:
        return True
    return any(host == item or host.endswith("." + item) for item in blocked_hosts)
