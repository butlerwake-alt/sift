#!/usr/bin/env python3
"""Render the page-specific 1200x630 share images in assets/og/ with headless Chrome.

The images carry titles and a decorative motif only: no figures, so they never go stale.
Re-run after changing a title:  python3 tools/make_og_images.py
Needs google-chrome (or chromium) on PATH.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "assets" / "og"

PAGES = {
    "follow_money": {
        "kicker": "Follow the Money",
        "title": "Which disclosed trades paid off?",
        "sub": "Prices after public trades and filings, with the lag between them. Price-based estimates, not advice.",
        "motif": "M20,150 L90,120 L150,135 L220,80 L290,95 L360,40 L420,55",
        "marks": [(150, 135, "#3dce86"), (290, 95, "#8eb6ff"), (360, 40, "#e6b325")],
    },
    "replay": {
        "kicker": "Bot Trade Replay",
        "title": "Tap every simulated buy and sell",
        "sub": "The rule that fired, the fill, and the benchmark over the same dates. Forward test and backtest. Paper only.",
        "motif": "M20,160 L70,140 L120,150 L180,100 L240,115 L300,60 L360,75 L420,30",
        "marks": [(70, 140, "#3dce86"), (120, 150, "#ff6b7a"), (240, 115, "#3dce86"), (300, 60, "#ff6b7a")],
    },
    "journal": {
        "kicker": "Experiment Journal",
        "title": "Why each experiment was picked",
        "sub": "When rules were frozen, what the backtest assumed, and how it did. Failures stay on the list.",
        "motif": "M20,60 L80,70 L140,90 L200,85 L260,120 L320,135 L380,150 L420,155",
        "marks": [(80, 70, "#8eb6ff"), (200, 85, "#e6b325"), (320, 135, "#ff6b7a")],
    },
}

TEMPLATE = """<!doctype html><html><head><meta charset="utf-8"><style>
html,body{{margin:0;width:1200px;height:630px;background:#060a11;color:#e8eef7;font-family:"IBM Plex Sans","Segoe UI",Arial,sans-serif}}
.wrap{{box-sizing:border-box;width:1200px;height:630px;padding:64px 72px;border-top:10px solid #0b4a56;display:flex;flex-direction:column;justify-content:space-between;
background:radial-gradient(900px 420px at 85% 15%,rgba(94,176,255,.16),transparent 70%),#060a11}}
.brand{{display:flex;align-items:center;gap:18px;font-weight:700;letter-spacing:.2em;font-size:26px;color:#e8eef7}}
.mark{{width:54px;height:54px;border-radius:14px;background:#0b4a56;display:flex;align-items:center;justify-content:center;font:700 34px Georgia,serif;color:#f6e9c8}}
.kicker{{font-size:26px;letter-spacing:.16em;text-transform:uppercase;color:#93a4ba;font-weight:600;margin-bottom:14px}}
h1{{font-size:72px;line-height:1.05;margin:0 0 20px;letter-spacing:-.02em;max-width:760px}}
p{{margin:0;font-size:30px;line-height:1.35;color:#c4d0df;max-width:700px}}
.chart{{position:absolute;right:72px;bottom:110px;width:440px;height:190px;opacity:.95}}
.foot{{font-size:22px;color:#93a4ba}}
</style></head><body><div class="wrap">
<div class="brand"><span class="mark">S</span>SIFT</div>
<div><div class="kicker">{kicker}</div><h1>{title}</h1><p>{sub}</p></div>
<div class="foot">Paper trading only. Simulated results. Not financial advice.</div>
<svg class="chart" viewBox="0 0 440 190"><path d="{motif}" fill="none" stroke="#5eb0ff" stroke-width="5" stroke-linejoin="round" stroke-linecap="round"/>{marks}</svg>
</div></body></html>"""


def chrome() -> str:
    for name in ("google-chrome", "chromium", "chromium-browser"):
        path = shutil.which(name)
        if path:
            return path
    raise SystemExit("no Chrome/Chromium found on PATH")


def shoot(exe: str, src: Path, dest: Path, limit: float = 90.0) -> None:
    """Headless Chrome can linger after writing the screenshot; stop it once the file is written."""
    if dest.exists():
        dest.unlink()
    proc = subprocess.Popen([exe, "--headless=new", "--no-sandbox", "--disable-gpu", "--hide-scrollbars",
                             "--window-size=1200,630", f"--screenshot={dest}", src.as_uri()],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    deadline = time.time() + limit
    try:
        while time.time() < deadline:
            if dest.exists() and dest.stat().st_size > 1000:
                time.sleep(0.5)
                return
            if proc.poll() is not None:
                break
            time.sleep(0.3)
        if not dest.exists():
            raise SystemExit(f"Chrome did not write {dest}")
    finally:
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(5)
            except subprocess.TimeoutExpired:
                proc.kill()


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    exe = chrome()
    for key, page in PAGES.items():
        marks = "".join(f'<circle cx="{x}" cy="{y}" r="11" fill="{c}" stroke="#060a11" stroke-width="3"/>' for x, y, c in page["marks"])
        html = TEMPLATE.format(kicker=page["kicker"], title=page["title"], sub=page["sub"], motif=page["motif"], marks=marks)
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / f"{key}.html"
            src.write_text(html)
            dest = OUT / f"{key}.png"
            shoot(exe, src, dest)
        print("wrote", dest.relative_to(ROOT))
    return 0


if __name__ == "__main__":
    sys.exit(main())
