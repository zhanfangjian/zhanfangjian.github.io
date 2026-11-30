#!/usr/bin/env python3
"""Run the project's local gates in one command, in a fixed order.

Usage:
    python scripts/preflight.py              # static gates only
    python scripts/preflight.py --runtime   # + selftest test and page scan

Order: rebuild every generator → verify the rebuild was byte-reproducible →
check-site.py (inventory, structured data, feeds, hosts, links, media, policy)
→ check-contrast.py. With --runtime it then runs node scripts/selftest.mjs test
and scan on spare ports. Exits non-zero if any step fails, naming the step.
"""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PY = sys.executable


def run(label, argv, timeout=600):
    proc = subprocess.run(argv, cwd=ROOT, capture_output=True, text=True,
                          timeout=timeout)
    tail = (proc.stdout or "").strip().splitlines()[-1:] or [""]
    status = "OK" if proc.returncode == 0 else f"FAIL({proc.returncode})"
    print(f"[{status}] {label}: {tail[0][:120]}")
    if proc.returncode != 0:
        detail = (proc.stdout or "") + (proc.stderr or "")
        for line in detail.strip().splitlines()[-6:]:
            print("    " + line[:160])
    return proc.returncode == 0


def main():
    args = sys.argv[1:]
    runtime = "--runtime" in args
    failures = []

    builders = ["build-perf.py", "build-sitemap.py", "build-atom.py", "build-rss.py",
                "build-search-index.py", "build-llms-full.py"]
    rebuilt = True
    for b in builders:
        if not run(f"rebuild {b}", [PY, os.path.join("scripts", b)]):
            failures.append(f"rebuild {b}")
            rebuilt = False
    if not rebuilt:
        print("PREFLIGHT FAILED: generator step failed")
        return 1

    steps = [
        ("verify reproducible", [PY, "scripts/verify-reproducible.py"]),
        ("check-site", [PY, "scripts/check-site.py"]),
        ("check-contrast", [PY, "scripts/check-contrast.py"]),
        ("check-perf-hints", [PY, "scripts/check-perf-hints.py"]),
    ]
    if runtime:
        steps += [
            ("selftest test", ["node", "scripts/selftest.mjs", "test", "18899", "18997"]),
            ("selftest scan", ["node", "scripts/selftest.mjs", "scan", "18899", "18997"]),
        ]
    for label, argv in steps:
        if not run(label, argv, timeout=900):
            failures.append(label)

    if failures:
        print(f"PREFLIGHT FAILED: {len(failures)} step(s): {', '.join(failures)}")
        return 1
    total = len(builders) + len(steps)
    print(f"PREFLIGHT PASSED: all {total} steps green")
    return 0


if __name__ == "__main__":
    sys.exit(main())
