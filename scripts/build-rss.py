#!/usr/bin/env python3
"""Emit an RSS 2.0 feed for the site and wire it into every page's head.

Usage:
    python scripts/build-rss.py

Complements build-atom.py for readers/tools that only understand RSS 2.0.
Reads each content page's <title>, meta description and canonical link, takes
per-page modification dates from git (same rule as build-sitemap.py), writes
rss.xml at the site root, and idempotently inserts the
`<link rel="alternate" type="application/rss+xml">` tag into every content
page's <head> (the styled 404 is left alone). Re-run after any page edit.
"""
import calendar
import json
import os
import re
import subprocess
import sys
from email.utils import formatdate
from time import strptime
from xml.sax.saxutils import escape

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG = os.path.join(ROOT, "config", "site.json")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
TITLE_RE = re.compile(r"<title>(.*?)</title>", re.S)
DESC_RE = re.compile(r'<meta name="description" content="(.*?)">', re.S)
CANON_RE = re.compile(r'<link rel="canonical" href="(.*?)">')
STYLESHEET_RE = re.compile(r'(<link rel="stylesheet")')

HEAD_LINK = ('<link rel="alternate" type="application/rss+xml" '
             'title="China Arrival Guide — new pages feed" href="/rss.xml">')


def load_config():
    with open(CONFIG, encoding="utf-8") as fh:
        return json.load(fh)


def discover_pages():
    """Same inventory rule as build-sitemap.py: every directory index.html."""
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


def page_lastmod(url_path):
    rel = "index.html" if url_path == "/" else url_path.strip("/") + "/index.html"
    try:
        out = subprocess.run(
            ["git", "log", "-1", "--format=%as", "--", rel],
            cwd=ROOT, capture_output=True, text=True, timeout=10,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    day = (out.stdout or "").strip()
    return day if DATE_RE.match(day) else None


def page_file(url_path):
    rel = "" if url_path == "/" else url_path.strip("/") + "/"
    return os.path.join(ROOT, rel, "index.html")


def page_meta(url_path):
    src = open(page_file(url_path), encoding="utf-8").read()
    title = TITLE_RE.search(src)
    desc = DESC_RE.search(src)
    canon = CANON_RE.search(src)
    return {
        "title": title.group(1).strip() if title else "",
        "description": desc.group(1).strip() if desc else "",
        "canonical": canon.group(1).strip() if canon else "",
        "lastmod": page_lastmod(url_path),
    }


def rfc822(day):
    """YYYY-MM-DD -> RFC 822 date, e.g. 'Sat, 29 Nov 2026 00:00:00 GMT'."""
    ts = strptime((day or "1970-01-01") + " 00:00:00", "%Y-%m-%d %H:%M:%S")
    return formatdate(calendar.timegm(ts), usegmt=True)


def build_rss(host, fallback_lastmod):
    base = "https://" + host.rstrip("/")
    entries = []
    for path in discover_pages():
        meta = page_meta(path)
        updated = meta["lastmod"] or fallback_lastmod
        entries.append((updated, path, meta))
    entries.sort(key=lambda e: (e[0], e[1]), reverse=True)
    build_date = rfc822(entries[0][0]) if entries else rfc822(fallback_lastmod)

    out = ['<?xml version="1.0" encoding="UTF-8"?>',
           '<rss version="2.0">',
           '  <channel>',
           '    <title>China Arrival Guide</title>',
           '    <link>%s</link>' % escape(base + "/"),
           '    <description>Practical, source-linked entry and travel information '
           'for foreign visitors to China.</description>',
           '    <language>en</language>',
           '    <lastBuildDate>%s</lastBuildDate>' % build_date]
    for updated, _path, meta in entries:
        out.append('    <item>')
        out.append('      <title>%s</title>' % escape(meta["title"]))
        out.append('      <link>%s</link>' % escape(meta["canonical"]))
        out.append('      <guid isPermaLink="true">%s</guid>' % escape(meta["canonical"]))
        out.append('      <pubDate>%s</pubDate>' % rfc822(updated))
        out.append('      <description>%s</description>' % escape(meta["description"]))
        out.append('    </item>')
    out.append('  </channel>')
    out.append('</rss>')
    return "\n".join(out) + "\n"


def ensure_head_links():
    """Idempotently insert the RSS <link> before the stylesheet link."""
    changed = 0
    for path in discover_pages():
        f = page_file(path)
        src = open(f, encoding="utf-8").read()
        if 'type="application/rss+xml"' in src:
            continue
        new = STYLESHEET_RE.sub(HEAD_LINK + "\n  " + r"\1", src, count=1)
        if new != src:
            open(f, "w", encoding="utf-8").write(new)
            changed += 1
    return changed


def main():
    cfg = load_config()
    host = (cfg.get("host") or "").strip()
    if not host:
        print("ERROR: config/site.json has no host. Fill it first.")
        return 1
    pages = discover_pages()
    linked = ensure_head_links()
    print("pages discovered: %d; head <link> inserted on %d" % (len(pages), linked))
    rss_xml = build_rss(host, cfg.get("lastmod", "2026-11-26"))
    import xml.etree.ElementTree as ET
    ET.fromstring(rss_xml)
    with open(os.path.join(ROOT, "rss.xml"), "w", encoding="utf-8") as fh:
        fh.write(rss_xml)
    n = rss_xml.count("<item>")
    print("wrote rss.xml (%d items)" % n)
    return 0


if __name__ == "__main__":
    sys.exit(main())
