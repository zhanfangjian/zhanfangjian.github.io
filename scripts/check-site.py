#!/usr/bin/env python3
"""Structural self-check for the static site.

Validates, with no network access:
  * every *.html file has parseable <script type="application/ld+json"> blocks,
    and every FAQPage block carries exactly 3 Q&A pairs (site standard);
  * every FAQPage page renders the same number of visible .faq-item elements
    as its mainEntity entries (structured data must match on-page content);
  * every page below the home and 404 pages carries a breadcrumb whose last
    item is the current page (no link) and whose earlier items are all links,
    mirrored by a BreadcrumbList structured-data block of the same length;
  * the home page carries Organization and WebSite entities whose url matches
    its canonical link;
  * every page declares the color-scheme meta, and Open Graph title/description
    plus og:url, with og:url matching that page's canonical link;
  * every page loads the scroll-reveal script and every local href/src (plus
    every srcset candidate) resolves to an existing file (external links skipped);
  * accessibility/structure invariants: exactly one <h1>, no heading-level skips,
    non-empty img alt + explicit dimensions, no empty link text, exactly one
    <main> landmark whose skip-link target exists, and a non-empty html lang;
  * data parity: currency.js FALLBACK == rates.json, and every hand-copied
    policy figure (Hainan / transit guides, policy log, llms.txt, Chengdu)
    == policy.json;
  * inventory coverage: guide / city hubs list every page of their directory,
    llms.txt lists every guide / tool / city with resolving links and correct
    figures, every page's main nav exposes the full section set, and
    llms-full.txt exists, is linked from llms.txt and carries every content
    page's canonical URL.

Exit code 0 = clean, 1 = problems found. Usage: python scripts/check-site.py [-v]
"""
import html
import json
import os
import posixpath
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKIP_DIRS = {"scripts", "config"}
LD_RE = re.compile(r'<script type="application/ld\+json">(.*?)</script>', re.S)
LINK_RE = re.compile(r'(?:href|src)="([^"]+)"')
EXTERNAL = ("http://", "https://", "#", "mailto:", "tel:", "data:")


def check_currency_fallback(problems):
    """The converter's embedded FALLBACK must match assets/data/rates.json,
    otherwise the offline path silently serves stale reference rates."""
    js_path = os.path.join(ROOT, "assets", "js", "currency.js")
    json_path = os.path.join(ROOT, "assets", "data", "rates.json")
    if not (os.path.exists(js_path) and os.path.exists(json_path)):
        return
    src = open(js_path, encoding="utf-8").read()
    m = re.search(r"var FALLBACK = \{(.*?)\};\s*$", src, re.S | re.M)
    block = m.group(1) if m else ""
    date_m = re.search(r'date:\s*"([^"]+)"', block)
    pairs = re.findall(r'([A-Z]{3}):\s*([0-9]+(?:\.[0-9]+)?)', block)
    try:
        data = json.load(open(json_path, encoding="utf-8"))
    except Exception as exc:
        problems.append(f"rates.json: unreadable ({str(exc)[:60]})")
        return
    if not date_m:
        problems.append("currency.js: FALLBACK date not found")
    elif date_m.group(1) != data.get("date"):
        problems.append(
            f"currency.js: FALLBACK date={date_m.group(1)} != rates.json date={data.get('date')}")
    fb = {k: float(v) for k, v in pairs}
    live = {k: float(v) for k, v in (data.get("rates") or {}).items()}
    if fb != live:
        diff = {k: (fb.get(k), live.get(k)) for k in set(fb) | set(live) if fb.get(k) != live.get(k)}
        problems.append(f"currency.js: FALLBACK rates differ from rates.json: {diff}")


# Sections every page's main navigation must expose (pure-increment hub rule).
NAV_LINKS = ["/", "/tools/visa-checker/", "/tools/currency-converter/",
             "/tools/packing-checklist/", "/guides/", "/destinations/",
             "/methodology/", "/policy-log/"]


def policy_field(data, scheme_id, field):
    """Read one field from assets/data/policy.json's scheme layout."""
    if scheme_id == "unilateral-30":
        return data.get("unilateralVisaFree", {}).get(field)
    if scheme_id == "transit-240":
        return data.get("transit240", {}).get(field)
    if scheme_id == "hainan-30":
        for r in data.get("regional", []):
            if r.get("id") == "hainan-30":
                return r.get(field)
    return None


# Static numbers on the two scheme pages that must track assets/data/policy.json.
# id -> (scheme id, field); span values of "—" are filled by JS at runtime and skipped.
POLICY_SPANS = {
    "hv-countries": ("hainan-30", "countryCount"),
    "hv-days": ("hainan-30", "maxDays"),
    "hv-countries-2": ("hainan-30", "countryCount"),
    "hv-days-2": ("hainan-30", "maxDays"),
    "lv-countries": ("transit-240", "countryCount"),
    "lv-hours": ("transit-240", "maxHours"),
    "lv-days": ("transit-240", "maxDays"),
    "lv-ports": ("transit-240", "openPorts"),
    "lv-provinces": ("transit-240", "provinces"),
    "lv-countries-2": ("transit-240", "countryCount"),
    "lv-days-2": ("transit-240", "maxDays"),
    "lv-provinces-2": ("transit-240", "provinces"),
}


