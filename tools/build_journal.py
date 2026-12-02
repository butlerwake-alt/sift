#!/usr/bin/env python3
"""Build data/journal.json for the Experiment Journal from records already in this repo.

Sources (nothing is invented; a missing field stays null and the page says "Not recorded"):
  template.json + data.js + data/backtest_by_year.json + updates.json   desk strategies 1-26
  paper_tests/*/*/META.json, backtest_stats.json, forward/*             Nov/Dec 2026 paper bots
  research.json + research_data.js                                      researched (backtest-only) strategies
  memescan/MANIFEST.json + memescan/data/board.json                     memecoin audit experiments

An "AI-proposed" flag is set only when a source record says so in an explicit field
(`proposed_by`, `origin`, `ai_proposed`) or states it in plain words ("proposed by an AI"). No current
record does, so no entry carries the label today.

    python3 tools/build_journal.py
"""

from __future__ import annotations

import csv
import datetime as dt
import json
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "journal.json"
DD_LIMIT = 0.10
CAPITAL = 10000.0

AI_FIELD_RE = re.compile(r"\b(ai|llm|model|gpt|claude|agent)\b", re.I)
AI_TEXT_RE = re.compile(
    r"(proposed|suggested|generated|picked|chosen)\s+by\s+(an?\s+)?(ai|llm|language model|chatgpt|gpt|claude)"
    r"|\b(ai|llm|chatgpt|gpt|claude)[- ](proposed|suggested|generated)",
    re.I,
)

ENDED = {1: "Test window ended Nov 25, 2026; final report done. Not expected to update."}


def load_json(path: Path, default=None):
    try:
        return json.loads(path.read_text())
    except Exception:
        return default


def node_json(path: Path, expr: str):
    js = ("const fs=require('fs');const window={};const src=fs.readFileSync(process.argv[1],'utf8');"
          f"const v=new Function('window',src+';return {expr}')(window);"
          "process.stdout.write(JSON.stringify(v))")
    out = subprocess.run(["node", "-e", js, str(path)], capture_output=True, text=True, check=True).stdout
    return json.loads(out)


def detect_ai(record: dict, texts: list[str]) -> tuple[bool, str | None]:
    """True only when a record states it. Returns (flag, evidence)."""
    if record.get("ai_proposed") is True:
        return True, "Record field ai_proposed is true."
    for key in ("proposed_by", "origin"):
        v = record.get(key)
        if isinstance(v, str) and AI_FIELD_RE.search(v):
            return True, f"Record field {key}: {v}"
    for t in texts:
        m = AI_TEXT_RE.search(t or "")
        if m:
            return True, "Record text: “" + m.group(0) + "”"
    return False, None


def origin_of(url: str | None, fallback: str = "Source link") -> dict:
    if not url:
        return {"label": "Source not recorded", "url": None}
    host = (urlparse(url).netloc or "").lower().replace("www.", "")
    label = {
        "x.com": "X post", "twitter.com": "X post", "ssrn.com": "Published paper (SSRN)",
        "papers.ssrn.com": "Published paper (SSRN)", "reddit.com": "Reddit post", "github.com": "GitHub",
        "corporate.vanguard.com": "Vanguard research note", "edgoro.com": "Strategy blog post",
    }.get(host, fallback + " · " + host)
    return {"label": label, "url": url}


def max_dd(values: list[float], base: float | None = CAPITAL) -> float | None:
    vals = ([base] if base else []) + [v for v in values if v is not None]
    if len(vals) < 2:
        return None
    peak, worst = vals[0], 0.0
    for v in vals:
        peak = max(peak, v)
        worst = min(worst, v / peak - 1.0)
    return worst


