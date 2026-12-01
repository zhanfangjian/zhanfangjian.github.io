# China Arrival Guide

An independent, source-linked field guide to entry rules and practical travel in China for foreign visitors. Plain English, every claim dated and linked to its primary source (mainly the National Immigration Administration and the Ministry of Foreign Affairs).

**Live site:** https://zhanfangjian.github.io/

## Stack

Pure static site — hand-written HTML/CSS/JS, no framework, no build step, no external CDN requests. The only policy data sources are `assets/data/policy.json` and `assets/data/rates.json`; pages render their figures from those files.

## Layout

```
index.html                  home
llms.txt, llms-full.txt     AI-crawler reading guide (short) + whole site as plain text
guides/<slug>/              17 practical guides (visa application, transit, Hainan, budget, safety, ...)
destinations/<city>/        9 city starter guides
tools/                      visa checker, currency converter, packing checklist
methodology/, policy-log/   method statement and dated change log
scripts/                    validation + build tooling (Python, stdlib only)
config/site.json            production host used for absolute URLs
assets/fonts/               self-hosted Fraunces + Inter variable fonts (OFL, latin subsets)
```

## Local checks

Run from the repository root; each must finish clean before pushing:

```
python scripts/check-site.py        # structure, a11y, links, data parity, social cards
python scripts/check-contrast.py    # WCAG contrast tokens across light/dark themes
```

For an interactive gate after tool or layout changes (needs a local Chrome; it serves
the site itself on 127.0.0.1 and drives it over CDP):

```
node scripts/selftest.mjs            # 45 assertions: tool behaviour, XSS/boundary inputs,
                                     # storage recovery, 8 breakpoints, reduced motion, print,
                                     # search, rss, accessible names, tab order
node scripts/selftest.mjs scan       # every page once: zero console errors, zero failed
                                     # requests, intact page chrome, then robots/sitemap/
                                     # atom/rss must serve the full page inventory
node scripts/selftest.mjs scan --base https://zhanfangjian.github.io/
                                     # same scan against the deployed site (cache disabled,
                                     # waits for network quiet, main document must be HTTP 200)
```

Both accept explicit ports as trailing arguments, e.g. `node scripts/selftest.mjs scan 8899 9799`; with `--base` the first port given is the CDP port. Both exit non-zero when any assertion fails or a page is flagged; the original guard (`process.exitCode === 0`, always false because the default is `undefined`) let every failing run exit 0 until it was fixed and regression-verified.

To regenerate `robots.txt` / `sitemap.xml` and absolute-ise canonical, og:url and JSON-LD after changing the host or adding pages:

```
python scripts/build-sitemap.py
```

Each sitemap entry's `lastmod` is that page's last Git commit date (falling back to the configured `lastmod` when Git cannot answer), so modification dates stay truthful per page.

`check-site.py` also verifies every internal `<a href>` resolves to a real file (same-page anchors must have a matching `id`; mailto/tel/external links are skipped), that images carry `alt` (or `aria-hidden`), every site-local `srcset` candidate exists, and the stylesheet defines a visible `:focus`/`:focus-visible` treatment plus a `.skip-link:focus` state, and that all emitted absolute URLs stay under the configured host: each page's canonical must equal `https://<host><its path>`, every JSON-LD string URL must be on-host (schema.org/W3C namespaces excepted), the BreadcrumbList items must mirror the visible breadcrumb links exactly, all `sitemap.xml` locs must use the host, and `robots.txt` must allow crawling and reference exactly this host's `/sitemap.xml` — run it after moving or renaming any page or changing the host.

It further enforces generator freshness: the sitemap URL set must equal the page inventory and every `<lastmod>` must match that page's last Git commit date; `llms-full.txt` must contain every page title; and every atom/rss entry date must equal that page's Git commit date (feed-level `updated`/`lastBuildDate` = newest page). If it fails after an edit, rebuild with:

```
python scripts/build-perf.py && python scripts/build-sitemap.py && python scripts/build-atom.py && python scripts/build-rss.py && python scripts/build-search-index.py && python scripts/build-llms-full.py
```

Performance hints are applied to every page by:

```
python scripts/build-perf.py
```

It idempotently adds a font preload pair for the self-hosted variable fonts (`fraunces-var-latin.woff2`, `inter-var-latin.woff2` — the CSS already uses `font-display: swap`, preloading closes the blank-text window on first visit) and `decoding="async"` to every `<img>` that lacks it, keeping image decoding off the main thread. Re-running changes nothing once applied.