def check_policy_parity(problems):
    """Numbers rendered on the Hainan / 240-hour transit pages (pill spans and
    comparison tables) must equal assets/data/policy.json, so a dataset update
    cannot silently leave stale figures in the editorial pages."""
    json_path = os.path.join(ROOT, "assets", "data", "policy.json")
    try:
        data = json.load(open(json_path, encoding="utf-8"))
    except Exception as exc:
        problems.append(f"policy.json: unreadable ({str(exc)[:60]})")
        return
    get = lambda scheme_id, field: policy_field(data, scheme_id, field)

    # Policy change log: the baseline entry repeats the headline figures in prose.
    log_rel = "/policy-log/index.html"
    log_path = os.path.join(ROOT, log_rel.lstrip("/"))
    if os.path.exists(log_path):
        log_src = open(log_path, encoding="utf-8").read()
        if "baseline published" in log_src.lower():
            checks = [
                (r"unilateral visa-free list \((\d+) countries\)", "unilateral-30", "countryCount"),
                (r"240-hour transit \((\d+) countries, (\d+) ports, (\d+) provinces\)", None, None),
                (r"Hainan 30-day waiver \((\d+) countries\)", "hainan-30", "countryCount"),
            ]
            for pattern, scheme_id, field in checks:
                m = re.search(pattern, log_src)
                if not m:
                    problems.append(f"{log_rel}: baseline entry missing figure '{pattern}'")
                    continue
                groups = [int(g) for g in m.groups()]
                if scheme_id:
                    expected = [get(scheme_id, field)]
                else:
                    expected = [get("transit-240", "countryCount"),
                                get("transit-240", "openPorts"),
                                get("transit-240", "provinces")]
                if groups != expected:
                    problems.append(
                        f"{log_rel}: baseline entry {groups} != policy.json {expected}")

    # Chengdu page: two inline policy figures in prose.
    cd_rel = "/destinations/chengdu/index.html"
    cd_path = os.path.join(ROOT, cd_rel.lstrip("/"))
    if os.path.exists(cd_path):
        cd_src = open(cd_path, encoding="utf-8").read()
        for pattern, scheme_id, field in [
            (r"\(up to (\d+) days\)", "unilateral-30", "maxDays"),
            (r"(\d+)-day allowance", "transit-240", "maxDays"),
        ]:
            m = re.search(pattern, cd_src)
            if m and int(m.group(1)) != get(scheme_id, field):
                problems.append(
                    f"{cd_rel}: '{m.group(0)}' but policy.json {scheme_id}.{field}={get(scheme_id, field)}")

    pages = {
        "/guides/hainan-visa-free/index.html": "hainan-30",
        "/guides/transit-visa/index.html": "transit-240",
    }
    for rel, own_scheme in pages.items():
        path = os.path.join(ROOT, rel.lstrip("/"))
        if not os.path.exists(path):
            continue
        src = open(path, encoding="utf-8").read()
        for el_id, (scheme_id, field) in POLICY_SPANS.items():
            m = re.search(r'id="' + el_id + r'"[^>]*>\s*([0-9]+)\s*<', src)
            if not m:
                continue
            shown = int(m.group(1))
            expected = get(scheme_id, field)
            if expected is None:
                continue
            if shown != expected:
                problems.append(
                    f"{rel}: #{el_id} shows {shown} but policy.json {scheme_id}.{field}={expected}")
        # Comparison table "Countries" row: column order differs per page.
        for row in re.findall(r"<tr><td>Countries</td>(.*?)</tr>", src, re.S):
            shown = [int(x) for x in re.findall(r">([0-9]+)<", row)]
            if not shown:
                continue
            if own_scheme == "hainan-30":
                expected = [get("hainan-30", "countryCount"),
                            get("unilateral-30", "countryCount"),
                            get("transit-240", "countryCount")]
            else:
                expected = [get("transit-240", "countryCount"),
                            get("unilateral-30", "countryCount")]
            if shown != expected:
                problems.append(
                    f"{rel}: comparison Countries row {shown} != policy.json {expected}")


def check_inventories(problems, html_files):
    """Every content page must be reachable from its hub and listed in llms.txt,
    and llms.txt's own figures (transit numbers, checklist size) must match the
    dataset / the rendered checklist."""
    def dir_slugs(kind):
        base = os.path.join(ROOT, kind)
        return {n for n in os.listdir(base)
                if os.path.isdir(os.path.join(base, n))} if os.path.isdir(base) else set()

    hubs = [("/guides/index.html", "guides", r'href="/guides/([a-z-]+)/"'),
            ("/destinations/index.html", "destinations", r'href="/destinations/([a-z-]+)/"')]
    for hub_rel, kind, pattern in hubs:
        path = os.path.join(ROOT, hub_rel.lstrip("/"))
        if not os.path.exists(path):
            continue
        linked = set(re.findall(pattern, open(path, encoding="utf-8").read()))
        actual = dir_slugs(kind)
        missing, extra = actual - linked, linked - actual
        if missing:
            problems.append(f"{hub_rel}: hub is missing entries for {sorted(missing)}")
        if extra:
            problems.append(f"{hub_rel}: hub links to unknown slugs {sorted(extra)}")

    llms_path = os.path.join(ROOT, "llms.txt")
    if os.path.exists(llms_path):
        src = open(llms_path, encoding="utf-8").read()
        # every internal link in llms.txt must resolve
        for url in re.findall(r"\((/[^)]+)\)", src):
            target = resolve(ROOT, url.split("#")[0])
            if target is None or not os.path.exists(target):
                problems.append(f"llms.txt: broken internal link {url}")
        # coverage: every guide / tool / city appears in llms.txt
        for kind, pattern in [("guides", r"\(/guides/([a-z-]+)/\)?"),
                              ("tools", r"\(/tools/([a-z-]+)/\)?"),
                              ("destinations", r"\(/destinations/([a-z-]+)/\)?")]:
            listed = set(re.findall(pattern, src))
            actual = dir_slugs(kind)
            if actual - listed:
                problems.append(f"llms.txt: missing {kind} {sorted(actual - listed)}")
            if listed - actual:
                problems.append(f"llms.txt: unknown {kind} {sorted(listed - actual)}")
        # figures quoted in llms.txt must match policy.json
        try:
            data = json.load(open(os.path.join(ROOT, "assets", "data", "policy.json"),
                                  encoding="utf-8"))
            m = re.search(r"(\d+)-country list, (\d+) open ports and the (\d+)-province scope", src)
            expected = [policy_field(data, "transit-240", f)
                        for f in ("countryCount", "openPorts", "provinces")]
            if m and [int(g) for g in m.groups()] != expected:
                problems.append(
                    f"llms.txt: transit figures {[int(g) for g in m.groups()]} != policy.json {expected}")
        except Exception as exc:
            problems.append(f"llms.txt: policy.json unreadable ({str(exc)[:60]})")
        # checklist size quoted in llms.txt must match the rendered tool
        pack = os.path.join(ROOT, "tools", "packing-checklist", "index.html")
        if os.path.exists(pack):
            boxes = len(re.findall(r'<input type="checkbox"', open(pack, encoding="utf-8").read()))
            m = re.search(r"(\d+)-item pre-flight list", src)
            if m and int(m.group(1)) != boxes:
                problems.append(
                    f"llms.txt: '{m.group(0)}' but packing-checklist renders {boxes} items")

    # llms-full.txt: the whole site as one plain-text file. It must exist, be
    # reachable from llms.txt, and carry every content page's canonical URL.
    full_path = os.path.join(ROOT, "llms-full.txt")
    host = ""
    cfg_path = os.path.join(ROOT, "config", "site.json")
    if os.path.exists(cfg_path):
        try:
            host = str(json.load(open(cfg_path, encoding="utf-8")).get("host") or "")
        except Exception:
            host = ""
    if os.path.exists(llms_path) and "/llms-full.txt" not in src:
        problems.append("llms.txt: no pointer to llms-full.txt")
    if not os.path.exists(full_path):
        problems.append("llms-full.txt: missing (run scripts/build-llms-full.py)")
    elif host:
        fsrc = open(full_path, encoding="utf-8").read()
        base = "https://" + host.rstrip("/")
        for p in html_files:
            if os.path.basename(p) == "404.html":
                continue
            rel = "/" + os.path.relpath(p, ROOT).replace("\\", "/")
            rel = ("/" + rel.replace("index.html", "").strip("/"))
            url = base + rel
            if url not in fsrc:
                problems.append(f"llms-full.txt: missing page {url}")
        for url in re.findall(r"\]\((/[^)]+)\)", fsrc):
            target = resolve(ROOT, url.split("#")[0])
            if target is None or not os.path.exists(target):
                problems.append(f"llms-full.txt: broken internal link {url}")


