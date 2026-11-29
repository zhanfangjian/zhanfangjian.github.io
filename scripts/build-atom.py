#!/usr/bin/env python3
"""Emit an Atom 1.0 feed for the site and wire it into every page's head.

Usage:
    python scripts/build-atom.py

Reads each content page's <title>, meta description and canonical link, takes
per-page modification dates from git (same rule as build-sitemap.py), writes
atom.xml at the site root, and idempotently inserts the
`<link rel="alternate" type="application/atom+xml">` tag into every content
page's <head> (the styled 404 is left alone). Re-run after any page edit.
"""
import os
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from xml.sax.saxutils import escape

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG = os.path.join(ROOT, "config", "site.json")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

TITLE_RE = re.compile(r"<title>(.*?)</title>", re.S)
DESC_RE = re.compile(r'<meta name="description" content="(.*?)">', re.S)
CANON_RE = re.compile(r'<link rel="canonical" href="(.*?)">')
STYLESHEET_RE = re.compile(r'(<link rel="stylesheet")')

HEAD_LINK = ('<link rel="alternate" type="application/atom+xml" '
             'title="China Arrival Guide — new pages feed" href="/atom.xml">')


def load_config():
    with open(CONFIG, encoding="utf-8") as fh:
        import json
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


def atom_date(day):
    return (day or "1970-01-01") + "T00:00:00Z"


def build_atom(host, fallback_lastmod):
    base = "https://" + host.rstrip("/")
    entries = []
    for path in discover_pages():
        meta = page_meta(path)
        updated = meta["lastmod"] or fallback_lastmod
        entries.append((updated, path, meta))
    # newest first, stable by path for equal dates
    entries.sort(key=lambda e: (e[0], e[1]), reverse=True)
    feed_updated = max(e[0] for e in entries)

    out = ['<?xml version="1.0" encoding="UTF-8"?>',
           '<feed xmlns="http://www.w3.org/2005/Atom">',
           '  <title>China Arrival Guide</title>',
           '  <subtitle>Practical, source-linked entry and travel information for '
           'foreign visitors to China.</subtitle>',
           '  <id>%s</id>' % escape(base + "/"),
           '  <link rel="alternate" type="text/html" href="%s"/>' % escape(base + "/"),
           '  <link rel="self" type="application/atom+xml" href="%s"/>'
           % escape(base + "/atom.xml"),
           '  <updated>%s</updated>' % atom_date(feed_updated),
           '  <author><name>China Arrival Guide</name></author>']
    for updated, _path, meta in entries:
        out.append('  <entry>')
        out.append('    <title>%s</title>' % escape(meta["title"]))
        out.append('    <id>%s</id>' % escape(meta["canonical"]))
        out.append('    <link rel="alternate" type="text/html" href="%s"/>'
                   % escape(meta["canonical"]))
        out.append('    <updated>%s</updated>' % atom_date(updated))
        out.append('    <summary>%s</summary>' % escape(meta["description"]))
        out.append('  </entry>')
    out.append('</feed>')
    return "\n".join(out) + "\n"


def ensure_head_links():
    """Idempotently insert the feed <link> before the stylesheet link."""
    changed = 0
    for path in discover_pages():
        f = page_file(path)
        src = open(f, encoding="utf-8").read()
        if 'type="application/atom+xml"' in src:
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
    atom_xml = build_atom(host, cfg.get("lastmod", "2026-11-26"))
    ET.fromstring(atom_xml)
    with open(os.path.join(ROOT, "atom.xml"), "w", encoding="utf-8") as fh:
        fh.write(atom_xml)
    n = atom_xml.count("<entry>")
    print("wrote atom.xml (%d entries)" % n)
    return 0


if __name__ == "__main__":
    sys.exit(main())
