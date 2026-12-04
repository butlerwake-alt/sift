#!/usr/bin/env python3
"""Acceptance run in a throwaway preview served under /sift/. Not part of production.

    python3 tools/small_cap/e2e_preview.py [--video-dir DIR] [--shots DIR]

Flow: empty launch state -> one fictional fixture through the real producer and ingestion -> homepage and archive
show it, private delivery preview carries the same id and link -> replay (no duplicate) -> two distinct alerts sent at
once (both survive) -> malformed records (last good feed kept) -> filters, search, permalink, mobile, themes, base path.
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
import tempfile
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from small_cap import feed, ingest, preview, schema  # noqa: E402

from playwright.sync_api import sync_playwright  # noqa: E402

FIX = preview.FIXTURES
CURSOR_JS = """
(() => {
  const dot = document.createElement('div');
  dot.style.cssText = 'position:fixed;z-index:2147483647;width:30px;height:30px;border-radius:50%;background:rgba(255,60,60,.8);border:3px solid #fff;box-shadow:0 0 0 2px #000;pointer-events:none;left:-40px;top:-40px;transform:translate(-50%,-50%)';
  const add = () => document.documentElement.appendChild(dot);
  if (document.documentElement) add(); else document.addEventListener('DOMContentLoaded', add);
  window.addEventListener('mousemove', e => { dot.style.left = e.clientX + 'px'; dot.style.top = e.clientY + 'px'; }, true);
})();
"""


class Check:
    def __init__(self):
        self.rows = []

    def ok(self, name, cond, detail=""):
        self.rows.append((name, bool(cond), detail))
        print(("PASS " if cond else "FAIL ") + name + (f"  [{detail}]" if detail else ""), flush=True)
        if not cond:
            raise AssertionError(name + " " + str(detail))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--video-dir")
    ap.add_argument("--shots")
    ap.add_argument("--port", type=int, default=8127)
    args = ap.parse_args(argv)
    chk = Check()
    out = Path(tempfile.mkdtemp(prefix="sift-e2e-"))
    site = preview.make_site(out)
    data = site / "data" / "small_cap_alerts"
    server = preview.serve(out, args.port)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{args.port}/sift/"
    shots = Path(args.shots) if args.shots else None
    if shots:
        shots.mkdir(parents=True, exist_ok=True)

    def send(fixture: Path) -> int:
        return preview.send_fixture(out, site, fixture, extra_args=["--base-url", base])

    def feed_ids():
        return [a["id"] for a in json.loads((data / "feed.json").read_text())["alerts"]]

    A = json.loads((FIX / "preview_new_catalyst.json").read_text())
    B = json.loads((FIX / "preview_risk_update.json").read_text())
    C = json.loads((FIX / "preview_new_catalyst.json").read_text())
    C.update(ticker="FXTC", company="Fixture Vision Systems Inc.", sector="sensors_vision", exchange="NYSE",
             headline="Fixture Vision Systems wins a fictional inspection contract", published_at="2026-12-03T17:45:00Z")
    C["volume_liquidity"] = {"avg_daily_volume_shares": None, "avg_daily_dollar_volume_usd": None, "latest_volume_shares": None, "window_days": None, "as_of": None, "source": None}
    C["financing"] = {"cash_usd": None, "quarterly_burn_usd": None, "runway_months": None, "dilution_note": None, "as_of": None, "source": None}
    C["evidence"] = [{"kind": "company_ir", "label": "Company release, fictional preview", "url": "https://ir.example.com/fixture/contract", "published_at": "2026-12-03T14:05:00Z"}]
    C["id"] = schema.make_id("FXTC", C["alert_type"], C["evidence_public_at"], C["evidence"][0]["url"])
    cpath = out / "fixture_c.json"
    cpath.write_text(json.dumps(C))

    requests = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        vp = {"width": 1280, "height": 860}
        ctx_args = dict(viewport=vp)
        if args.video_dir:
            Path(args.video_dir).mkdir(parents=True, exist_ok=True)
            ctx_args.update(record_video_dir=args.video_dir, record_video_size=vp)
        ctx = browser.new_context(**ctx_args)
        ctx.add_init_script(CURSOR_JS)
        ctx.add_init_script("if (!localStorage.getItem('sift.theme')) localStorage.setItem('sift.theme','dark')")
        page = ctx.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        page.on("request", lambda r: requests.append(r.url))
        missing = []
        page.on("response", lambda r: missing.append(r.url) if r.status == 404 else None)

        def click(locator):
            box = locator.bounding_box()
            page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2, steps=8)
            page.wait_for_timeout(600)
            locator.click()
            page.wait_for_timeout(500)

        def shot(name):
            page.wait_for_timeout(900)
            if shots:
                page.screenshot(path=str(shots / f"{name}.png"), full_page=False)

        def cards(sel):
            return page.locator(f"{sel} .sc-card").count()

        # 1. empty launch state
        page.goto(base + "index.html")
        page.wait_for_selector("#small-cap-mount .sc-empty")
        chk.ok("homepage empty feed shows an empty state", "No alerts have been published yet" in page.inner_text("#small-cap-mount"))
        status = page.inner_text("#small-cap-status")
        chk.ok("empty status: last published none, last checked not reported",
               "Last alert published: none yet" in status and "Last checked: no scanner run has reported yet" in status, status.replace("\n", " | "))
        html_order = page.evaluate("""() => { const ids=[...document.querySelectorAll('main > section')].map(s=>s.id); return ids; }""")
        chk.ok("section order: winners, small-cap-alerts, copy-bots", html_order.index("winners") + 1 == html_order.index("small-cap-alerts") and html_order.index("small-cap-alerts") + 1 == html_order.index("copy-bots"), str(html_order[:5]))
        page.goto(base + "small-cap-alerts.html")
        page.wait_for_selector("#sc-list .sc-empty")
        chk.ok("archive empty feed shows an empty state", cards("#sc-list") == 0)
        shot("01-archive-empty")

        # 2. one fixture through ingestion
        chk.ok("fixture A accepted by producer and ingestion", send(FIX / "preview_new_catalyst.json") == 0)
        chk.ok("feed holds exactly A", feed_ids() == [A["id"]])
        delivery = json.loads((out / "private_delivery" / f"{A['id']}.json").read_text())
        chk.ok("private delivery preview carries the alert id", delivery["alert_id"] == A["id"] and A["id"] in delivery["body"])
        chk.ok("private delivery link is the permanent SIFT URL", delivery["link"] == f"{base}small-cap-alerts.html?alert={A['id']}", delivery["link"])
        page.goto(base + "index.html")
        page.wait_for_selector("#small-cap-mount .sc-card")
        chk.ok("homepage shows A", cards("#small-cap-mount") == 1 and "Fixture Robotics" in page.inner_text("#small-cap-mount"))
        page.locator("#small-cap-alerts").scroll_into_view_if_needed()
        page.wait_for_timeout(400)
        shot("02-homepage-with-alert")
        status = page.inner_text("#small-cap-status")
        chk.ok("last published set, last checked still not reported", "Dec 3, 2026" in status and "no scanner run has reported yet" in status, status.replace("\n", " | "))
        page.goto(base + "small-cap-alerts.html")
        page.wait_for_selector("#sc-list .sc-card")
        chk.ok("archive shows A", cards("#sc-list") == 1)
        text = page.text_content("#sc-list")
        for label in ("Why now?", "Has it already moved?", "What changed", "Biggest risks", "What would invalidate the thesis", "Underlying evidence",
                      "Market cap", "Price at alert", "FXTR", "Fixture Robotics Inc.", "As of", "Source:"):
            chk.ok(f"card contains '{label}'", label in text)
        chk.ok("quarter-end financing date shows as a date, not a shifted timestamp", "Sep 30, 2026" in text)
        chk.ok("signed/binding commitment is labeled", "Signed or binding commitment" in text)
        chk.ok("evidence links are https and open safely", page.evaluate("""() => [...document.querySelectorAll('.sc-evidence a')].every(a => a.href.startsWith('https://') && a.rel.includes('noopener'))"""))
        click(page.locator("a", has_text="Permanent link").first)
        page.wait_for_selector("#sc-focus .sc-card")
        chk.ok("permanent link shows the linked alert", f"alert={A['id']}" in page.url and page.locator("#sc-focus .sc-card").count() == 1)
        page.goto(delivery["link"])
        page.wait_for_selector("#sc-focus .sc-card")
        chk.ok("link from the private message opens the same alert", A["id"] in page.inner_text("#sc-focus"))
        shot("03-permalink")

        # 3. replay
        chk.ok("replay of A succeeds", send(FIX / "preview_new_catalyst.json") == 0)
        ev = out / "replay.json"
        ev.write_text(json.dumps({"action": "small_cap_alert", "client_payload": {"alert": A}}))
        chk.ok("replay through ingest CLI is a duplicate", ingest.main(["alert", "--event", str(ev), "--data-dir", str(data), "--mode", "preview"]) == 0)
        chk.ok("feed still has one A", feed_ids() == [A["id"]])
        page.goto(base + "small-cap-alerts.html")
        page.wait_for_selector("#sc-list .sc-card")
        chk.ok("archive still shows one card", cards("#sc-list") == 1)
        page.goto(base + "index.html")
        page.wait_for_selector("#small-cap-mount .sc-card")
        chk.ok("homepage still shows one card", cards("#small-cap-mount") == 1)

        # 4. two distinct alerts at once
        with ThreadPoolExecutor(2) as pool:
            codes = list(pool.map(lambda f: send(f), [FIX / "preview_risk_update.json", cpath]))
        chk.ok("B and C sent concurrently both accepted", codes == [0, 0])
        ids = feed_ids()
        chk.ok("all three alerts survive, newest first", set(ids) == {A["id"], B["id"], C["id"]} and ids == [B["id"], C["id"], A["id"]], str(ids))
        chk.ok("every alert has its own private delivery", all((out / "private_delivery" / f"{i}.json").exists() for i in ids))

        # 5. malformed records
        good = (data / "feed.json").read_bytes()
        bad_dir = out / "bad"
        bad_dir.mkdir()
        cases = {
            "unsafe link": dict(C, id=C["id"], evidence=[{"kind": "company_ir", "label": "x", "url": "javascript:alert(1)", "published_at": C["evidence_public_at"]}]),
            "advice copy": dict(B, why_now="You should buy this before the open."),
            "truncated": {"id": B["id"]},
        }
        for name, record in cases.items():
            ev = bad_dir / f"{name.replace(' ', '_')}.json"
            ev.write_text(json.dumps({"action": "small_cap_alert", "client_payload": {"alert": record}}))
            code = ingest.main(["alert", "--event", str(ev), "--data-dir", str(data), "--mode", "preview"])
            chk.ok(f"malformed record rejected: {name}", code == 2)
        raw = bad_dir / "notjson.json"
        raw.write_text("{oops")
        chk.ok("unparseable event rejected", ingest.main(["alert", "--event", str(raw), "--data-dir", str(data), "--mode", "preview"]) == 2)
        chk.ok("last good feed preserved byte for byte", (data / "feed.json").read_bytes() == good)

        # 6. homepage shows three newest, archive filters
        page.goto(base + "index.html")
        page.wait_for_selector("#small-cap-mount .sc-card")
        titles = page.locator("#small-cap-mount .sc-card .sc-ticker").all_inner_texts()
        chk.ok("homepage shows the newest three in order", titles == ["FXRL", "FXTC", "FXTR"], str(titles))
        click(page.locator("#small-cap-alerts a.btn-cta"))
        page.wait_for_selector("#sc-list .sc-card")
        chk.ok("View all alerts opens the archive", page.url.endswith("small-cap-alerts.html"))
        order = page.locator("#sc-list .sc-card .sc-ticker").all_inner_texts()
        chk.ok("archive is newest first", order == ["FXRL", "FXTC", "FXTR"], str(order))
        click(page.locator("#sc-q"))
        page.keyboard.type("fxtr", delay=120)
        page.wait_for_timeout(300)
        chk.ok("ticker search narrows to one", page.locator("#sc-list .sc-card .sc-ticker").all_inner_texts() == ["FXTR"])
        shot("04-search")
        page.fill("#sc-q", "")
        click(page.locator("#sc-sector"))
        page.select_option("#sc-sector", "sensors_vision")
        page.wait_for_timeout(200)
        chk.ok("sector filter works", page.locator("#sc-list .sc-card .sc-ticker").all_inner_texts() == ["FXTC"])
        page.select_option("#sc-sector", "")
        page.select_option("#sc-type", "risk_update")
        page.wait_for_timeout(200)
        chk.ok("alert type filter works", page.locator("#sc-list .sc-card .sc-ticker").all_inner_texts() == ["FXRL"])
        page.select_option("#sc-type", "follow_up")
        page.wait_for_timeout(200)
        chk.ok("filter with no match says so", "No alerts match" in page.inner_text("#sc-list"))
        click(page.locator("#sc-reset"))
        page.wait_for_timeout(200)
        chk.ok("reset restores the archive", page.locator("#sc-list .sc-card").count() == 3)
        chk.ok("already-moved alert is flagged as an update, not early", "Update: already moved" in page.locator("#sc-list .sc-card").first.text_content())
        chk.ok("early alert is labeled early", "Early alert" in page.locator("#sc-list .sc-card").nth(2).text_content())
        chk.ok("missing figures are labeled Unavailable", "Unavailable" in page.locator("#sc-list .sc-card").nth(1).text_content())

        # 7. check time only from a scanner report
        report = {"schema_version": 1, "policy_version": 1, "scanner_id": "preview-scanner", "checked_at": producer_now(), "candidates_reviewed": 3, "alerts_submitted": 3}
        ev = out / "check.json"
        ev.write_text(json.dumps({"action": "small_cap_check", "client_payload": {"report": report}}))
        chk.ok("production-style check from a preview scanner id is rejected outside preview", ingest.main(["check", "--event", str(ev), "--data-dir", str(data)]) == 2)
        chk.ok("preview scanner check recorded in preview", ingest.main(["check", "--event", str(ev), "--data-dir", str(data), "--mode", "preview"]) == 0)
        page.goto(base + "small-cap-alerts.html")
        page.wait_for_selector("#sc-list .sc-card")
        status = page.inner_text("#small-cap-status")
        chk.ok("Last checked is separate from Last alert published", "Last checked: " in status and "preview-scanner" in status and "Last alert published: Dec 3, 2026" in status, status.replace("\n", " | "))

        # 8. XSS: feed text is never parsed as HTML
        chk.ok("no injected markup in rendered cards", page.evaluate("document.querySelectorAll('#sc-list script, #sc-list img, #sc-list iframe').length") == 0)

        # 9. nav and footer
        chk.ok("shared nav links to the archive", page.locator(".nav-panel > a:visible", has_text="Small-Cap Alerts").count() == 1)
        chk.ok("footer links to the archive", page.locator(".footer-nav a", has_text="Small-Cap Alerts").count() == 1)
        chk.ok("nav marks the page current", page.locator('.nav-panel > a[aria-current="page"]', has_text="Small-Cap Alerts").count() == 1)

        for w in (820, 900, 1000):
            page.set_viewport_size({"width": w, "height": 860})
            page.wait_for_timeout(150)
            height = page.evaluate("document.querySelector('.nav-bar').getBoundingClientRect().height")
            chk.ok(f"nav does not wrap at {w}px", height < 60, str(height))
            if w < 1000:
                page.locator(".nav-more > summary").click()
                chk.ok(f"at {w}px the archive link is reachable in the More menu", page.locator(".nav-more-panel a:visible", has_text="Small-Cap Alerts").count() == 1)
                page.locator(".nav-more > summary").click()
        page.set_viewport_size(vp)

        # 10. light theme
        page.evaluate("localStorage.setItem('sift.theme','light')")
        page.reload()
        page.wait_for_selector("#sc-list .sc-card")
        chk.ok("light theme applied", page.evaluate("document.documentElement.getAttribute('data-theme')") == "light")
        bg = page.evaluate("getComputedStyle(document.querySelector('.sc-card')).backgroundColor")
        chk.ok("card uses the light panel color", bg.startswith("rgb(255, 255, 255)") or bg.startswith("rgb(246"), bg)
        shot("05-light")
        page.evaluate("localStorage.setItem('sift.theme','dark')")

        chk.ok("no page errors", not [e for e in errors if "404" not in e], str(errors))
        chk.ok("no missing files requested", not missing, str(sorted(set(missing))))
        chk.ok("every request stayed under the /sift/ base path", all(u.startswith(base) for u in requests if u.startswith("http://127.0.0.1")), "")
        ctx.close()

        # 11. mobile
        mctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True)
        mctx.add_init_script("if (!localStorage.getItem('sift.theme')) localStorage.setItem('sift.theme','dark')")
        m = mctx.new_page()
        for url, mount in ((base + "index.html", "#small-cap-mount"), (base + "small-cap-alerts.html", "#sc-list")):
            m.goto(url)
            m.wait_for_selector(f"{mount} .sc-card")
            m.wait_for_timeout(600)
            overflow = m.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
            chk.ok(f"mobile {url.rsplit('/', 1)[1]}: no horizontal overflow", overflow <= 0, str(overflow))
            wide = m.evaluate(f"[...document.querySelectorAll('{mount} .sc-card')].filter(c => c.getBoundingClientRect().right > innerWidth + 1).length")
            chk.ok("mobile cards fit the screen", wide == 0)
            if "alerts.html" in url:
                m.locator(".nav-toggle").click()
                chk.ok("mobile menu lists the archive once", m.locator(".nav-panel > a:visible", has_text="Small-Cap Alerts").count() == 1 and m.locator(".nav-more-panel a:visible", has_text="Small-Cap Alerts").count() == 0)
                m.keyboard.press("Escape")
                small = m.evaluate("[...document.querySelectorAll('#sc-q, #sc-sector, #sc-type, #sc-reset')].filter(e => e.getBoundingClientRect().height < 43).length")
                chk.ok("mobile controls are at least 44px tall", small == 0)
                if shots:
                    m.screenshot(path=str(shots / "06-mobile-archive.png"))
            else:
                m.locator("#small-cap-alerts").scroll_into_view_if_needed()
                m.wait_for_timeout(300)
                if shots:
                    m.screenshot(path=str(shots / "07-mobile-home.png"))
        mctx.close()
        browser.close()
    server.shutdown()
    shutil.rmtree(out, ignore_errors=True)
    print(f"\n{sum(1 for r in chk.rows if r[1])}/{len(chk.rows)} checks passed")
    return 0


def producer_now() -> str:
    return schema.iso(schema.now_utc())


if __name__ == "__main__":
    sys.exit(main())