RFC3339_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")


def check_atom(problems, html_files, host):
    """atom.xml must mirror every content page exactly once (run build-atom.py)."""
    path = os.path.join(ROOT, "atom.xml")
    if not os.path.exists(path):
        problems.append("atom.xml: missing (run scripts/build-atom.py)")
        return 0
    try:
        root = ET.fromstring(open(path, encoding="utf-8").read())
    except Exception as exc:
        problems.append(f"atom.xml: parse failed ({str(exc)[:60]})")
        return 0
    NS = "{http://www.w3.org/2005/Atom}"

    def txt(el, name):
        node = el.find(NS + name)
        return (node.text or "").strip() if node is not None else ""

    base = "https://" + host
    if txt(root, "id") != base + "/":
        problems.append(f"atom.xml: feed id {txt(root, 'id')!r} != {base}/")
    if not txt(root, "title"):
        problems.append("atom.xml: empty feed title")
    self_links = [l for l in root.findall(NS + "link") if l.get("rel") == "self"]
    if len(self_links) != 1 or self_links[0].get("href") != base + "/atom.xml":
        problems.append("atom.xml: missing/incorrect rel=self link to /atom.xml")
    if not RFC3339_RE.match(txt(root, "updated")):
        problems.append(f"atom.xml: bad feed updated {txt(root, 'updated')!r}")

    expected = {}
    for f in html_files:
        rel = "/" + os.path.relpath(f, ROOT).replace("\\", "/")
        if rel == "/404.html":
            continue
        src = open(f, encoding="utf-8").read()
        canon = re.search(r'<link rel="canonical" href="(.*?)">', src)
        desc = re.search(r'<meta name="description" content="(.*?)">', src, re.S)
        title = re.search(r"<title>(.*?)</title>", src, re.S)
        if canon:
            expected[canon.group(1)] = (
                html.unescape(title.group(1)).strip() if title else "",
                html.unescape(desc.group(1)).strip() if desc else "",
            )

    entries = root.findall(NS + "entry")
    seen = set()
    for e in entries:
        eid = txt(e, "id")
        if eid in seen:
            problems.append(f"atom.xml: duplicate entry id {eid}")
        seen.add(eid)
        if eid not in expected:
            problems.append(f"atom.xml: entry id not a content canonical -> {eid}")
            continue
        et, ed = expected[eid]
        if txt(e, "title") != et:
            problems.append(f"atom.xml: title drift for {eid}")
        if txt(e, "summary") != ed:
            problems.append(f"atom.xml: summary drift for {eid}")
        hrefs = [l.get("href") for l in e.findall(NS + "link") if l.get("rel") == "alternate"]
        if hrefs != [eid]:
            problems.append(f"atom.xml: entry link {hrefs} != id {eid}")
        if not RFC3339_RE.match(txt(e, "updated")):
            problems.append(f"atom.xml: bad entry updated {txt(e, 'updated')!r} for {eid}")
    missing = sorted(set(expected) - seen)
    if missing:
        problems.append(f"atom.xml: missing entries for {missing[:5]}")
    return len(entries)


RSS_DATE_RE = re.compile(
    r"^[A-Z][a-z]{2}, \d{2} [A-Z][a-z]{2} \d{4} \d{2}:\d{2}:\d{2} GMT$")


def check_rss(problems, html_files, host):
    """rss.xml must mirror every content page exactly once (run build-rss.py),
    and every page's head must advertise the feed."""
    path = os.path.join(ROOT, "rss.xml")
    if not os.path.exists(path):
        problems.append("rss.xml: missing (run scripts/build-rss.py)")
        return 0
    try:
        root = ET.fromstring(open(path, encoding="utf-8").read())
    except Exception as exc:
        problems.append(f"rss.xml: parse failed ({str(exc)[:60]})")
        return 0
    if root.tag != "rss":
        problems.append(f"rss.xml: root element is <{root.tag}>, expected <rss>")
    chan = root.find("channel") if root.tag == "rss" else None
    if chan is None:
        problems.append("rss.xml: missing <channel>")
        return 0

    def ctxt(name):
        node = chan.find(name)
        return (node.text or "").strip() if node is not None else ""

    base = "https://" + host
    if not ctxt("title"):
        problems.append("rss.xml: empty channel title")
    if ctxt("link") != base + "/":
        problems.append(f"rss.xml: channel link {ctxt('link')!r} != {base}/")
    if not ctxt("description"):
        problems.append("rss.xml: empty channel description")
    if not RSS_DATE_RE.match(ctxt("lastBuildDate")):
        problems.append(f"rss.xml: bad lastBuildDate {ctxt('lastBuildDate')!r}")

    expected = {}
    for f in html_files:
        rel = "/" + os.path.relpath(f, ROOT).replace("\\", "/")
        if rel == "/404.html":
            continue
        src = open(f, encoding="utf-8").read()
        canon = re.search(r'<link rel="canonical" href="(.*?)">', src)
        desc = re.search(r'<meta name="description" content="(.*?)">', src, re.S)
        title = re.search(r"<title>(.*?)</title>", src, re.S)
        if canon:
            expected[canon.group(1)] = (
                html.unescape(title.group(1)).strip() if title else "",
                html.unescape(desc.group(1)).strip() if desc else "",
            )
        # every page must advertise the feed in its head
        if not re.search(r'<link rel="alternate" type="application/rss\+xml"[^>]*'
                         r'href="/rss\.xml"', src):
            problems.append(f"{rel}: head missing RSS alternate link")

    items = chan.findall("item")
    seen = set()
    for it in items:
        guid_el = it.find("guid")
        gid = (guid_el.text or "").strip() if guid_el is not None else ""
        if gid in seen:
            problems.append(f"rss.xml: duplicate item guid {gid}")
        seen.add(gid)
        if gid not in expected:
            problems.append(f"rss.xml: item guid not a content canonical -> {gid}")
            continue
        et, ed = expected[gid]
        if (it.findtext("title") or "").strip() != et:
            problems.append(f"rss.xml: title drift for {gid}")
        if (it.findtext("description") or "").strip() != ed:
            problems.append(f"rss.xml: description drift for {gid}")
        link = (it.findtext("link") or "").strip()
        if link != gid:
            problems.append(f"rss.xml: item link {link!r} != guid {gid!r}")
        if not RSS_DATE_RE.match((it.findtext("pubDate") or "").strip()):
            problems.append(f"rss.xml: bad pubDate for {gid}")
    missing = sorted(set(expected) - seen)
    if missing:
        problems.append(f"rss.xml: missing items for {missing[:5]}")
    return len(items)


