#!/usr/bin/env python3
"""WCAG contrast audit for the site design tokens.

Reads assets/css/site.css, extracts the light (:root) and dark
(prefers-color-scheme) token values, and checks the intended foreground /
background pairs against WCAG 2.1 thresholds:

  * normal text  -> 4.5:1
  * large text / UI -> 3:1 (marked "large" in PAIRS below)

Exit code 0 = all pairs pass, 1 = at least one failure.
Usage: python scripts/check-contrast.py [-v]
"""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CSS = os.path.join(ROOT, "assets", "css", "site.css")

# name -> (light value, dark value); values are hex strings
TOKEN_RE = re.compile(r"(--[\w-]+):\s*(#[0-9a-fA-F]{3,8})")

# (foreground token, background token, kind, usage)
PAIRS = [
    ("--ink", "--bg", "normal", "body text on page background"),
    ("--ink", "--surface", "normal", "body text on cards/tables"),
    ("--muted", "--bg", "normal", "captions and meta text"),
    ("--muted", "--surface", "normal", "captions on cards"),
    ("--ink-soft", "--bg", "normal", "hero lede and soft emphasis text"),
    ("--ink-soft", "--surface", "normal", "soft emphasis text on cards"),
    ("--brand", "--surface", "normal", "links and brand text"),
    ("--brand", "--bg", "normal", "links over page background"),
    ("--brand", "--brand-soft", "normal", "current nav item / soft highlight"),
    ("--brand-dark", "--surface", "large", "hover state and strong headings"),
    ("--accent", "--accent-soft", "normal", "success notices"),
    ("--warn", "--warn-soft", "normal", "warning notices"),
    ("--info", "--info-soft", "normal", "info notices"),
    ("--ink", "--surface-2", "normal", "text on tinted panels"),
    ("#ffffff", "--brand-solid", "normal", "primary button label"),
    ("#ffffff", "--accent-solid", "normal", "accent button / badge label"),
    ("#ffffff", "#d2243f", "normal", "step number and logo gradient end"),
]


def parse_tokens(css):
    """Return {theme: {token: hex}} for 'light' and 'dark'."""
    themes = {"light": {}, "dark": {}}
    theme = "light"
    for line in css.splitlines():
        s = line.strip()
        if s.startswith("@media (prefers-color-scheme: dark)"):
            theme = "dark"
        m = TOKEN_RE.search(s)
        if m:
            themes[theme][m.group(1)] = m.group(2)
    return themes


def hex_to_rgb(value):
    v = value.lstrip("#")
    if len(v) == 3:
        v = "".join(c * 2 for c in v)
    return tuple(int(v[i:i + 2], 16) for i in (0, 2, 4))


def luminance(rgb):
    def channel(c):
        c = c / 255.0
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (channel(c) for c in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def ratio(fg, bg):
    l1, l2 = sorted((luminance(hex_to_rgb(fg)), luminance(hex_to_rgb(bg))), reverse=True)
    return (l1 + 0.05) / (l2 + 0.05)


def main():
    verbose = "-v" in sys.argv
    css = open(CSS, encoding="utf-8").read()
    themes = parse_tokens(css)
    failures = []
    rows = []
    for fg, bg, kind, usage in PAIRS:
        need = 3.0 if kind == "large" else 4.5
        for theme in ("light", "dark"):
            f = themes[theme].get(fg, fg)
            b = themes[theme].get(bg, bg)
            if not f.startswith("#") or not b.startswith("#"):
                failures.append(f"{theme}: missing token {fg} or {bg}")
                continue
            r = ratio(f, b)
            ok = r >= need
            rows.append((theme, fg, bg, kind, usage, r, ok))
            if not ok:
                failures.append(
                    f"{theme}: {fg} on {bg} = {r:.2f}:1 ({usage}), needs {need}:1")
    print(f"themes=2 pairs={len(rows)} failures={len(failures)}")
    for row in rows:
        theme, fg, bg, kind, usage, r, ok = row
        if verbose or not ok:
            flag = "ok  " if ok else "FAIL"
            print(f"  {flag} {theme:<5} {fg:<14} on {bg:<14} {r:5.2f}:1  {kind:<6} {usage}")
    for item in failures:
        print("  ! " + item)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
