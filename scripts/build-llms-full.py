#!/usr/bin/env python3
"""Generate llms-full.txt: the whole site as one plain-text document.

Generative engines and their crawlers often prefer quoting a single file over
fetching many pages. This script rebuilds that file from the HTML tree on
every change; it is idempotent and host-aware (each section carries its
canonical absolute URL, taken from config/site.json).

Usage:
    python scripts/build-llms-full.py            # write llms-full.txt
    python scripts/build-llms-full.py --check    # validate inputs only

Page inventory mirrors scripts/build-sitemap.py: every index.html except
404.html, scripts/ and config/ excluded. The intro paragraph is lifted from
llms.txt so the two files cannot drift apart. Each section keeps only the
page's <main> copy (breadcrumb trail and hidden fallback blocks removed) and
fills JS placeholders before flattening: verification dates come from the
page's page-meta and policy figures from assets/data/policy.json, so the text
never carries a "loading…" or bare dash.
"""
import html
import json
import os
import re
import sys
from html.parser import HTMLParser

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG = os.path.join(ROOT, "config", "site.json")
EXCLUDE = {"404.html"}
SKIP_TAGS = {"script", "style", "noscript", "svg", "template"}
BLOCK_TAGS = {"p", "div", "section", "article", "header", "footer",
              "ul", "ol", "table", "thead", "tbody", "tr", "dl", "blockquote"}


def load_host():
    with open(CONFIG, encoding="utf-8") as fh:
        cfg = json.load(fh)
    host = (cfg.get("host") or "").strip()
    if not host:
        sys.exit("ERROR: config/site.json has no host. Fill it first.")
    return host


def discover_pages():
    pages = []
    for dirpath, dirnames, filenames in os.walk(ROOT):
        dirnames[:] = [d for d in dirnames if d not in ("scripts", "config")]
        rel_dir = os.path.relpath(dirpath, ROOT).replace("\\", "/")
        if rel_dir.startswith(("scripts", "config")):
            continue
        for name in sorted(filenames):
            if name != "index.html" or name in EXCLUDE:
                continue
            rel = "" if rel_dir == "." else rel_dir + "/"
            pages.append("/" + rel)
    return sorted(set(pages))


class TextExtractor(HTMLParser):
    """Flatten <main> markup into readable plain text with light markdown."""

    def __init__(self, base):
        super().__init__(convert_charrefs=True)
        self.base = base
        self.parts = []
        self.skip = 0
        self.hrefs = []
        self.pending_link = False
        self.item_stack = []

    def handle_starttag(self, tag, attrs):
        if self.skip:
            if tag in SKIP_TAGS:
                self.skip += 1
            return
        if tag in SKIP_TAGS:
            self.skip += 1
            return
        self.pending_link = False
        if tag in ("span", "div"):
            cls = dict(attrs).get("class") or ""
            tokens = cls.split()
            is_item = tag == "span" and any(
                t in ("pill", "badge", "tag")
                or t.startswith(("pill-", "badge-", "tag-")) for t in tokens)
            self.item_stack.append(is_item)
            if is_item:
                self.parts.append("\n- ")
            elif tag == "div":
                self.parts.append("\n")
            return
        if tag in ("h1", "h2", "h3", "h4", "h5", "h6"):
            level = int(tag[1])
            self.parts.append("\n\n" + "#" * level + " ")
        elif tag == "p":
            self.parts.append("\n\n")
        elif tag == "li":
            self.parts.append("\n- ")
        elif tag == "option":
            self.parts.append("\n- ")
        elif tag == "label":
            self.parts.append("\n")
        elif tag == "summary":
            self.parts.append("\n**")
        elif tag == "br":
            self.parts.append("\n")
        elif tag in ("td", "th"):
            self.parts.append(" | ")
        elif tag == "tr":
            self.parts.append("\n")
        elif tag == "details":
            self.parts.append("\n\n")
        elif tag == "a":
            href = dict(attrs).get("href")
            self.hrefs.append(href or "")
            self.parts.append("[")
        elif tag in BLOCK_TAGS:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if self.skip:
            if tag in SKIP_TAGS:
                self.skip -= 1
            return
        if tag != "a":
            self.pending_link = False
        if tag in ("span", "div"):
            if self.item_stack:
                self.item_stack.pop()
            if tag == "div":
                self.parts.append("\n")
            return
        if tag in ("h1", "h2", "h3", "h4", "h5", "h6"):
            self.parts.append("\n")
        elif tag == "summary":
            self.parts.append("**")
        elif tag == "a":
            href = self.hrefs.pop() if self.hrefs else ""
            if href.startswith("/"):
                href = self.base + href
            self.parts.append("](" + href + ")")
            self.pending_link = True
        elif tag in ("p", "li", "details", "tr", "option", "label"):
            self.parts.append("\n")
        elif tag in BLOCK_TAGS:
            self.parts.append("\n")

    def handle_data(self, data):
        if self.skip:
            return
        text = re.sub(r"\s+", " ", data)
        if text.strip():
            if self.pending_link and (text[0].isalnum() or ord(text[0]) > 0x2E80):
                self.parts.append(" ")
            self.pending_link = False
            self.parts.append(text)

    def text(self):
        raw = "".join(self.parts)
        lines = []
        for line in raw.split("\n"):
            line = re.sub(r"[ \t]+", " ", line).strip()
            lines.append(line)
        out, blank = [], 0
        for line in lines:
            if not line:
                blank += 1
                if blank > 1:
                    continue
            else:
                blank = 0
            out.append(line)
        return "\n".join(out).strip()