def check_indexnow(problems, key):
    """IndexNow key file must sit at the domain root with matching content."""
    if not key:
        problems.append("site.json: indexnow_key missing")
        return
    if not re.match(r"^[A-Za-z0-9]{8,32}$", key):
        problems.append(f"indexnow_key {key!r}: must be 8-32 ASCII alphanumerics")
        return
    path = os.path.join(ROOT, key + ".txt")
    if not os.path.exists(path):
        problems.append(f"{key}.txt: IndexNow key file missing from site root")
        return
    content = open(path, encoding="utf-8").read().strip()
    if content != key:
        problems.append(f"{key}.txt: content {content!r} does not match the configured key")


SEARCH_TEXT_MAX = 20000


def search_plain_text(src):
    """Exactly the extraction build-search-index.py writes into the index."""
    src = re.sub(r"(?is)<(script|style|noscript)[^>]*>.*?</\1>", " ", src)
    src = re.sub(r"(?s)<!--.*?-->", " ", src)
    src = re.sub(r"(?s)<[^>]+>", " ", src)
    return re.sub(r"\s+", " ", html.unescape(src)).strip()[:SEARCH_TEXT_MAX]


def check_search(problems, html_files):
    """Search index must mirror every content page exactly once, including the
    indexed description, canonical URL and full extracted body text — otherwise
    stale snippets could survive an edit while the URL set still looks right."""
    if not os.path.exists(os.path.join(ROOT, "search", "index.html")):
        problems.append("search/index.html: missing (run scripts/build-search-index.py)")
        return 0
    idx_path = os.path.join(ROOT, "assets", "data", "search-index.json")
    if not os.path.exists(idx_path):
        problems.append("search-index.json: missing (run scripts/build-search-index.py)")
        return 0
    try:
        pages = (json.load(open(idx_path, encoding="utf-8")).get("pages") or [])
    except Exception as exc:
        problems.append(f"search-index.json: parse failed ({str(exc)[:60]})")
        return 0
    by_url = {}
    for f in html_files:
        rel = "/" + os.path.relpath(f, ROOT).replace("\\", "/")
        if rel == "/404.html":
            continue
        by_url[rel.replace("index.html", "")] = f
    expected = set(by_url)
    actual = [p.get("url") for p in pages]
    missing, extra = sorted(expected - set(actual)), sorted(set(actual) - expected)
    dupes = sorted({u for u in actual if actual.count(u) > 1})
    if missing:
        problems.append(f"search-index: missing urls {missing[:5]}")
    if extra:
        problems.append(f"search-index: unknown urls {extra[:5]}")
    if dupes:
        problems.append(f"search-index: duplicate urls {dupes[:5]}")
    for p in pages:
        url = str(p.get("url") or "")
        if not str(p.get("title") or "").strip():
            problems.append(f"search-index: empty title for {url}")
        f = by_url.get(url)
        if not f:
            continue
        src = open(f, encoding="utf-8").read()
        t = PAGE_TITLE_RE.search(src)
        d = re.search(r'<meta name="description" content="(.*?)">', src, re.S)
        c = re.search(r'<link rel="canonical" href="(.*?)">', src)
        exp_title = html.unescape(t.group(1)).strip() if t else ""
        exp_desc = html.unescape(d.group(1)).strip() if d else ""
        exp_canon = c.group(1).strip() if c else ""
        exp_text = search_plain_text(src)
        if str(p.get("title") or "") != exp_title:
            problems.append(f"search-index: title drift for {url}")
        if str(p.get("desc") or "") != exp_desc:
            problems.append(f"search-index: description drift for {url}")
        if str(p.get("canonical") or "") != exp_canon:
            problems.append(f"search-index: canonical drift for {url}")
        if str(p.get("text") or "") != exp_text:
            problems.append(f"search-index: body text drift for {url}")
    return len(pages)


A_HREF_RE = re.compile(r'<a\s[^>]*href="([^"]+)"')
GIT_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
PAGE_TITLE_RE = re.compile(r"<title>(.*?)</title>", re.S)


def git_page_date(rel):
    try:
        out = subprocess.run(["git", "log", "-1", "--format=%as", "--", rel],
                             cwd=ROOT, capture_output=True, text=True, timeout=10)
    except Exception:
        return None
    d = (out.stdout or "").strip()
    return d if GIT_DATE_RE.match(d) else None


def check_generated(problems):
    """Generated artifacts must be current: sitemap URL set == pages and each
    lastmod == that page's last commit date; llms-full mentions every title."""
    expected = {}  # url -> repo-relative index.html
    for dirpath, _dirs, files in os.walk(ROOT):
        rel_dir = os.path.relpath(dirpath, ROOT).replace("\\", "/")
        if rel_dir.startswith(("scripts", "config")):
            continue
        if "index.html" not in files:
            continue
        url = "/" if rel_dir == "." else "/" + rel_dir.strip("/") + "/"
        expected[url] = "index.html" if rel_dir == "." else rel_dir + "/index.html"

    sm = os.path.join(ROOT, "sitemap.xml")
    if not os.path.exists(sm):
        problems.append("sitemap.xml: missing (run scripts/build-sitemap.py)")
    else:
        src = open(sm, encoding="utf-8").read()
        pairs = re.findall(r"<loc>https://[^/]+([^<]*)</loc>\s*<lastmod>([^<]+)</lastmod>", src)
        listed = {u for u, _ in pairs}
        missing, extra = set(expected) - listed, listed - set(expected)
        if missing:
            problems.append(f"sitemap.xml: missing urls {sorted(missing)}")
        if extra:
            problems.append(f"sitemap.xml: unknown urls {sorted(extra)}")
        for url, lastmod in pairs:
            if url in expected:
                d = git_page_date(expected[url])
                if d and lastmod != d:
                    problems.append(f"sitemap.xml: lastmod {lastmod} != git date {d} for {url}")

    full = os.path.join(ROOT, "llms-full.txt")
    if not os.path.exists(full):
        problems.append("llms-full.txt: missing (run scripts/build-llms-full.py)")
    else:
        body = open(full, encoding="utf-8").read()
        for url, rel in expected.items():
            t = PAGE_TITLE_RE.search(open(os.path.join(ROOT, rel), encoding="utf-8").read())
            title = html.unescape(t.group(1)).strip() if t else ""
            if title and title not in body:
                problems.append(f"llms-full.txt: title missing for {url} ({title[:50]})")


def page_git_dates():
    """Content page url -> (repo-relative index.html, last Git commit date)."""
    out = {}
    for dirpath, _dirs, files in os.walk(ROOT):
        rel_dir = os.path.relpath(dirpath, ROOT).replace("\\", "/")
        if rel_dir.startswith(("scripts", "config")):
            continue
        if "index.html" not in files:
            continue
        url = "/" if rel_dir == "." else "/" + rel_dir.strip("/") + "/"
        rel = "index.html" if rel_dir == "." else rel_dir + "/index.html"
        out[url] = (rel, git_page_date(rel))
    return out