def flags_for(fwd_dd, hist_dd, halted: bool, ended: bool, failed_verdict: bool = False) -> list[dict]:
    flags = []
    if halted:
        flags.append({"id": "halted", "label": "Halted", "tone": "down"})
    if ended:
        flags.append({"id": "ended", "label": "Test window ended", "tone": "flat"})
    if fwd_dd is not None and fwd_dd < -DD_LIMIT:
        flags.append({"id": "fwd_breach", "label": "Forward breach · still tracking" if not halted else "Forward breach", "tone": "down"})
    if hist_dd is not None and hist_dd < -DD_LIMIT:
        flags.append({"id": "hist_breach", "label": "Historical backtest breach", "tone": "down"})
    if failed_verdict:
        flags.append({"id": "failed", "label": "Backtest verdict: Failed", "tone": "down"})
    return flags


# --------------------------------------------------------------------------- desk


def build_desk() -> list[dict]:
    tmpl = load_json(ROOT / "template.json", {}).get("strategies", [])
    sift = node_json(ROOT / "data.js", "SIFT")
    live = {s["n"]: s for s in sift.get("strategies", [])}
    bt_doc = load_json(ROOT / "data" / "backtest_by_year.json", {})
    bt = {s["n"]: s for s in bt_doc.get("strategies", [])}
    upd = load_json(ROOT / "updates.json", {"entries": []})
    added = {}
    for e in upd.get("entries", []):
        if e.get("kind") != "milestone":
            continue
        for item in e.get("items", []):
            m = re.search(r"Added strategies (\d+)\s*[–-]\s*(\d+)", item)
            if m:
                for n in range(int(m.group(1)), int(m.group(2)) + 1):
                    added.setdefault(n, (e["date"], "Milestone in updates log: " + item[:90].rstrip() + "…"))
    out = []
    for t in tmpl:
        n = t["n"]
        s = live.get(n, {})
        pts = s.get("points") or []
        eq = [p["equity"] for p in pts]
        start = s.get("start")
        last = pts[-1]["date"] if pts else None
        ret = (eq[-1] / CAPITAL - 1.0) if eq else None
        fwd_dd = max_dd(eq) if eq else None
        bench = (s.get("benchmark") or {}).get("points") or []
        bench_ret = (bench[-1]["equity"] / CAPITAL - 1.0) if bench else None
        b = bt.get(n) or {}
        full = b.get("full") or {}
        hist_dd = (full.get("maxDdPct") / 100.0) if full.get("maxDdPct") is not None else None
        ended = n in ENDED
        frozen_date, frozen_basis = added.get(n, (start, "Forward start date. The site keeps no separate rule-freeze log for desk strategies."))
        why = t.get("why") or {}
        texts = [why.get("text"), t.get("plain"), t.get("hypothesis")]
        ai, ai_note = detect_ai(t, texts)
        assumptions = []
        if b.get("costs"):
            assumptions.append("Costs: " + b["costs"])
        if b.get("fill"):
            assumptions.append("Fills: " + b["fill"])
        if b.get("benchmark"):
            assumptions.append("Benchmark: " + str(b["benchmark"]))
        for c in (b.get("caveats") or [])[:3]:
            assumptions.append("Caveat: " + c)
        out.append({
            "id": f"desk-{n}",
            "kind": "desk",
            "group": "Paper desk strategy",
            "n": n,
            "name": t.get("display_name") or t.get("name"),
            "full_name": t.get("name"),
            "category": t.get("category"),
            "origin": {"label": "Described in the why note", "url": None},
            "ai_proposed": ai,
            "ai_evidence": ai_note,
            "why": why.get("text"),
            "why_has_record": bool(why.get("hasRecord")),
            "why_records": why.get("records") or [],
            "frozen": {"date": frozen_date, "basis": frozen_basis},
            "backtest": {
                "label": "Historical backtest, not forward results",
                "window": [full.get("startDate"), full.get("endDate")] if full else None,
                "total_return": (full.get("totalReturnPct") / 100.0) if full.get("totalReturnPct") is not None else None,
                "max_drawdown": hist_dd,
                "assumptions": assumptions,
                "coverage": b.get("coverage"),
                "summary": t.get("backtest") if isinstance(t.get("backtest"), str) else None,
            } if (b or t.get("backtest")) else None,
            "paper": {
                "start": start,
                "as_of": last,
                "return": ret,
                "benchmark_return": bench_ret,
                "max_drawdown": fwd_dd,
                "marks": len(pts),
                "stale": bool(s.get("stale")),
                "result_text": s.get("forward") if isinstance(s.get("forward"), str) else None,
            } if pts else None,
            "status": "ended" if ended else ("planned" if not pts else ("stale" if s.get("stale") else "active")),
            "status_note": ENDED.get(n) or ("Planned: no forward marks recorded yet." if not pts else None),
            "flags": flags_for(fwd_dd, hist_dd, False, ended),
            "fwd_max_dd": fwd_dd,
            "hist_max_dd": hist_dd,
            "link": f"strategy.html?n={n}",
        })
    return out


