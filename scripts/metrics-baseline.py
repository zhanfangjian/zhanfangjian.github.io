#!/usr/bin/env python3
"""Capture a verifiable baseline of the deployed site's public signals.

Usage:
    python scripts/metrics-baseline.py

This is the account-free half of the measurement base: it needs no analytics
provider or API key. It fetches the live site over HTTPS and writes two
artifacts into metrics/ (committed as evidence):

  - metrics/baseline.json : structured results (machine-readable, diffable)
  - metrics/baseline.md   : human-readable snapshot with a UTC timestamp

Checks performed (all against the live host from config/site.json):
  * every URL in the local sitemap.xml returns HTTP 200, with TTFB and a
    handful of response headers recorded for the homepage;
  * the homepage still advertises the WebSite / SearchAction JSON-LD;
  * robots.txt carries a Sitemap: line pointing at this host;
  * atom.xml and rss.xml exist and carry one entry per sitemap URL;
  * /search/ and assets/data/search-index.json serve the full inventory;
  * the TLS certificate chain is valid and its notAfter date is recorded.

Exit code is non-zero when any check fails, so the script can also act as a
poor-man's uptime probe. Ranking and AI-citation probes are separate steps
(they depend on third-party APIs) and are not part of this script.
"""
import json
import os
import re
import socket
import ssl
import sys
import time
import urllib.request
import urllib.error
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_PATH = os.path.join(ROOT, "config", "site.json")
SITEMAP_PATH = os.path.join(ROOT, "sitemap.xml")
OUT_DIR = os.path.join(ROOT, "metrics")
UA = "Mozilla/5.0 (compatible; china-inbound-site-baseline/1.0; +https://zhanfangjian.github.io/methodology/)"
LOC_RE = re.compile(r"<loc>(.*?)</loc>")
SEARCH_ACTION_RE = re.compile(r'"@type":"SearchAction","target":\{"@type":"EntryPoint","urlTemplate":"[^"]*/search/\?q=\{search_term_string\}"\}')
TIMEOUT = 15


def load_host():
    with open(CONFIG_PATH, encoding="utf-8") as fh:
        cfg = json.load(fh)
    return cfg["host"].strip("/")


def local_sitemap_urls(host):
    src = open(SITEMAP_PATH, encoding="utf-8").read()
    return [u.strip() for u in LOC_RE.findall(src) if u.strip()]


def fetch(url, method="GET"):
    """Return (status, headers_dict, body_bytes, ttfb_seconds)."""
    req = urllib.request.Request(url, method=method, headers={"User-Agent": UA})
    t0 = time.monotonic()
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
            body = resp.read()
            ttfb = time.monotonic() - t0
            return resp.status, dict(resp.headers), body, ttfb
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers or {}), b"", time.monotonic() - t0
    except Exception as e:  # noqa: BLE001 - record anything network-ish as a failure
        return None, {}, str(e).encode("utf-8"), time.monotonic() - t0


def fetch_retry(url, attempts=2, pause=1.5):
    """Retry once on a transient blip; return (status, headers, body, ttfb, attempts_used)."""
    status, headers, body, ttfb = None, {}, b"", 0.0
    for i in range(attempts):
        if i:
            time.sleep(pause)
        status, headers, body, ttfb = fetch(url)
        if status == 200:
            return status, headers, body, ttfb, i + 1
    return status, headers, body, ttfb, attempts


def tls_not_after(host):
    ctx = ssl.create_default_context()
    with socket.create_connection((host, 443), timeout=TIMEOUT) as sock:
        with ctx.wrap_socket(sock, server_hostname=host) as ss:
            cert = ss.getpeercert()
    return cert.get("notAfter", "")