def check_feed_dates(problems, host):
    """atom/rss per-entry dates must equal each page's last Git commit date,
    and the feed-level updated/lastBuildDate must be the newest page date.
    Closes the gap where a feed rebuilt from stale metadata could carry dates
    that no longer match the repository."""
    pages = page_git_dates()
    base = "https://" + host if host else ""
    by_canon = {base + u: d for u, (_rel, d) in pages.items() if d}
    newest = max((d for _rel, d in pages.values() if d), default=None)
    if not by_canon or not newest:
        return

    atom_path = os.path.join(ROOT, "atom.xml")
    if os.path.exists(atom_path):
        try:
            aroot = ET.fromstring(open(atom_path, encoding="utf-8").read())
        except Exception:
            aroot = None  # parse failure already reported by check_atom
        if aroot is not None:
            ANS = "{http://www.w3.org/2005/Atom}"
            aupd = (aroot.findtext(ANS + "updated") or "")[:10]
            if aupd and aupd != newest:
                problems.append(
                    f"atom.xml: feed updated {aupd} != newest page date {newest}")
            for e in aroot.findall(ANS + "entry"):
                eid = (e.findtext(ANS + "id") or "").strip()
                day = (e.findtext(ANS + "updated") or "")[:10]
                if eid in by_canon and day != by_canon[eid]:
                    problems.append(
                        f"atom.xml: entry date {day} != git date {by_canon[eid]} for {eid}")

    rss_path = os.path.join(ROOT, "rss.xml")
    if os.path.exists(rss_path):
        try:
            rroot = ET.fromstring(open(rss_path, encoding="utf-8").read())
        except Exception:
            rroot = None  # parse failure already reported by check_rss
        if rroot is not None:
            chan = rroot.find("channel")
            lbd = (chan.findtext("lastBuildDate") or "").strip() if chan is not None else ""
            if lbd:
                try:
                    iso = parsedate_to_datetime(lbd).strftime("%Y-%m-%d")
                    if iso != newest:
                        problems.append(
                            f"rss.xml: lastBuildDate {iso} != newest page date {newest}")
                except Exception:
                    pass  # malformed value already reported by check_rss
            for it in (chan.findall("item") if chan is not None else []):
                gid = (it.findtext("guid") or "").strip()
                pub = (it.findtext("pubDate") or "").strip()
                if gid in by_canon and pub:
                    try:
                        iso = parsedate_to_datetime(pub).strftime("%Y-%m-%d")
                    except Exception:
                        continue  # malformed value already reported by check_rss
                    if iso != by_canon[gid]:
                        problems.append(
                            f"rss.xml: pubDate {iso} != git date {by_canon[gid]} for {gid}")


def _walk_json_strings(node):
    if isinstance(node, str):
        yield node
    elif isinstance(node, dict):
        for v in node.values():
            yield from _walk_json_strings(v)
    elif isinstance(node, list):
        for v in node:
            yield from _walk_json_strings(v)


def check_hosts(problems, html_files, host):
    """Every absolute URL the site emits (canonical, og:url, JSON-LD entities,
    breadcrumb items, sitemap locs) must live under the configured host, and a
    page's canonical must be exactly https://<host><its own path>. Closes the
    hole where a host change could leave stale absolute URLs passing all gates."""
    base = "https://" + host if host else ""
    if not host:
        return
    for f in sorted(html_files):
        rel = "/" + os.path.relpath(f, ROOT).replace("\\", "/")
        src = open(f, encoding="utf-8").read()
        if rel == "/index.html":
            expected = base + "/"
        elif rel == "/404.html":
            expected = base + "/404.html"
        else:
            d = posixpath.dirname(rel)
            expected = base + (d + "/" if d != "/" else "/")
        canon_m = re.search(r'<link rel="canonical" href="(.*?)">', src)
        canon = canon_m.group(1).strip() if canon_m else ""
        if canon != expected:
            problems.append(f"{rel}: canonical {canon!r} != expected {expected!r}")
        for block in LD_RE.findall(src):
            try:
                data = json.loads(block)
            except Exception:
                continue  # parse failure already reported
            for s in _walk_json_strings(data):
                if s.startswith("http") and not (
                        s.startswith(base) or s.startswith("https://schema.org")
                        or s.startswith("http://www.w3.org/")):
                    problems.append(f"{rel}: JSON-LD absolute URL outside {base} -> {s[:70]}")
        # visible breadcrumb links must mirror the BreadcrumbList items exactly
        bc = re.search(r'<nav class="breadcrumbs[^"]*"[^>]*>(.*?)</nav>', src, re.S)
        if bc:
            hrefs = [base + h for h in re.findall(r'<li><a href="([^"]+)"', bc.group(1))]
            types = []
            for block in LD_RE.findall(src):
                try:
                    d = json.loads(block)
                except Exception:
                    continue
                if isinstance(d, dict) and d.get("@type") == "BreadcrumbList":
                    types.append(d)
            if types:
                items = [e.get("item") for e in types[0].get("itemListElement", [])]
                if hrefs + [canon] != items:
                    problems.append(
                        f"{rel}: breadcrumb items {items[:4]} != visible {hrefs + [canon]}")

    sm = os.path.join(ROOT, "sitemap.xml")
    if os.path.exists(sm):
        for loc in re.findall(r"<loc>([^<]+)</loc>", open(sm, encoding="utf-8").read()):
            if not loc.startswith(base + "/"):
                problems.append(f"sitemap.xml: loc outside {base}/ -> {loc[:70]}")


def check_robots(problems, host):
    """robots.txt must allow crawling and point at this host's sitemap."""
    if not host:
        return
    path = os.path.join(ROOT, "robots.txt")
    if not os.path.exists(path):
        problems.append("robots.txt: missing (run scripts/build-sitemap.py)")
        return
    lines = [l.strip() for l in open(path, encoding="utf-8").read().splitlines()]
    if "User-agent: *" not in lines:
        problems.append("robots.txt: missing 'User-agent: *'")
    if not any(l.startswith("Allow:") for l in lines):
        problems.append("robots.txt: missing an Allow rule")
    sitemaps = [l for l in lines if l.lower().startswith("sitemap:")]
    want = "Sitemap: https://" + host + "/sitemap.xml"
    if len(sitemaps) != 1 or sitemaps[0] != want:
        problems.append(f"robots.txt: sitemap lines {sitemaps} != [{want!r}]")


def check_config(problems, cfg):
    """site.json must carry a bare-domain host and an ISO lastmod. Several
    checks degrade silently when host is empty, so this fails loudly instead."""
    host = str(cfg.get("host") or "").strip()
    if not host:
        problems.append("site.json: host missing/empty (host checks would skip silently)")
    elif not re.match(r"^[A-Za-z0-9](?:[A-Za-z0-9.-]*[A-Za-z0-9])?\.[A-Za-z]{2,}$", host):
        problems.append(f"site.json: host {host!r} is not a bare domain")
    lm = str(cfg.get("lastmod") or "").strip()
    if not GIT_DATE_RE.match(lm):
        problems.append(f"site.json: lastmod {lm!r} is not YYYY-MM-DD")


