# Live baseline — 2026-11-30T02:17:15Z

Host: `zhanfangjian.github.io` · content pages in sitemap: **30**

| Check | Result | Detail |
| --- | --- | --- |
| sitemap URLs all HTTP 200 | PASS | 30 urls; failures: none |
| homepage 200 | PASS | status=200 |
| homepage SearchAction JSON-LD present | PASS | regex match on live HTML |
| robots.txt advertises sitemap | PASS | status=200 |
| live sitemap matches local inventory | PASS | live=30 local=30 |
| atom.xml carries full inventory | PASS | status=200 entries=30 expected=30 |
| rss.xml carries full inventory | PASS | status=200 entries=30 expected=30 |
| search page serves | PASS | status=200 |
| search index serves full inventory | PASS | status=200 pages=30 expected=30 |
| TLS certificate retrievable | PASS | notAfter=Dec 29 23:44:45 2026 GMT |

TTFB (GET, first byte): avg **606 ms**, max **1469 ms**.

Homepage headers:

```
{
  "server": "GitHub.com",
  "content-type": "text/html; charset=utf-8",
  "last-modified": "Mon, 30 Nov 2026 02:02:12 GMT",
  "etag": "\"6b0cd924-3f79\"",
  "cache-control": "max-age=600",
  "age": "17",
  "x-cache": "HIT"
}
```

Raw data: `metrics/baseline.json`. Regenerate with `python scripts/metrics-baseline.py`.
