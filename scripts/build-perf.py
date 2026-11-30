#!/usr/bin/env python3
"""Inject performance hints into every page's <head> and images (idempotent).

Usage:
    python scripts/build-perf.py

Two changes, both safe to re-run:

  * a font preload pair for the self-hosted variable fonts used by the CSS
    (@font-face already sets font-display: swap; preloading removes the
    blank-text flash window on first visit);
  * `decoding="async"` on every <img> that lacks it, so image decoding stays
    off the main thread.

Exits non-zero only on I/O trouble. Prints per-run counts.
"""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FONT_LINKS = (
    '<link rel="preload" as="font" type="font/woff2" '
    'href="/assets/fonts/fraunces-var-latin.woff2" crossorigin>\n'
    '    <link rel="preload" as="font" type="font/woff2" '
    'href="/assets/fonts/inter-var-latin.woff2" crossorigin>'
)
IMG_RE = re.compile(r"<img\b[^>]*>", re.S)
HAS_DECODING_RE = re.compile(r"\bdecoding\s*=")


def discover_pages():
    pages = []
    for dirpath, _dirnames, filenames in os.walk(ROOT):
        rel_dir = os.path.relpath(dirpath, ROOT).replace("\\", "/")
        if rel_dir.startswith(("scripts", "config", "metrics")):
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


def add_font_preload(src):
    if 'as="font"' in src:
        return src, False
    idx = src.rfind("</head>")
    if idx == -1:
        raise ValueError("no </head> anchor")
    return src[:idx] + "    " + FONT_LINKS + "\n    " + src[idx:], True


def add_decoding(match_text):
    tag = match_text.group(0)
    if HAS_DECODING_RE.search(tag):
        return tag, False
    return tag[:-1].rstrip() + ' decoding="async">', True


def main():
    pages_changed_head = 0
    pages_changed_img = 0
    imgs_changed = 0
    for path in discover_pages():
        f = page_file(path)
        src = open(f, encoding="utf-8").read()
        new, head_changed = add_font_preload(src)

        changed_imgs = [0]

        def repl(m):
            tag, changed = add_decoding(m)
            if changed:
                changed_imgs[0] += 1
            return tag

        new = IMG_RE.sub(repl, new)
        imgs_changed += changed_imgs[0]
        page_touched = False
        if head_changed:
            pages_changed_head += 1
            page_touched = True
        if changed_imgs[0]:
            pages_changed_img += 1
            page_touched = True
        if page_touched:
            open(f, "w", encoding="utf-8").write(new)
    print(f"perf hints: font preload added on {pages_changed_head} pages; "
          f"decoding=async added to {imgs_changed} images on {pages_changed_img} pages")
    return 0


if __name__ == "__main__":
    sys.exit(main())
