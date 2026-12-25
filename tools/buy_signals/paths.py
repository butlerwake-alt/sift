from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data" / "buy_signals"
CACHE = Path(os.environ.get("BUY_SIGNALS_CACHE", "/tmp/sift_buy_signals_cache"))
REGISTRY = DATA / "registry"
CHARTS = DATA / "charts"
MODELS = DATA / "models"
PARAMETERS = DATA / "parameters.json"
