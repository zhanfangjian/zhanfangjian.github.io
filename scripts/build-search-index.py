#!/usr/bin/env python3
"""Build assets/data/search-index.json and add the Search nav entry.

Usage:
    python scripts/build-search-index.py

Walks every content page (same inventory rule as build-sitemap.py), strips
markup down to readable text, and writes a compact JSON index consumed by
assets/js/search.js on the /search/ page. Also idempotently inserts
`<a href="/search/">Search</a>` after the Methodology entry in every page's
main navigation. Re-run after any page edit.
"""
import html
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INDEX_PATH = os.path.join(ROOT, "assets", "data", "search-index.json")
MAX_TEXT = 20000

TITLE_RE = re.compile(r"<title>(.*?)</title>", re.S)
DESC_RE = re.compile(r'<meta name="description" content="(.*?)">', re.S)
CANON_RE = re.compile(r'<link rel="canonical" href="(.*?)">')
METHOD_LINE_RE = re.compile(r'(\s*<a href="/methodology/"[^>]*>Methodology</a>)')
SEARCH_LINK = '<a href="/search/">Search</a>'


def discover_pages():
    pages = []
    for dirpath, _dirnames, filenames in os.walk(ROOT):
        rel_dir = os.path.relpath(dirpath, ROOT).replace("\\", "/")
        if rel_dir.startswith(("scripts", "config")):
            continue
        for name in sorted(filenames):
            if name != "index.html":
                continue
            rel = "" if rel_dir == "." else rel_dir + "/"
            url = "/" + rel.strip("/")
            pages.append(url if url == "/" else url + "/")
    seen, ordered = set(), []
    for p in pages:
        if p not in seen:
            seen.add(p)
            ordered.append(p)
    return sorted(ordered)


def page_file(url_path):
    rel = "" if url_path == "/" else url_path.strip("/") + "/"
    return os.path.join(ROOT, rel, "index.html")


def plain_text(src):
    src = re.sub(r"(?is)<(script|style|noscript)[^>]*>.*?</\1>", " ", src)
    src = re.sub(r"(?s)<!--.*?-->", " ", src)
    src = re.sub(r"(?s)<[^>]+>", " ", src)
    return re.sub(r"\s+", " ", html.unescape(src)).strip()


def build_index():
    pages = []
    for path in discover_pages():
        src = open(page_file(path), encoding="utf-8").read()
        t = TITLE_RE.search(src)
        d = DESC_RE.search(src)
        c = CANON_RE.search(src)
        title = html.unescape(t.group(1)).strip() if t else ""
        desc = html.unescape(d.group(1)).strip() if d else ""
        pages.append({
            "url": path,
            "title": title,
            "desc": desc,
            "canonical": c.group(1).strip() if c else "",
            "text": plain_text(src)[:MAX_TEXT],
        })
    payload = {"version": 1, "pages": pages}
    with open(INDEX_PATH, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, separators=(",", ":"))
    return len(pages), os.path.getsize(INDEX_PATH)


def inject_nav():
    changed = 0
    for path in discover_pages():
        f = page_file(path)
        src = open(f, encoding="utf-8").read()
        if 'href="/search/"' in src:
            continue
        m = METHOD_LINE_RE.search(src)
        if not m:
            print(f"WARN: no Methodology nav line in {path}; search link skipped")
            continue
        src = src[:m.end()] + "\n      " + SEARCH_LINK + src[m.end():]
        open(f, "w", encoding="utf-8").write(src)
        changed += 1
    return changed


def main():
    n, size = build_index()
    linked = inject_nav()
    print(f"search index: {n} pages, {size} bytes -> assets/data/search-index.json; "
          f"nav link inserted on {linked}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