# Placeholder spans on the two scheme pages whose static HTML shows a dash and
# is filled by JS at runtime; the plain-text edition must carry the real figure
# instead (same mapping as scripts/check-site.py).
POLICY_SPANS = {
    "hv-countries": ("hv", "countryCount"),
    "hv-days": ("hv", "maxDays"),
    "hv-countries-2": ("hv", "countryCount"),
    "hv-days-2": ("hv", "maxDays"),
    "lv-countries": ("lv", "countryCount"),
    "lv-hours": ("lv", "maxHours"),
    "lv-days": ("lv", "maxDays"),
    "lv-ports": ("lv", "openPorts"),
    "lv-provinces": ("lv", "provinces"),
    "lv-countries-2": ("lv", "countryCount"),
    "lv-days-2": ("lv", "maxDays"),
    "lv-provinces-2": ("lv", "provinces"),
}


def load_policy_spans():
    data = json.load(open(os.path.join(ROOT, "assets", "data", "policy.json"),
                          encoding="utf-8"))

    def get(prefix, field):
        if prefix == "hv":
            for r in data.get("regional", []):
                if r.get("id") == "hainan-30":
                    return r.get(field)
            return None
        return data.get("transit240", {}).get(field)

    out = {}
    for el_id, (prefix, field) in POLICY_SPANS.items():
        value = get(prefix, field)
        if isinstance(value, int):
            out[el_id] = value
    return out


def render_page(path, base, spans):
    rel = "index.html" if path == "/" else path.lstrip("/") + "index.html"
    src = open(os.path.join(ROOT, rel), encoding="utf-8").read()
    tm = re.search(r"<title>(.*?)</title>", src, re.S)
    title = html.unescape(tm.group(1)).strip() if tm else path
    mm = re.search(r"<main[^>]*>(.*?)</main>", src, re.S)
    inner = mm.group(1) if mm else src

    # Drop the breadcrumb trail and hidden fallback blocks: a reader of the
    # plain-text edition wants content, not repeated navigation or error paths.
    inner = re.sub(r'<nav class="breadcrumbs[^"]*"[^>]*>.*?</nav>', ' ', inner, flags=re.S)
    inner = re.sub(r'<div[^>]*\shidden\b[^>]*>.*?</div>', ' ', inner, flags=re.S | re.I)

    # Fill JS placeholders with the page's own metadata and the single policy
    # dataset, so no "loading…" or bare dash survives into the text edition.
    lv = ""
    meta_m = re.search(r'<script type="application/json" id="page-meta">(.*?)</script>',
                       src, re.S)
    if meta_m:
        try:
            lv = json.loads(meta_m.group(1)).get("lastVerified") or ""
        except Exception:
            lv = ""
    if lv:
        inner = re.sub(
            r'(<span id="(?:hv|lv|last)-verified">)[^<]*(</span>)',
            lambda m: m.group(1) + lv + m.group(2), inner)
    inner = re.sub(r'<p id="(?:hv|lv)-condition">[^<]*</p>', ' ', inner)
    inner = re.sub(r'<p class="hint" id="pack-status"[^>]*>[^<]*</p>', ' ', inner)
    for el_id, value in spans.items():
        inner = re.sub(
            r'(<span id="' + re.escape(el_id) + r'">)[^<]*(</span>)',
            lambda m, v=str(value): m.group(1) + v + m.group(2), inner)

    parser = TextExtractor(base)
    parser.feed(inner)
    return title, parser.text()


def main():
    check_only = "--check" in sys.argv
    host = load_host()
    base = "https://" + host.rstrip("/")
    pages = discover_pages()
    print("pages discovered: %d" % len(pages))
    for p in pages:
        print("  " + p)
    if check_only:
        return 0

    intro = ""
    llms_path = os.path.join(ROOT, "llms.txt")
    if os.path.exists(llms_path):
        m = re.search(r"^> (.+)$", open(llms_path, encoding="utf-8").read(), re.M)
        if m:
            intro = m.group(1).strip()

    spans = load_policy_spans()
    rendered = [(path, *render_page(path, base, spans)) for path in pages]

    chunks = ["# China Arrival Guide — full text", ""]
    if intro:
        chunks += ["> " + intro, ""]
    chunks += [
        "This file is the plain-text edition of all %d pages of %s, regenerated "
        "from the HTML site by `scripts/build-llms-full.py`. Use it when you "
        "need the whole site in one place; `%s/llms.txt` is the shorter reading "
        "guide." % (len(pages), base, base),
        "",
        "## Contents",
        "",
    ]
    for path, title, _text in rendered:
        chunks.append("- [%s](%s%s)" % (title, base, path))
    for path, title, text in rendered:
        chunks.append("")
        chunks.append("## %s" % title)
        chunks.append("")
        chunks.append("URL: %s%s" % (base, path))
        chunks.append("")
        chunks.append(text)

    out = "\n".join(chunks) + "\n"
    out_path = os.path.join(ROOT, "llms-full.txt")
    with open(out_path, "w", encoding="utf-8") as fh:
        fh.write(out)
    print("wrote llms-full.txt (%d bytes, %d pages)" % (len(out.encode("utf-8")), len(rendered)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