def main():
    host = load_host()
    base = "https://" + host
    urls = local_sitemap_urls(host)
    if not urls:
        print("metrics-baseline: local sitemap.xml has no <loc> entries")
        return 1

    checks = []
    counts = {"content_pages": len(urls)}

    # --- per-URL liveness -------------------------------------------------
    bad = []
    ttbfs = []
    retries = 0
    for u in urls:
        status, _headers, _body, ttfb, used = fetch_retry(u)
        if used > 1:
            retries += 1
        ttbfs.append(ttfb)
        if status != 200:
            bad.append(f"{u} -> {status if status is not None else 'network error'}")
    checks.append(("sitemap URLs all HTTP 200", not bad,
                   f"{len(urls)} urls; retries={retries}; failures: {bad[:5] if bad else 'none'}"))
    counts["liveness_retries"] = retries
    counts["ttfb_ms_avg"] = round(sum(ttbfs) / len(ttbfs) * 1000) if ttbfs else None
    counts["ttfb_ms_max"] = round(max(ttbfs) * 1000) if ttbfs else None

    # --- homepage + headers ----------------------------------------------
    h_status, h_headers, h_body, _ = fetch(base + "/")
    home_ok = h_status == 200
    sa = bool(SEARCH_ACTION_RE.search(h_body.decode("utf-8", "replace"))) if home_ok else False
    checks.append(("homepage 200", home_ok, f"status={h_status}"))
    checks.append(("homepage SearchAction JSON-LD present", sa, "regex match on live HTML"))
    counts["home_headers"] = {k.lower(): v for k, v in h_headers.items()
                              if k.lower() in ("server", "content-type", "cache-control",
                                               "last-modified", "age", "x-cache", "etag")}

    # --- robots / feeds / search surface ----------------------------------
    r_status, _rh, r_body, _ = fetch(base + "/robots.txt")
    robots_txt = r_body.decode("utf-8", "replace")
    robots_ok = r_status == 200 and f"Sitemap: {base}/sitemap.xml" in robots_txt
    checks.append(("robots.txt advertises sitemap", robots_ok, f"status={r_status}"))

    live_locs = []
    sm_status, _sh, sm_body, _ = fetch(base + "/sitemap.xml")
    if sm_status == 200:
        live_locs = [u.strip() for u in LOC_RE.findall(sm_body.decode("utf-8", "replace"))]
    sm_ok = sm_status == 200 and set(live_locs) == set(urls)
    checks.append(("live sitemap matches local inventory", sm_ok,
                   f"live={len(live_locs)} local={len(urls)}"))

    for name, pattern in (("atom.xml", r"<entry>"), ("rss.xml", r"<item>")):
        st, _hh, body, _ = fetch(base + "/" + name)
        n = len(re.findall(pattern, body.decode("utf-8", "replace"))) if st == 200 else 0
        checks.append((f"{name} carries full inventory", st == 200 and n == len(urls),
                       f"status={st} entries={n} expected={len(urls)}"))

    s_status, _sh2, s_body, _ = fetch(base + "/search/")
    checks.append(("search page serves", s_status == 200, f"status={s_status}"))
    si_status, _sih, si_body, _ = fetch(base + "/assets/data/search-index.json")
    idx_n = None
    if si_status == 200:
        try:
            idx_n = len(json.loads(si_body.decode("utf-8")).get("pages", []))
        except Exception:  # noqa: BLE001
            idx_n = None
    checks.append(("search index serves full inventory",
                   si_status == 200 and idx_n == len(urls),
                   f"status={si_status} pages={idx_n} expected={len(urls)}"))

    # --- TLS ---------------------------------------------------------------
    try:
        na = tls_not_after(host)
        checks.append(("TLS certificate retrievable", bool(na), f"notAfter={na}"))
    except Exception as e:  # noqa: BLE001
        checks.append(("TLS certificate retrievable", False, str(e)))

    # --- write artifacts ----------------------------------------------------
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    failed = [c for c in checks if not c[1]]
    result = {
        "captured_at": ts,
        "host": host,
        "counts": counts,
        "checks": [{"name": n, "ok": ok, "detail": d} for n, ok, d in checks],
        "failed": len(failed),
    }
    os.makedirs(OUT_DIR, exist_ok=True)
    json_path = os.path.join(OUT_DIR, "baseline.json")
    md_path = os.path.join(OUT_DIR, "baseline.md")
    with open(json_path, "w", encoding="utf-8") as fh:
        json.dump(result, fh, ensure_ascii=False, indent=2)
        fh.write("\n")

    lines = [
        f"# Live baseline — {ts}",
        "",
        f"Host: `{host}` · content pages in sitemap: **{len(urls)}**",
        "",
        "| Check | Result | Detail |",
        "| --- | --- | --- |",
    ]
    for n, ok, d in checks:
        lines.append(f"| {n} | {'PASS' if ok else 'FAIL'} | {d.replace('|', '/')} |")
    lines += [
        "",
        f"TTFB (GET, first byte): avg **{counts['ttfb_ms_avg']} ms**, max **{counts['ttfb_ms_max']} ms**.",
        "",
        "Homepage headers:",
        "",
        "```",
        json.dumps(counts.get("home_headers", {}), indent=2, ensure_ascii=False),
        "```",
        "",
        f"Raw data: `metrics/baseline.json`. Regenerate with `python scripts/metrics-baseline.py`.",
        "",
    ]
    with open(md_path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines))

    for n, ok, d in checks:
        print(f"[{'OK' if ok else '!!'}] {n}: {d}")
    print(f"metrics: {len(failed)} failed check(s); wrote {json_path} and {md_path}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
