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
    ("APPS_DATA", "data/apps.json"),
    ("PY_INSIGHTS", "data/insights.json"),
    ("VERIFICATION_META", "data/verification_meta.json"),
    ("VERIFICATION_SAMPLE", "data/verification_sample.json"),
    ("DEFEATED_APPS", "data/defeated_apps.json"),
    ("HUMAN_LOOP_ITEMS", "data/human_loop.json"),
]


def load_or_default(path):
    try:
        with open(path) as f:
            return json.load(f)
    except FileNotFoundError:
        print(f"  (skip) {path} not found, leaving current value", file=sys.stderr)
        return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--html", default="index.html")
    ap.add_argument("--repo-url", default="")
    args = ap.parse_args()

    with open(args.html) as f:
        html = f.read()

    for marker, path in REPLACEMENTS:
        data = load_or_default(path)
        if data is None:
            continue
        # Matches from the marker comment up to the statement-terminating ";\n" --
        # safe because json.dumps() with no indent never emits a raw newline, so
        # this works whether the marker still holds its pristine default ([]/null)
        # or a previously-injected payload (re-running this script is idempotent).
        pattern = re.compile(re.escape(f"/*__{marker}__*/") + r".*?;\n")
        payload = json.dumps(data)
        replacement = f"/*__{marker}__*/{payload};\n"
        new_html, n = pattern.subn(lambda m: replacement, html, count=1)
        if n == 0:
            print(f"  WARNING: marker for {marker} not found", file=sys.stderr)
        html = new_html
        print(f"  injected {path} -> {marker} ({len(payload)} bytes)")

    if args.repo_url:
        repo_json = json.dumps(args.repo_url)
        html, n = re.subn(r'const GITHUB_REPO_URL = ".*?";', lambda m: f"const GITHUB_REPO_URL = {repo_json};", html, count=1)
        if n:
            print(f"  injected repo URL -> {args.repo_url}")

    with open(args.html, "w") as f:
        f.write(html)
    print(f"wrote {args.html}")


if __name__ == "__main__":
    main()
