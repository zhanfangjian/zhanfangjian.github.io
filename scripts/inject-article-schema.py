#!/usr/bin/env python3
"""Add Article structured data to every guide and destination page.

Each leaf page under guides/<slug>/ and destinations/<slug>/ gets an
Article JSON-LD block whose headline/description come from the page's own
<title>/<meta name="description">, whose dateModified comes from its
#page-meta lastVerified value, and whose mainEntityOfPage equals its canonical
link. The block is marked with <!-- article-schema --> so reruns replace it
instead of duplicating it (idempotent).

Usage: python scripts/inject-article-schema.py
"""
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MARKER = "<!-- article-schema -->"
TITLE_RE = re.compile(r"<title>(.*?)</title>", re.S)
DESC_RE = re.compile(r'<meta name="description" content="(.*?)">', re.S)
CANON_RE = re.compile(r'<link rel="canonical" href="(.*?)">')
META_RE = re.compile(
    r'<script type="application/json" id="page-meta">(.*?)</script>', re.S)


def leaf_pages():
    out = []
    for section in ("guides", "destinations"):
        base = os.path.join(ROOT, section)
        if not os.path.isdir(base):
            continue
        for slug in sorted(os.listdir(base)):
            index = os.path.join(base, slug, "index.html")
            if os.path.isfile(index):
                out.append(index)
    return out


def build_block(src):
    title = TITLE_RE.search(src)
    desc = DESC_RE.search(src)
    canon = CANON_RE.search(src)
    meta = META_RE.search(src)
    if not (title and desc and canon and meta):
        raise ValueError("missing title/description/canonical/page-meta")
    headline = re.sub(r"\s*\|\s*China Arrival Guide\s*$", "", title.group(1)).strip()
    last_verified = json.loads(meta.group(1))["lastVerified"]
    data = {
        "@context": "https://schema.org",
        "@type": "Article",
        "mainEntityOfPage": canon.group(1),
        "headline": headline,
        "description": desc.group(1),
        "dateModified": last_verified,
        "inLanguage": "en",
        "author": {"@type": "Organization", "name": "China Arrival Guide", "url": "/"},
        "publisher": {"@type": "Organization", "name": "China Arrival Guide", "url": "/"},
        "isPartOf": {"@type": "WebSite", "name": "China Arrival Guide", "url": "/"},
    }
    block = MARKER + "\n<script type=\"application/ld+json\">\n" + \
        json.dumps(data, indent=2, ensure_ascii=False) + "\n</script>"
    return block


def inject(path):
    src = open(path, encoding="utf-8").read()
    block = build_block(src)
    pattern = re.escape(MARKER) + r".*?</script>"
    if re.search(pattern, src, re.S):
        new = re.sub(pattern, lambda _m: block, src, count=1, flags=re.S)
    else:
        new = src.replace("</head>", block + "\n</head>", 1)
    if new != src:
        open(path, "w", encoding="utf-8").write(new)
        return True
    return False


def main():
    changed = 0
    for path in leaf_pages():
        rel = "/" + os.path.relpath(path, ROOT).replace("\\", "/")
        try:
            if inject(path):
                changed += 1
                print("updated " + rel)
            else:
                print("unchanged " + rel)
        except Exception as exc:
            print("ERROR %s: %s" % (rel, exc))
            return 1
    print("pages=%d changed=%d" % (len(leaf_pages()), changed))
    return 0


if __name__ == "__main__":
    sys.exit(main())