# --------------------------------------------------------------------------- paper bots


def read_csv(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    with path.open(newline="") as fh:
        return list(csv.DictReader(fh))


def build_bots() -> list[dict]:
    out = []
    for meta_path in sorted((ROOT / "paper_tests").glob("new_*/*/META.json")):
        d = meta_path.parent
        meta = load_json(meta_path, {})
        stats = load_json(d / "backtest_stats.json", {})
        state = load_json(d / "forward" / "state.json", {})
        eq = read_csv(d / "forward" / "equity.csv")
        vals = [float(r["equity"]) for r in eq if r.get("equity")]
        bcol = next((c for c in (eq[0].keys() if eq else []) if c.startswith("benchmark_")), None)
        bvals = [float(r[bcol]) for r in eq if bcol and r.get(bcol)]
        fwd_dd = max_dd(vals, float(meta.get("capital") or CAPITAL)) if vals else None
        hist_dd = stats.get("max_drawdown")
        status = state.get("status") or ("Awaiting first mark" if not vals else None)
        halted = bool(state.get("halted")) or bool(re.search(r"\bhalt", str(status or ""), re.I))
        why_texts = [meta.get("why"), meta.get("why_fail")]
        ai, ai_note = detect_ai(meta, why_texts)
        assumptions = []
        if meta.get("fee_per_side") is not None:
            assumptions.append(f"Cost: {meta['fee_per_side'] * 100:.3f}% per side (1.5x the desk fee/slippage).")
        for r in meta.get("rules") or []:
            if re.search(r"\b(execute|fill|next (open|day|bar)|cost|benchmark|cash earns|BIL)\b", r, re.I):
                assumptions.append(r)
        if stats.get("data_source"):
            assumptions.append("Data: " + stats["data_source"])
        if meta.get("benchmarks"):
            assumptions.append("Benchmarks: " + "; ".join(meta["benchmarks"]))
        viral = bool(meta.get("viral_prompt_check") or meta.get("viral_claim_check"))
        out.append({
            "id": meta["id"],
            "kind": "paper_bot",
            "group": "Paper bot (Nov/Dec 2026 experiments)",
            "name": meta.get("display_name") or meta.get("name"),
            "full_name": meta.get("name"),
            "category": meta.get("category"),
            "origin": origin_of(meta.get("source")),
            "viral_check": viral,
            "ai_proposed": ai,
            "ai_evidence": ai_note,
            "why": meta.get("why"),
            "why_fail": meta.get("why_fail"),
            "why_has_record": True,
            "why_records": [str(meta_path.relative_to(ROOT))],
            "frozen": {
                "date": meta.get("forward_start"),
                "basis": "Rules frozen before the forward start (" + (meta.get("experiment_label") or "experiment label not recorded")
                         + "); paper_tests README: frozen rules, no parameter tuning.",
            },
            "backtest": {
                "label": stats.get("label") or "Historical backtest, not forward results",
                "window": [stats.get("start"), stats.get("end")] if stats else None,
                "total_return": stats.get("total_return"),
                "max_drawdown": hist_dd,
                "assumptions": assumptions,
                "coverage": None,
                "summary": stats.get("vs_published_research"),
            } if stats else None,
            "paper": {
                "start": meta.get("forward_start"),
                "as_of": eq[-1]["date"] if eq else None,
                "return": (vals[-1] / float(meta.get("capital") or CAPITAL) - 1.0) if vals else None,
                "benchmark_return": (bvals[-1] / float(meta.get("capital") or CAPITAL) - 1.0) if bvals else None,
                "benchmark_label": bcol.replace("benchmark_", "").replace("_", " ").upper() if bcol else None,
                "max_drawdown": fwd_dd,
                "marks": len(vals),
                "stale": False,
                "result_text": None,
            } if vals else None,
            "status": "halted" if halted else "active",
            "status_note": status,
            "flags": flags_for(fwd_dd, hist_dd, halted, False),
            "fwd_max_dd": fwd_dd,
            "hist_max_dd": hist_dd,
            "link": f"bots.html?id={meta['id']}",
        })
    return out


# --------------------------------------------------------------------------- research


def build_research() -> list[dict]:
    rj = load_json(ROOT / "research.json", {"experiments": []})
    rd = node_json(ROOT / "research_data.js", "RESEARCH")
    meta_by_key = {}
    for e in rj.get("experiments", []):
        for s in e.get("strategies", []):
            meta_by_key[s["key"]] = e
    out = []
    for s in rd.get("strategies", []):
        e = meta_by_key.get(s["key"], {})
        full = s.get("full") or {}
        strat = full.get("strat") or {}
        hist_dd = strat.get("max_dd_pct")
        hist_dd = hist_dd / 100.0 if hist_dd is not None else None
        ai, ai_note = detect_ai(s, [s.get("why"), s.get("interpretation")])
        sources = s.get("sources") or []
        failed = s.get("verdict") == "Failed"
        assumptions = []
        if s.get("feePct") is not None:
            assumptions.append(f"Fees: {s['feePct']}% per side.")
        if full.get("doubleFeeReturn") is not None:
            assumptions.append(f"Doubled-fee check: {full['doubleFeeReturn']:+,.1f}% total return.")
        if s.get("interpretation"):
            assumptions.append(s["interpretation"])
        out.append({
            "id": "research-" + s["key"],
            "kind": "research",
            "group": "Researched strategy (backtest only)",
            "name": s.get("display_name") or s.get("name"),
            "full_name": s.get("name"),
            "category": s.get("category"),
            "origin": {"label": (sources[0]["label"] if sources else "Source not recorded"),
                       "url": sources[0]["url"] if sources else None},
            "ai_proposed": ai,
            "ai_evidence": ai_note,
            "why": s.get("why"),
            "why_has_record": True,
            "why_records": [e.get("folder")] if e.get("folder") else [],
            "frozen": {
                "date": e.get("date"),
                "basis": "Frozen backtest run " + (e.get("id") or "") + ": a new experiment, results not rewritten.",
            },
            "backtest": {
                "label": "Historical backtest, not forward results",
                "window": [full.get("from"), full.get("to")],
                "total_return": strat.get("total_return_pct") / 100.0 if strat.get("total_return_pct") is not None else None,
                "max_drawdown": hist_dd,
                "assumptions": assumptions,
                "coverage": None,
                "summary": s.get("plain"),
            },
            "paper": None,
            "verdict": s.get("verdict"),
            "status": "historical",
            "status_note": "Backtest only. Not on the paper board; no forward result.",
            "flags": flags_for(None, hist_dd, False, False, failed),
            "fwd_max_dd": None,
            "hist_max_dd": hist_dd,
            "link": "research.html#" + s["key"],
        })
    return out


# --------------------------------------------------------------------------- memescan


def why_section(path: Path) -> str | None:
    if not path.is_file():
        return None
    text = path.read_text()
    m = re.search(r"## Why we picked this\s+(.+?)(?:\n## |\Z)", text, re.S)
    return re.sub(r"\s+", " ", m.group(1)).strip() if m else None


def build_memescan() -> list[dict]:
    man = load_json(ROOT / "memescan" / "MANIFEST.json", {})
    board = load_json(ROOT / "memescan" / "data" / "board.json", {})
    graded = [g for g in board.get("graded", []) if isinstance(g.get("net_return"), (int, float))]
    v2 = [g for g in graded if (g.get("rule_version") or "v2") == "v2" and g.get("verdict") != "TRAP"]
    v2_ret = sum(g["net_return"] for g in v2) / len(v2) if v2 else None
    shadow_rows = 0
    sp = ROOT / "memescan" / "data" / "shadow_verdicts.jsonl"
    if sp.is_file():
        with sp.open() as fh:
            shadow_rows = sum(1 for _ in fh)
    out = []

    def entry(key, rec, rules_file, why, status_note, paper):
        text = (why or "") + " " + (rec.get("label") or "")
        ai, ai_note = detect_ai(rec, [text])
        return {
            "id": "memescan-" + key,
            "kind": "memescan",
            "group": "Memecoin audit experiment",
            "name": rec.get("experiment"),
            "full_name": rec.get("experiment"),
            "category": rec.get("category") or "Memecoin Bot Strategy",
            "origin": {"label": "SIFT memescan rules file " + rules_file, "url": None},
            "ai_proposed": ai,
            "ai_evidence": ai_note,
            "why": why,
            "why_has_record": bool(why),
            "why_records": ["memescan/" + rules_file, "memescan/MANIFEST.json"],
            "frozen": {
                "date": rec.get("started"),
                "basis": "Rules file hashed in MANIFEST.json (SHA-256 " + str(rec.get("sha256"))[:12] + "…); a later change is a new version.",
            },
            "backtest": None,
            "paper": paper,
            "status": "active",
            "status_note": status_note,
            "flags": [],
            "fwd_max_dd": None,
            "hist_max_dd": None,
            "link": "memescan.html",
        }

    if man:
        out.append(entry("v1", man, "AUDIT_RULES.md", board.get("why"),
                         "Superseded by v2 on the same day; v1 records are unchanged.", None))
        v2rec = man.get("v2") or {}
        out.append(entry("v2", v2rec, "AUDIT_RULES_v2.md", board.get("why_v2") or board.get("why"),
                         f"{len(v2)} graded paper cards (CLEAN/WARN/UNKNOWN) as of {str(board.get('generated_at', ''))[:10] or 'unknown'}.",
                         {"start": v2rec.get("started"), "as_of": str(board.get("generated_at", ""))[:10] or None,
                          "return": v2_ret, "benchmark_return": None, "max_drawdown": None, "marks": len(v2),
                          "stale": False, "result_text": "Average net return per $100 paper card, after 1.5% slippage and fees per side. Not a forecast."}
                         if v2 else None))
        sh = man.get("shadow_v1") or {}
        out.append(entry("shadow-v1", sh, "SHADOW_RULES.md", why_section(ROOT / "memescan" / "SHADOW_RULES.md"),
                         f"Shadow only: {shadow_rows} verdict rows logged; it trades nothing and changes no existing record.", None))
    return out


def build() -> dict:
    entries = build_desk() + build_bots() + build_research() + build_memescan()
    for e in entries:
        e["sort_date"] = (e.get("frozen") or {}).get("date") or ""
    entries.sort(key=lambda e: (e["sort_date"], e["id"]), reverse=True)
    counts = {}
    for e in entries:
        counts[e["status"]] = counts.get(e["status"], 0) + 1
    return {
        "schema": 1,
        "as_of": max([(e.get("paper") or {}).get("as_of") or "" for e in entries] + [""]) or None,
        "dd_limit": DD_LIMIT,
        "note": ("Built only from records in this repository. A blank says the record does not hold the fact. "
                 "Backtests are not forward results. Paper only."),
        "counts": counts,
        "halted_recorded": sum(1 for e in entries if e["status"] == "halted"),
        "ai_proposed_recorded": sum(1 for e in entries if e["ai_proposed"]),
        "entries": entries,
    }


def main(argv: list[str] | None = None) -> int:
    doc = build()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    tmp = OUT.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(doc, ensure_ascii=False, separators=(",", ":")) + "\n")
    tmp.replace(OUT)
    print(f"build_journal: {len(doc['entries'])} entries {doc['counts']}; "
          f"halted recorded: {doc['halted_recorded']}; AI-proposed recorded: {doc['ai_proposed_recorded']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