POLICY_MENTION_RES = [
    (re.compile(r"\b(\d+)\s+countries\b", re.I), "countries"),
    (re.compile(r"\b(\d+)\s+provinces\b", re.I), "provinces"),
    (re.compile(r"\b(\d+)\s+ports\b", re.I), "ports"),
]


def visible_text(src):
    s = re.sub(r"<script\b.*?</script>", " ", src, flags=re.S | re.I)
    s = re.sub(r"<style\b.*?</style>", " ", s, flags=re.S | re.I)
    s = re.sub(r"<!--.*?-->", " ", s, flags=re.S)
    s = re.sub(r"<[^>]+>", " ", s)
    return html.unescape(s)


def check_policy_mentions(problems, html_files):
    """Every hardcoded country/province/port count in page copy must be a
    number the current dataset actually contains, so a dataset update cannot
    leave stale headline figures elsewhere on the site."""
    try:
        data = json.load(open(os.path.join(ROOT, "assets", "data", "policy.json"),
                              encoding="utf-8"))
    except Exception:
        return  # unreadable already reported by check_policy_parity
    allowed = {"countries": set(), "provinces": set(), "ports": set()}
    for key in ("unilateralVisaFree", "transit240"):
        v = (data.get(key) or {}).get("countryCount")
        if isinstance(v, int):
            allowed["countries"].add(v)
    for r in data.get("regional") or []:
        v = r.get("countryCount")
        if isinstance(v, int):
            allowed["countries"].add(v)
    # ASEAN tour-group nationality count: documented in methodology/log from NIA
    # c1699641 but not stored as a machine-readable dataset field.
    allowed["countries"].add(10)
    transit = data.get("transit240") or {}
    if isinstance(transit.get("openPorts"), int):
        allowed["ports"].add(transit["openPorts"])
    if isinstance(transit.get("provinces"), int):
        allowed["provinces"].add(transit["provinces"])
    if not (allowed["countries"] and allowed["ports"] and allowed["provinces"]):
        return
    for f in sorted(html_files):
        rel = "/" + os.path.relpath(f, ROOT).replace("\\", "/")
        if rel == "/404.html":
            continue
        text = visible_text(open(f, encoding="utf-8").read())
        for rx, kind in POLICY_MENTION_RES:
            for m in rx.finditer(text):
                n = int(m.group(1))
                if n not in allowed[kind]:
                    ctx = text[max(0, m.start() - 50):m.end() + 30]
                    problems.append(
                        f"{rel}: {m.group(0)!r} is not a dataset {kind} count "
                        f"{sorted(allowed[kind])} :: ...{ctx}...")


IMG_RE = re.compile(r"<img\b[^>]*>", re.S)
SRCSET_RE = re.compile(r'\bsrcset="([^"]+)"')


def check_media(problems, html_files):
    """Images need alt text (or aria-hidden), and every site-local srcset
    candidate must exist — srcset URLs are not covered by the href/src walk."""
    for f in sorted(html_files):
        rel = "/" + os.path.relpath(f, ROOT).replace("\\", "/")
        src = open(f, encoding="utf-8").read()
        for m in IMG_RE.finditer(src):
            tag = m.group(0)
            if not re.search(r"\balt=", tag) and 'aria-hidden="true"' not in tag:
                problems.append(f"{rel}: <img> without alt/aria-hidden")
        for ss in SRCSET_RE.findall(src):
            for part in ss.split(","):
                u = part.strip().split(" ")[0]
                if not u or not u.startswith("/"):
                    continue  # remote/data candidates are not ours to verify
                if not os.path.exists(os.path.join(ROOT, u.lstrip("/"))):
                    problems.append(f"{rel}: srcset target missing -> {u}")


def check_focus_styles(problems):
    """Keyboard users must be able to see focus and reach the skip link. The
    stylesheet must define a :focus-visible treatment and a visible skip-link
    state, otherwise the DOM being keyboard-reachable is not enough."""
    css_path = os.path.join(ROOT, "assets", "css", "site.css")
    if not os.path.exists(css_path):
        problems.append("site.css: missing")
        return
    css = open(css_path, encoding="utf-8").read()
    if ":focus-visible" not in css and ":focus" not in css:
        problems.append("site.css: no :focus/:focus-visible style (invisible keyboard focus)")
    if ".skip-link:focus" not in css:
        problems.append("site.css: .skip-link has no :focus state")


def check_search_action(problems, host):
    """Homepage JSON-LD must advertise a SearchAction pointing at the site's own
    /search/?q= endpoint, so the on-device search box is machine-discoverable."""
    path = os.path.join(ROOT, "index.html")
    if not os.path.exists(path):
        problems.append("index.html: missing")
        return
    src = open(path, encoding="utf-8").read()
    for block in LD_RE.findall(src):
        try:
            data = json.loads(block)
        except Exception:
            continue
        if isinstance(data, dict) and data.get("@type") == "WebSite":
            pa = data.get("potentialAction") or {}
            tgt_el = pa.get("target")
            tgt = str(tgt_el.get("urlTemplate") or "") if isinstance(tgt_el, dict) else ""
            want = "https://" + host + "/search/?q={search_term_string}"
            if pa.get("@type") != "SearchAction" or tgt != want:
                problems.append(f"index: WebSite SearchAction urlTemplate {tgt!r} != {want!r}")
            return
    problems.append("index: no WebSite JSON-LD with SearchAction")


def check_links(problems, html_files, host):
    """Every internal <a href> must resolve to a real file; same-page anchors
    must have a matching id. External mailto/tel/http links are skipped."""
    checked = external = 0
    base = ("https://" + host) if host else ""
    for f in sorted(html_files):
        relf = "/" + os.path.relpath(f, ROOT).replace("\\", "/")
        rel_dir = posixpath.dirname(relf)
        src = open(f, encoding="utf-8").read()
        for m in A_HREF_RE.finditer(src):
            href = (m.group(1) or "").strip()
            if not href:
                continue
            if href.startswith("#"):
                frag = href[1:]
                if frag and ('id="%s"' % frag) not in src and ("id='%s'" % frag) not in src:
                    problems.append(f"{relf}: broken same-page anchor {href}")
                continue
            if href.startswith(("mailto:", "tel:", "javascript:", "data:")):
                continue
            if href.startswith("//"):
                external += 1
                continue
            if href.startswith("http://") or href.startswith("https://"):
                if base and href.startswith(base + "/"):
                    path = href[len(base):]
                else:
                    external += 1
                    continue
            else:
                path = href
            path = path.split("#")[0].split("?")[0]
            if not path:
                continue
            parts = [p for p in path.split("/") if p not in ("", ".")]
            if ".." in parts:
                problems.append(f"{relf}: unsafe link {href}")
                continue
            target = os.path.join(ROOT, *[p.replace("\\", "/") for p in parts])
            if path.endswith("/"):
                target = os.path.join(target, "index.html")
            elif "." not in os.path.basename(target):
                if os.path.isdir(target):
                    target = os.path.join(target, "index.html")
                elif os.path.exists(target + ".html"):
                    target += ".html"
            if not os.path.exists(target):
                problems.append(f"{relf}: dead link -> {href}")
            else:
                checked += 1
    return checked, external


