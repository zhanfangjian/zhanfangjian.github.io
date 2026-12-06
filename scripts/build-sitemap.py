#!/usr/bin/env python3
"""Finalise the site for deployment and emit robots.txt / sitemap.xml.

Usage:
    python scripts/build-sitemap.py            # needs config/site.json host; absolutises
                                              # canonical/og:url, writes robots.txt +
                                              # sitemap.xml at site root
    python scripts/build-sitemap.py --check    # validate config and page inventory only

Canonical links and Open Graph URLs start life as root-relative paths so the tree can
be previewed before a domain exists. Once the host is configured, this script rewrites
them to absolute https URLs (idempotently), then generates the sitemap.
"""
import json
import os
import re
import sys
import subprocess
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG = os.path.join(ROOT, "config", "site.json")
EXCLUDE = {"404.html"}


def load_config():
    with open(CONFIG, encoding="utf-8") as fh:
        return json.load(fh)


def discover_pages():
    pages = []
    for dirpath, _dirnames, filenames in os.walk(ROOT):
        rel_dir = os.path.relpath(dirpath, ROOT).replace("\\", "/")
        if rel_dir.startswith(("scripts", "config")):
            continue
        for name in sorted(filenames):
            if name != "index.html" or name in EXCLUDE:
                continue
            rel = name if rel_dir == "." else rel_dir + "/" + name
            rel = rel.replace("index.html", "")
            url = "/" + rel.strip("/")
            pages.append(url if url == "/" else url + "/")
    pages.append("/")
    # de-duplicate while keeping order
    seen = set()
    ordered = []
    for p in pages:
        if p not in seen:
            seen.add(p)
            ordered.append(p)
    return sorted(ordered)


DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _find_git():
    """本机 git.exe 可能失效（WinError 193），与 .tmp-deploy 各审计脚本同口径回退。
    否则 page_lastmod 全部返回 None，lastmod 会静默退化为 config 兜底值。"""
    cand = os.environ.get("DEPLOY_GIT_BIN")
    if cand and os.path.exists(cand):
        return cand
    d = ROOT
    for _ in range(6):
        local = os.path.join(d, ".tmp-deploy", "PortableGit", "cmd", "git.exe")
        if os.path.exists(local):
            return local
        parent = os.path.dirname(d)
        if parent == d:
            break
        d = parent
    return "git"


GIT_BIN = _find_git()


def page_lastmod(url_path):
    """Last commit date (YYYY-MM-DD) for the file behind a pretty URL, or None."""
    rel = "index.html" if url_path == "/" else url_path.strip("/") + "/index.html"
    try:
        out = subprocess.run(
            [GIT_BIN, "log", "-1", "--format=%as", "--", rel],
            cwd=ROOT, capture_output=True, text=True, timeout=10,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    day = (out.stdout or "").strip()
    return day if DATE_RE.match(day) else None


def build(host, fallback_lastmod):
    urls = []
    for path in discover_pages():
        loc = "https://" + host.rstrip("/") + path
        urls.append((loc, page_lastmod(path) or fallback_lastmod))
    sitemap = ['<?xml version="1.0" encoding="UTF-8"?>',
               '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for loc, mod in urls:
        sitemap.append("  <url>")
        sitemap.append("    <loc>%s</loc>" % loc)
        sitemap.append("    <lastmod>%s</lastmod>" % mod)
        sitemap.append("  </url>")
    sitemap.append("</urlset>")
    robots = ["User-agent: *", "Allow: /",
              "", "Sitemap: https://%s/sitemap.xml" % host.rstrip("/")]
    return "\n".join(sitemap) + "\n", "\n".join(robots) + "\n"


def absolutize(root, host):
    """Rewrite canonical hrefs and og:url contents to absolute URLs. Idempotent."""
    base = "https://" + host.rstrip("/")
    canonical_re = re.compile(r'(<link rel="canonical" href=")(/[^"]*)(">)')
    og_re = re.compile(r'(<meta property="og:url" content=")(/[^"]*)(">)')
    ld_key_re = re.compile(r'("(?:url|item|@id|mainEntityOfPage)":\s*")(/[^"]*)(")')
    changed = 0
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in ("scripts", "config")]
        for name in sorted(filenames):
            if not name.endswith(".html"):
                continue
            path = os.path.join(dirpath, name)
            src = open(path, encoding="utf-8").read()
            orig = src
            src = canonical_re.sub(lambda m: m.group(1) + base + m.group(2) + m.group(3), src)
            src = og_re.sub(lambda m: m.group(1) + base + m.group(2) + m.group(3), src)
            src = ld_key_re.sub(lambda m: m.group(1) + base + m.group(2) + m.group(3), src)
            if src != orig:
                open(path, "w", encoding="utf-8").write(src)
                changed += 1
    return changed


def main():
    cfg = load_config()
    host = (cfg.get("host") or "").strip()
    check_only = "--check" in sys.argv
    pages = discover_pages()
    print("pages discovered: %d" % len(pages))
    for p in pages:
        print("  " + p)
    if check_only:
        if not host:
            print("config host is EMPTY - fill config/site.json before generating.")
        return 0
    if not host:
        print("ERROR: config/site.json has no host. Fill it first.")
        return 1
    changed = absolutize(ROOT, host)
    print("absolutised canonical/og:url on %d pages" % changed)
    sitemap_xml, robots_txt = build(host, cfg.get("lastmod", "2026-11-26"))
    with open(os.path.join(ROOT, "sitemap.xml"), "w", encoding="utf-8") as fh:
        fh.write(sitemap_xml)
    with open(os.path.join(ROOT, "robots.txt"), "w", encoding="utf-8") as fh:
        fh.write(robots_txt)
    ET.fromstring(sitemap_xml)
    print("wrote sitemap.xml (%d urls) and robots.txt" % len(discover_pages()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