The hints are gated: `check-perf-hints.py` (part of `preflight.py`) fails when any page is missing either font preload, any image lacks `decoding="async"`, or a `rel="preload"` target does not exist on disk.

Confirm the generators are deterministic (a second full rebuild must reproduce every artifact byte-for-byte):

```
python scripts/verify-reproducible.py
```

It also validates `config/site.json` itself (bare-domain host, ISO `lastmod`) so a bad host cannot silently degrade the host checks, and scans visible page copy for hardcoded country/province/port counts that no longer appear in `policy.json`, catching stale headline figures beyond the already-checked spans and tables.

After any content change, regenerate `llms-full.txt` (the whole site as one plain-text file, linked from `llms.txt`):

```
python scripts/build-llms-full.py
```

Site search lives at `/search/` (on-device only, no server calls): its index is rebuilt with every edit and the nav entry is injected into all pages. Results are linkable — `/search/?q=visa` prefills the box, and submitting a query rewrites the URL to the same shareable form via `history.replaceState`. The homepage's `WebSite` JSON-LD advertises a `SearchAction` pointing at that endpoint, and `check_search_action()` fails on any drift between the two. `check-site.py` also compares each index entry against the page it came from — title, description, canonical URL and the full extracted body text — so stale search snippets cannot survive an edit:

```
python scripts/build-search-index.py
```

The Atom feed (`atom.xml`, one entry per content page, dates from Git) is built by:

```
python scripts/build-atom.py
```

It also idempotently inserts the `<link rel="alternate" type="application/atom+xml">` tag into every content page's head; `check-site.py` fails on any drift between the feed and the pages.

An RSS 2.0 twin (`rss.xml`) exists for readers/tools that only understand RSS, built by:

```
python scripts/build-rss.py
```

Same page inventory, Git-stamped `pubDate`s, and an idempotent `<link rel="alternate" type="application/rss+xml">` head tag on every content page; `check-site.py` fails if the item set, titles, descriptions or dates drift from the pages.

IndexNow instant-indexing is enabled: the key lives in `config/site.json`
(`indexnow_key`) and its file `<key>.txt` at the site root must contain exactly that
key — `check-site.py` verifies both. To ping Bing/Yandex after a release:

```
curl -s -o /dev/null -w '%{http_code}\n' \
  -X POST -H 'Content-Type: application/json;charset=UTF-8' \
  -d '{"host":"china-arrival-guide.pages.dev","key":"a28384c1faaf1f98120d554d","urlList":["https://china-arrival-guide.pages.dev/"]}' \
  https://api.indexnow.org/indexnow      # 202 = accepted; the old form-encoded body now returns 415
```

## Deployment

The site is served by **Cloudflare Pages** via direct upload (no git build step). `python ../cf-deploy.py rest china-arrival-guide` stages the page tree (excluding `.git`, scripts, tooling and everything except `config/site.json`), hashes every asset with BLAKE3, uploads them through the Cloudflare assets API (`GET .../upload-token` → `/pages/assets/upload`) and creates the deployment from the resulting manifest (`POST /accounts/{id}/pages/projects/{name}/deployments`); it needs the `CLOUDFLARE_API_TOKEN` and `CLOUDFLARE_ACCOUNT_ID` environment variables (`Pages:Edit` + `Account:Read`). The live URL is `https://china-arrival-guide.pages.dev/`. Set `"host"` in `config/site.json` before regenerating absolute URLs.

The whole local gate suite can run in one command (rebuild all generators → byte-reproducibility check → `check-site.py` → `check-contrast.py`; add `--runtime` to also run the interactive test and page scan):

```
python scripts/preflight.py            # static gates
python scripts/preflight.py --runtime # + node selftest test & scan
```

Every push to `main` and every pull request runs the static half of that suite in GitHub Actions (`.github/workflows/preflight.yml`, ubuntu-latest, Python 3.12). The runtime checks stay local because they need a Chrome DevTools client.

Live baseline (no analytics provider or API key needed): `python scripts/metrics-baseline.py` probes the deployed host — liveness of every sitemap URL with TTFB, homepage headers, TLS expiry, robots/sitemap/feed/search-index parity, SearchAction markup — and writes a dated snapshot to `metrics/baseline.md` / `metrics/baseline.json`; it exits non-zero on any failure. Ranking and AI-citation snapshots are recorded on the methodology page.

## Editorial rules

- Policy figures live only in `assets/data/*.json`; never hand-copy them into prose. `check-site.py` fails on any drift.
- Every content change is recorded in the `policy-log` page and reflected in the methodology changelog.
- Validation gates are part of the delivery: a change that leaves `problems > 0` does not ship.
