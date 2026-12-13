#!/usr/bin/env python3
"""Fetch URLs with a desktop UA and print only the lines you care about.

Stdlib only. Saves the full stripped text next to the printed excerpt so a
later grep can reach whatever the keyword filter dropped.

  python fetchtext.py https://example.com/pricing
  python fetchtext.py https://example.com/pricing --grep free,credit,trial
  python fetchtext.py https://a/pricing https://b/pricing --grep free --outdir pages

Use it when a page is fetchable but the text is buried in markup, and when the
extraction tool's 403 may be the tool's own, not the origin's.
"""
import argparse
import hashlib
import html
import os
import re
import sys
import urllib.request
from html.parser import HTMLParser

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0 Safari/537.36"
)

BLOCK_TAGS = {
    "p", "div", "br", "li", "tr", "td", "th", "h1", "h2", "h3", "h4",
    "section", "article", "table", "ul", "ol",
}


class _Text(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "noscript", "svg"):
            self.skip += 1
        elif tag in BLOCK_TAGS:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in ("script", "style", "noscript", "svg") and self.skip:
            self.skip -= 1

    def handle_data(self, data):
        if not self.skip:
            self.parts.append(data)


def strip_html(raw, charset=None):
    text = raw.decode(charset or "utf-8", "ignore")
    parser = _Text()
    parser.feed(text)
    out = "".join(parser.parts)
    out = re.sub(r"[ \t\r\f\v]+", " ", out)
    out = re.sub(r"\n\s*\n+", "\n", out)
    return html.unescape(out).strip()


def fetch(url, timeout=30):
    req = urllib.request.Request(
        url,
        headers={"User-Agent": UA, "Accept-Language": "en-US,en;q=0.9"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read()
        charset = resp.headers.get_content_charset()
    return strip_html(raw, charset)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("urls", nargs="+")
    ap.add_argument("--grep", help="comma-separated keywords; print matching lines only")
    ap.add_argument("--outdir", default="pages")
    ap.add_argument("--max-lines", type=int, default=120)
    ap.add_argument("--timeout", type=int, default=30)
    args = ap.parse_args()

    kws = [k.strip().lower() for k in args.grep.split(",")] if args.grep else []
    os.makedirs(args.outdir, exist_ok=True)
    rc = 0

    for url in args.urls:
        print("=" * 20, url)
        try:
            text = fetch(url, args.timeout)
        except Exception as exc:  # noqa: BLE001 - report and keep going
            print("ERR", exc)
            rc = 1
            continue

        name = hashlib.sha1(url.encode()).hexdigest()[:10] + ".txt"
        path = os.path.join(args.outdir, name)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)

        lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
        if kws:
            lines = [ln for ln in lines if any(k in ln.lower() for k in kws)]
        print("\n".join(lines[: args.max_lines]))
        print("[saved] %s (%d chars)" % (path, len(text)))
        print()

    return rc


if __name__ == "__main__":
    sys.exit(main())
