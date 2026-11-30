#!/usr/bin/env python3
"""Static gate for the performance hints build-perf.py applies.

Usage:
    python scripts/check-perf-hints.py

Walks every content page (same inventory rule as the builders) and fails when:

  * a page's <head> is missing either self-hosted font preload
    (fraunces-var-latin.woff2 / inter-var-latin.woff2), or carries duplicates;
  * any <img> lacks decoding="async";
  * any rel="preload" target does not exist on disk (fonts and images alike).

This keeps the performance hints enforceable in CI without a browser.
"""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LINK_RE = re.compile(r"<link\b[^>]*>", re.S)
IMG_RE = re.compile(r"<img\b[^>]*>", re.S)
HREF_RE = re.compile(r'href="([^"]+)"')
EXPECT_FONTS = ("/assets/fonts/fraunces-var-latin.woff2",
                "/assets/fonts/inter-var-latin.woff2")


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


def local_target(href):
    path = href.split("#", 1)[0].split("?", 1)[0]
    if not path.startswith("/"):
        return None
    return os.path.join(ROOT, path.lstrip("/"))


def main():
    problems = []
    n_imgs = 0
    for path in discover_pages():
        f = page_file(path)
        src = open(f, encoding="utf-8").read()

        preloads = [t for t in LINK_RE.findall(src) if 'rel="preload"' in t]
        font_hrefs = []
        bad_targets = []
        for tag in preloads:
            m = HREF_RE.search(tag)
            if not m:
                continue
            href = m.group(1)
            if 'as="font"' in tag:
                font_hrefs.append(href)
            tgt = local_target(href)
            if tgt is not None and not os.path.exists(tgt):
                bad_targets.append(href)

        for want in EXPECT_FONTS:
            n = font_hrefs.count(want)
            if n != 1:
                problems.append(f"{path}: font preload {want} x{n} (expected exactly 1)")
        if bad_targets:
            problems.append(f"{path}: preload targets missing on disk: {sorted(set(bad_targets))}")

        for tag in IMG_RE.findall(src):
            n_imgs += 1
            if not re.search(r'\bdecoding\s*=\s*"async"', tag):
                problems.append(f"{path}: <img> without decoding=async: {tag[:80]!r}")

    print(f"perf hints: pages={len(discover_pages())} imgs={n_imgs} problems={len(problems)}")
    for p in problems[:20]:
        print(f"  ! {p}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
