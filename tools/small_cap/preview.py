#!/usr/bin/env python3
"""Build a throwaway preview of the site under a /sift/ base path and push fictional fixtures through the real pipeline.

    python3 tools/small_cap/preview.py --out /tmp/sift-preview [--serve 8123] [--fixture preview_new_catalyst.json ...]

The preview copies the site, so the production data directory is never written. Fixtures go through
producer.py in preview mode: private delivery goes to <out>/private_delivery as files, and publication runs
the same ingestion code the repository_dispatch workflow runs. Fixtures carry preview_fixture, which
production ingestion rejects.
"""
from __future__ import annotations

import argparse
import functools
import http.server
import shutil
import socketserver
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from small_cap import feed, producer, schema  # type: ignore
else:
    from . import feed, producer, schema

FIXTURES = Path(__file__).resolve().parent / "fixtures"
SKIP = shutil.ignore_patterns(".git", "__pycache__", "node_modules", ".pytest_cache")


def make_site(out: Path, base: str = "sift") -> Path:
    site = Path(out) / base
    if site.exists():
        shutil.rmtree(site)
    shutil.copytree(schema.ROOT, site, ignore=SKIP)
    data = site / "data" / "small_cap_alerts"
    shutil.rmtree(data / "alerts", ignore_errors=True)
    (data / feed.FEED_NAME).unlink(missing_ok=True)
    feed.reset_check(data)
    feed.rebuild_feed(data)
    return site


def send_fixture(out: Path, site: Path, fixture: Path, *, extra_args=None) -> int:
    args = ["submit", "--alert", str(fixture), "--mode", "preview", "--channel", "preview",
            "--preview-dir", str(Path(out) / "private_delivery"),
            "--preview-data-dir", str(site / "data" / "small_cap_alerts"),
            "--ledger-dir", str(Path(out) / "ledger"),
            "--base-url", "http://127.0.0.1/sift/"]
    return producer.main(args + (extra_args or []))


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    """Static server for previews. no-store avoids 1-second Last-Modified ties serving a stale feed."""
    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def log_message(self, *args):
        pass


def serve(root: Path, port: int):
    socketserver.TCPServer.allow_reuse_address = True
    return socketserver.ThreadingTCPServer(("127.0.0.1", port), functools.partial(QuietHandler, directory=str(root)))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default="/tmp/sift-preview")
    ap.add_argument("--fixture", action="append", default=[])
    ap.add_argument("--serve", type=int, default=0)
    args = ap.parse_args(argv)
    out = Path(args.out)
    for stale in ("ledger", "private_delivery"):
        shutil.rmtree(out / stale, ignore_errors=True)
    site = make_site(out)
    fixtures = [FIXTURES / f for f in args.fixture] if args.fixture else []
    for fx in fixtures:
        code = send_fixture(out, site, fx)
        if code != 0:
            return code
    print(f"preview site: {site}", file=sys.stderr)
    if args.serve:
        server = serve(out, args.serve)
        print(f"serving http://127.0.0.1:{args.serve}/sift/", file=sys.stderr)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
