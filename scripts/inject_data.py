#!/usr/bin/env python3
"""Inject the final dataset + insights + verification artifacts into index.html.

index.html ships with literal placeholder markers in its inline <script> block
(e.g. `/*__APPS_DATA__*/[]`) so the page is valid, openable HTML even before this
step runs. This script replaces each marker with the real JSON payload, in place.

Usage:
    python3 scripts/inject_data.py --repo-url https://github.com/<org>/<repo>
"""
import argparse
import json
import re
import sys

REPLACEMENTS = [
    ("APPS_DATA", "data/apps.json", "[]"),
    ("PY_INSIGHTS", "data/insights.json", "null"),
    ("VERIFICATION_META", "data/verification_meta.json", "null"),
    ("VERIFICATION_SAMPLE", "data/verification_sample.json", "[]"),
    ("DEFEATED_APPS", "data/defeated_apps.json", "[]"),
    ("HUMAN_LOOP_ITEMS", "data/human_loop.json", "[]"),
]


def load_or_default(path, default_literal):
    try:
        with open(path) as f:
            return json.load(f)
    except FileNotFoundError:
        print(f"  (skip) {path} not found, leaving default {default_literal}", file=sys.stderr)
        return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--html", default="index.html")
    ap.add_argument("--repo-url", default="")
    args = ap.parse_args()

    with open(args.html) as f:
        html = f.read()

    for marker, path, default_literal in REPLACEMENTS:
        data = load_or_default(path, default_literal)
        if data is None:
            continue
        pattern = re.compile(re.escape(f"/*__{marker}__*/") + re.escape(default_literal))
        payload = json.dumps(data)
        replacement = f"/*__{marker}__*/{payload}"
        new_html, n = pattern.subn(lambda m: replacement, html, count=1)
        if n == 0:
            print(f"  WARNING: marker for {marker} not found or already replaced", file=sys.stderr)
        html = new_html
        print(f"  injected {path} -> {marker} ({len(payload)} bytes)")

    if args.repo_url:
        repo_json = json.dumps(args.repo_url)
        html, n = re.subn(r'"__GITHUB_REPO_URL__"', lambda m: repo_json, html, count=1)
        if n:
            print(f"  injected repo URL -> {args.repo_url}")

    with open(args.html, "w") as f:
        f.write(html)
    print(f"wrote {args.html}")


if __name__ == "__main__":
    main()
