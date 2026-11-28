#!/usr/bin/env python3
"""Add the packing-checklist entry to the main navigation and footer of every
existing page (the checklist page itself carries them already).

Idempotent: pages that already mention /tools/packing-checklist/ are skipped.

Usage: python scripts/add-checklist-links.py
"""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TARGET = "/tools/packing-checklist/"
SELF = os.path.join(ROOT, "tools", "packing-checklist", "index.html")
NAV_RE = re.compile(r'<nav class="site-nav".*?</nav>', re.S)
CURR_NAV = '<a href="/tools/currency-converter/">Currency</a>'


def inject(path):
    src = open(path, encoding="utf-8").read()
    if TARGET in src:
        return "skip"
    orig = src

    def nav_sub(m):
        block = m.group(0)
        if CURR_NAV not in block:
            return block
        indent = re.search(r"([ \t]*)<a href=\"/tools/currency-converter/\">",
                           block).group(1)
        extra = indent + '<a href="%s">Checklist</a>\n' % TARGET
        return block.replace(CURR_NAV, CURR_NAV + "\n" + extra.rstrip("\n"), 1)

    src = NAV_RE.sub(nav_sub, src, count=1)

    li_re = re.compile(r'<li><a href="/tools/currency-converter/">[^<]*</a></li>')
    m = li_re.search(src)
    if m:
        indent = re.search(r"([ \t]*)<li><a href=\"/tools/currency-converter/\">",
                           src).group(1)
        src = src[:m.end()] + '\n' + indent + \
            '<li><a href="%s">Packing checklist</a></li>' % TARGET + src[m.end():]

    if src != orig:
        open(path, "w", encoding="utf-8").write(src)
        return "updated"
    return "no-change"


def main():
    changed = 0
    for dirpath, dirnames, filenames in os.walk(ROOT):
        dirnames[:] = [d for d in dirnames if d not in ("scripts", "config")]
        for name in sorted(filenames):
            if not name.endswith(".html"):
                continue
            path = os.path.join(dirpath, name)
            if os.path.abspath(path) == SELF:
                continue
            rel = "/" + os.path.relpath(path, ROOT).replace("\\", "/")
            result = inject(path)
            print("%-9s %s" % (result, rel))
            if result == "updated":
                changed += 1
    print("changed=%d" % changed)
    return 0


if __name__ == "__main__":
    sys.exit(main())
