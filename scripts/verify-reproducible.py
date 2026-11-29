#!/usr/bin/env python3
"""Verify every generated artifact is byte-for-byte reproducible.

Usage:
    python scripts/verify-reproducible.py

Hashes robots.txt, sitemap.xml, atom.xml, rss.xml, search-index.json and
llms-full.txt, re-runs all five builders in a fixed order, then hashes again.
Any byte difference means a generator depends on hidden state (clock, set
ordering, previous file contents) and would produce phantom diffs or mask real
ones in review; the command exits non-zero listing the drifted files.
"""
import hashlib
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GENERATED = [
    "robots.txt",
    "sitemap.xml",
    "atom.xml",
    "rss.xml",
    os.path.join("assets", "data", "search-index.json"),
    "llms-full.txt",
]
BUILDERS = [
    "build-sitemap.py",
    "build-atom.py",
    "build-rss.py",
    "build-search-index.py",
    "build-llms-full.py",
]


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def snapshot():
    out = {}
    for rel in GENERATED:
        p = os.path.join(ROOT, rel.replace("/", os.sep))
        if not os.path.exists(p):
            print(f"MISSING generated file: {rel}")
            continue
        out[rel] = sha256(p)
    return out


def main():
    missing = [r for r in GENERATED
               if not os.path.exists(os.path.join(ROOT, r.replace("/", os.sep)))]
    if missing:
        print("ERROR: generated files missing; run the builders first:")
        for r in missing:
            print("  " + r)
        return 1

    before = snapshot()
    for builder in BUILDERS:
        proc = subprocess.run([sys.executable, os.path.join("scripts", builder)],
                              cwd=ROOT, capture_output=True, text=True)
        if proc.returncode != 0:
            print(f"ERROR: {builder} failed:\n{proc.stdout}{proc.stderr}")
            return 1
    after = snapshot()

    drifted = sorted(r for r in before if before[r] != after.get(r))
    for rel in drifted:
        print(f"DRIFTED  {rel}  {before[rel][:12]} -> {after.get(rel, 'gone')[:12]}")
    for rel in sorted(set(after) - set(before)):
        print(f"NEW      {rel}")
    n = len(GENERATED) - len(drifted)
    print(f"reproducible: {n}/{len(GENERATED)} files byte-identical after rebuild")
    return 1 if drifted else 0


if __name__ == "__main__":
    sys.exit(main())