def norm_text(s):
    """Normalise markup/entity differences so JSON-LD text can be compared
    with the rendered FAQ copy."""
    s = re.sub(r"<[^>]+>", " ", s)
    s = html.unescape(s).replace("\u2019", "'").replace("\u2018", "'")
    s = s.replace("\u201c", '"').replace("\u201d", '"')
    return re.sub(r"\s+", " ", s).strip()


def resolve(base_dir, target):
    path = target.split("#")[0].split("?")[0]
    if not path:
        return None
    if path.startswith("/"):
        return os.path.join(ROOT, path.lstrip("/"))
    return os.path.normpath(os.path.join(base_dir, path))


def main():
    verbose = "-v" in sys.argv
    problems = []
    host = ""
    cfg = {}
    cfg_path = os.path.join(ROOT, "config", "site.json")
    if os.path.exists(cfg_path):
        try:
            cfg = json.load(open(cfg_path, encoding="utf-8"))
            host = str((cfg.get("host") or ""))
        except Exception:
            cfg = {}
            host = ""
    html_files = []
    for dirpath, dirnames, filenames in os.walk(ROOT):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for name in filenames:
            if name.endswith(".html"):
                html_files.append(os.path.join(dirpath, name))

    total_blocks = 0
    total_faq = 0
    total_visible_faq = 0
    total_breadcrumbs = 0
    total_breadcrumb_ld = 0
    total_entities = 0
    total_articles = 0
    total_links = 0
    total_imgs = 0

    for path in sorted(html_files):
        rel = "/" + os.path.relpath(path, ROOT).replace("\\", "/")
        src = open(path, encoding="utf-8").read()
        bc = []
        items = []

        blocks = LD_RE.findall(src)
        total_blocks += len(blocks)
        faq_ld_count = 0
        parsed = []
        for block in blocks:
            try:
                data = json.loads(block)
            except Exception as exc:
                problems.append(f"{rel}: JSON-LD parse failed ({str(exc)[:60]})")
                continue
            parsed.append(data)
            if isinstance(data, dict) and data.get("@type") == "FAQPage":
                n = len(data.get("mainEntity", []))
                total_faq += n
                faq_ld_count += n
                if n != 3:
                    problems.append(f"{rel}: FAQPage has {n} questions (expected 3)")

        visible_faq = len(re.findall(r'class="faq-item"', src))
        total_visible_faq += visible_faq
        if faq_ld_count != visible_faq:
            problems.append(
                f"{rel}: visible .faq-item={visible_faq} but FAQPage mainEntity={faq_ld_count}")

        # structured data must match the visible questions and answers word for word
        vis_items = re.findall(r'<details class="faq-item">(.*?)</details>', src, re.S)
        idx = 0
        for d in parsed:
            if not (isinstance(d, dict) and d.get("@type") == "FAQPage"):
                continue
            for q in d.get("mainEntity", []):
                if idx >= len(vis_items):
                    break
                v = vis_items[idx]
                idx += 1
                sum_m = re.search(r"<summary>(.*?)</summary>", v, re.S)
                q_name = norm_text(q.get("name", ""))
                if sum_m and q_name != norm_text(sum_m.group(1)):
                    problems.append(
                        f"{rel}: FAQ summary != JSON-LD name: {sum_m.group(1)[:40]!r}")
                ans = norm_text((q.get("acceptedAnswer") or {}).get("text", ""))
                body = norm_text(re.sub(r"<summary>.*?</summary>", " ", v, flags=re.S))
                if ans and ans not in body:
                    problems.append(
                        f"{rel}: FAQ answer text missing from visible item: {ans[:50]!r}")

        og_title = re.search(r'<meta property="og:title" content="(.*?)">', src)
        og_desc = re.search(r'<meta property="og:description" content="(.*?)">', src)
        title_m = re.search(r"<title>(.*?)</title>", src, re.S)
        desc_m = re.search(r'<meta name="description" content="(.*?)">', src, re.S)
        if title_m:
            tl = len(title_m.group(1))
            if not 10 <= tl <= 72:
                problems.append(f"{rel}: title length {tl} outside 10..72")
        if desc_m:
            dl = len(desc_m.group(1))
            if not 70 <= dl <= 165:
                problems.append(f"{rel}: description length {dl} outside 70..165")
        if title_m and og_title and html.unescape(title_m.group(1)) != html.unescape(og_title.group(1)):
            problems.append(f"{rel}: og:title != <title>")
        if desc_m and og_desc and html.unescape(desc_m.group(1)) != html.unescape(og_desc.group(1)):
            problems.append(f"{rel}: og:description != meta description")

        # social cards: every page needs an absolute og:image served from the
        # production host, and a large-image Twitter card to match.
        og_img = re.search(r'<meta property="og:image" content="([^"]+)">', src)
        if not og_img:
            problems.append(f"{rel}: missing og:image")
        else:
            img = og_img.group(1)
            base = "https://" + host
            if not img.startswith(base + "/"):
                problems.append(f"{rel}: og:image not absolute under {base}/ -> {img[:60]}")
            else:
                target = resolve(os.path.dirname(path), img[len(base):])
                if target and not os.path.exists(target):
                    problems.append(f"{rel}: og:image file missing -> {img}")
        card = re.search(r'<meta name="twitter:card" content="([^"]+)">', src)
        if card and card.group(1) != "summary_large_image":
            problems.append(
                f"{rel}: twitter:card={card.group(1)}, expected summary_large_image")
        og_url = re.search(r'<meta property="og:url" content="(.*?)">', src)
        if 'name="color-scheme"' not in src:
            problems.append(f"{rel}: missing color-scheme meta")
        if not og_title or not og_title.group(1).strip():
            problems.append(f"{rel}: missing og:title")
        if not og_desc or not og_desc.group(1).strip():
            problems.append(f"{rel}: missing og:description")
        canon_m = re.search(r'<link rel="canonical" href="(.*?)">', src)
        if not og_url:
            problems.append(f"{rel}: missing og:url")
        elif canon_m and og_url.group(1) != canon_m.group(1):
            problems.append(
                f"{rel}: og:url={og_url.group(1)} != canonical={canon_m.group(1)}")
        if 'name="twitter:card"' not in src:
            problems.append(f"{rel}: missing twitter:card")

        if rel not in ("/", "/index.html", "/404.html"):
            bc = re.findall(r'<nav class="breadcrumbs[^"]*".*?</nav>', src, re.S)
            if len(bc) != 1:
                problems.append(f"{rel}: expected exactly 1 breadcrumb nav, found {len(bc)}")
            else:
                total_breadcrumbs += 1
                items = re.findall(r"<li[^>]*>.*?</li>", bc[0], re.S)
                links = re.findall(r"<a [^>]*>", bc[0])
                if len(items) < 2 or len(links) != len(items) - 1:
                    problems.append(
                        f"{rel}: breadcrumb items={len(items)} links={len(links)} (need one unlinked current page)")
                if 'aria-current="page"' not in items[-1]:
                    problems.append(f"{rel}: breadcrumb last item is not the current page")

        types = [d.get("@type") for d in parsed if isinstance(d, dict)]
        m = re.match(r"^/(guides|destinations)/[^/]+/index\.html$", rel)
        if m:
            arts = [d for d in parsed if isinstance(d, dict) and d.get("@type") == "Article"]
            if len(arts) != 1:
                problems.append(f"{rel}: expected exactly 1 Article block, found {len(arts)}")
            else:
                total_articles += 1
                art = arts[0]
                if canon_m and art.get("mainEntityOfPage") != canon_m.group(1):
                    problems.append(f"{rel}: Article mainEntityOfPage != canonical")
                meta_m = re.search(
                    r'<script type="application/json" id="page-meta">(.*?)</script>', src, re.S)
                lv = json.loads(meta_m.group(1))["lastVerified"] if meta_m else None
                if not lv or art.get("dateModified") != lv:
                    problems.append(
                        f"{rel}: Article dateModified={art.get('dateModified')} != page lastVerified={lv}")
                if not (art.get("headline") or "").strip():
                    problems.append(f"{rel}: Article headline is empty")
        if rel in ("/", "/index.html"):
            missing = [t for t in ("Organization", "WebSite") if t not in types]
            if missing:
                problems.append(f"{rel}: missing site entities {missing}")
            else:
                total_entities += 1
                ws = next(d for d in parsed if isinstance(d, dict) and d.get("@type") == "WebSite")
                if canon_m and ws.get("url") != canon_m.group(1):
                    problems.append(f"{rel}: WebSite url != canonical")
        if bc:
            if "BreadcrumbList" not in types:
                problems.append(f"{rel}: breadcrumb nav has no BreadcrumbList block")
            else:
                total_breadcrumb_ld += 1
                bl = next(d for d in parsed if isinstance(d, dict) and d.get("@type") == "BreadcrumbList")
                elems = bl.get("itemListElement", [])
                if len(elems) != len(items):
                    problems.append(
                        f"{rel}: BreadcrumbList items={len(elems)} but visible breadcrumb items={len(items)}")
                elif canon_m and elems[-1].get("item") != canon_m.group(1):
                    problems.append(f"{rel}: BreadcrumbList last item != canonical")

        if '/assets/js/reveal.js' not in src:
            problems.append(f"{rel}: missing scroll-reveal script")

        # main navigation must expose the full section set on every page
        nav = re.search(r'<nav class="site-nav"[^>]*>(.*?)</nav>', src, re.S)
        if not nav:
            problems.append(f"{rel}: missing main site-nav")
        else:
            hrefs = set(re.findall(r'href="([^"]+)"', nav.group(1)))
            for needed in NAV_LINKS:
                if needed not in hrefs:
                    problems.append(f"{rel}: main nav missing link {needed}")

        # accessibility / structure invariants
        h1_count = len(re.findall(r"<h1[\s>]", src))
        if h1_count != 1:
            problems.append(f"{rel}: {h1_count} <h1> elements (expected 1)")
        mains = re.findall(r"<main\b[^>]*>", src)
        if len(mains) != 1:
            problems.append(f"{rel}: {len(mains)} <main> landmarks (expected 1)")
        for skip in re.findall(r'<a class="skip-link"[^>]*href="#([^"]+)"', src):
            if f'id="{skip}"' not in src:
                problems.append(f"{rel}: skip-link target #{skip} has no matching id")
        html_tag = re.search(r"<html\b[^>]*>", src)
        if not html_tag or not re.search(r'lang="[A-Za-z]{2,3}(?:-[A-Za-z0-9]+)*"', html_tag.group(0)):
            problems.append(f"{rel}: <html> missing a non-empty lang attribute")
        main_m = re.search(r"<main[^>]*>(.*?)</main>", src, re.S)
        if main_m:
            levels = [int(x) for x in re.findall(r"<h([1-6])[\s>]", main_m.group(1))]
            if not levels or levels[0] != 1:
                problems.append(f"{rel}: content does not start with an <h1>")
            else:
                for a, b in zip(levels, levels[1:]):
                    if b > a + 1:
                        problems.append(
                            f"{rel}: heading level skips h{a} -> h{b}")
                        break
        for tag in re.findall(r"<img\b[^>]*>", src):
            total_imgs += 1
            if not re.search(r'alt="[^"]+"', tag):
                problems.append(f"{rel}: <img> without a non-empty alt")
            if 'width="' not in tag or 'height="' not in tag:
                problems.append(f"{rel}: <img> without explicit width/height")
        for m in re.finditer(r"<a\b[^>]*href=\"[^\"]*\"[^>]*>\s*</a>", src):
            problems.append(f"{rel}: empty link text")

        for match in LINK_RE.findall(src):
            url = match
            if url.startswith(EXTERNAL):
                continue
            total_links += 1
            target = resolve(os.path.dirname(path), url)
            if target is None:
                continue
            if not os.path.exists(target):
                problems.append(f"{rel}: broken local link -> {url}")

        # responsive image candidates must resolve too (LINK_RE only sees src/href)
        for ss in re.findall(r'srcset="([^"]+)"', src):
            for part in ss.split(","):
                url = part.strip().split(" ")[0]
                if not url or url.startswith(EXTERNAL) or url.startswith("data:"):
                    continue
                target = resolve(os.path.dirname(path), url)
                if target is None:
                    continue
                if not os.path.exists(target):
                    problems.append(f"{rel}: broken srcset image -> {url}")

        if verbose:
            print(f"{rel}  ld={len(blocks)}")

    check_currency_fallback(problems)
    check_config(problems, cfg)
    check_search_action(problems, host)
    check_media(problems, html_files)
    check_focus_styles(problems)
    check_policy_parity(problems)
    check_policy_mentions(problems, html_files)
    check_inventories(problems, html_files)
    total_atom = check_atom(problems, html_files, host)
    total_rss = check_rss(problems, html_files, host)
    check_indexnow(problems, str(cfg.get("indexnow_key") or ""))
    total_search = check_search(problems, html_files)
    check_generated(problems)
    check_feed_dates(problems, host)
    check_hosts(problems, html_files, host)
    check_robots(problems, host)
    internal_links, external_links = check_links(problems, html_files, host)

    print(f"pages={len(html_files)} ld_blocks={total_blocks} faq_questions={total_faq} "
          f"visible_faq_items={total_visible_faq} breadcrumb_pages={total_breadcrumbs} "
          f"breadcrumb_ld_pages={total_breadcrumb_ld} entity_pages={total_entities} "
          f"article_pages={total_articles} local_links={total_links} images={total_imgs} "
          f"atom_entries={total_atom} rss_items={total_rss} search_entries={total_search} "
          f"internal_links={internal_links} external_links={external_links} problems={len(problems)}")
    for item in problems:
        print("  ! " + item)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
