# Live baseline — 2026-11-30T03:58:16Z

Host: `zhanfangjian.github.io` · content pages in sitemap: **33**

| Check | Result | Detail |
| --- | --- | --- |
| sitemap URLs all HTTP 200 | FAIL | 33 urls; retries=1; failures: ['https://zhanfangjian.github.io/guides/__probe__/ -> 404'] |
| homepage 200 | PASS | status=200 |
| homepage SearchAction JSON-LD present | PASS | regex match on live HTML |
| robots.txt advertises sitemap | PASS | status=200 |
| live sitemap matches local inventory | FAIL | live=32 local=33 |
| atom.xml carries full inventory | FAIL | status=200 entries=32 expected=33 |
| rss.xml carries full inventory | FAIL | status=200 entries=32 expected=33 |
| search page serves | PASS | status=200 |
| search index serves full inventory | FAIL | status=200 pages=32 expected=33 |
| TLS certificate retrievable | PASS | notAfter=Dec 29 23:44:45 2026 GMT |

TTFB (GET, first byte): avg **337 ms**, max **1203 ms**.

Homepage headers:

```
{
  "server": "GitHub.com",
  "content-type": "text/html; charset=utf-8",
  "last-modified": "Mon, 30 Nov 2026 03:44:51 GMT",
  "etag": "\"6b0cf133-4069\"",
  "cache-control": "max-age=600",
  "age": "590",
  "x-cache": "HIT"
}
```

Raw data: `metrics/baseline.json`. Regenerate with `python scripts/metrics-baseline.py`.
