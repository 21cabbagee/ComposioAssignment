#!/usr/bin/env python3
"""Assemble the final 100-app dataset from per-category research agent outputs.

Each research agent (one per category, see README) independently investigates 10 apps
against live docs and returns a JSON array of app records. This script merges those
10 arrays, validates every record against the required schema, sorts by id, and writes
the master dataset used by the rest of the pipeline (analyze.py, verify_sample.py) and
by index.html.

Usage:
    python3 scripts/build_dataset.py data/raw/*.json -o data/apps.json
"""
import argparse
import glob
import html
import json
import sys

STRING_FIELDS = [
    "app", "category", "description", "self_serve_detail", "api_surface",
    "mcp_detail", "blocker", "evidence_url", "research_notes",
]
LIST_STRING_FIELDS = ["auth_methods", "api_style"]


def unescape_record(record):
    """Research agents sometimes copy raw page text that still has HTML entities
    (e.g. '&amp;' from a scraped page). Clean it up once here rather than per-file."""
    for key in STRING_FIELDS:
        if isinstance(record.get(key), str):
            record[key] = html.unescape(record[key])
    for key in LIST_STRING_FIELDS:
        if isinstance(record.get(key), list):
            record[key] = [html.unescape(v) if isinstance(v, str) else v for v in record[key]]
    return record

REQUIRED_KEYS = {
    "id", "app", "category", "description", "auth_methods", "self_serve_status",
    "self_serve_detail", "api_surface", "api_style", "mcp_presence", "mcp_detail",
    "buildability_verdict", "blocker", "evidence_url", "confidence", "research_notes",
}
VALID_AUTH = {"OAuth2", "API Key", "Basic", "Token", "Other"}
VALID_SELF_SERVE = {"Self-serve", "Gated", "Mixed"}
VALID_MCP = {"Official MCP", "Community MCP", "None found"}
VALID_BUILD = {"Ready", "Buildable with friction", "Blocked"}
VALID_CONFIDENCE = {"High", "Medium", "Low"}


def validate(record, errors):
    missing = REQUIRED_KEYS - record.keys()
    if missing:
        errors.append(f"id={record.get('id')}: missing keys {missing}")
        return
    if record["self_serve_status"] not in VALID_SELF_SERVE:
        errors.append(f"id={record['id']}: bad self_serve_status {record['self_serve_status']!r}")
    if record["mcp_presence"] not in VALID_MCP:
        errors.append(f"id={record['id']}: bad mcp_presence {record['mcp_presence']!r}")
    if record["buildability_verdict"] not in VALID_BUILD:
        errors.append(f"id={record['id']}: bad buildability_verdict {record['buildability_verdict']!r}")
    if record["confidence"] not in VALID_CONFIDENCE:
        errors.append(f"id={record['id']}: bad confidence {record['confidence']!r}")
    bad_auth = [a for a in record["auth_methods"] if a not in VALID_AUTH]
    if bad_auth:
        errors.append(f"id={record['id']}: unknown auth_methods {bad_auth}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("inputs", nargs="+", help="glob(s) of per-category JSON files")
    ap.add_argument("-o", "--output", default="data/apps.json")
    args = ap.parse_args()

    files = []
    for pattern in args.inputs:
        files.extend(sorted(glob.glob(pattern)))
    if not files:
        sys.exit("no input files matched")

    merged = {}
    errors = []
    for path in files:
        with open(path) as f:
            records = json.load(f)
        for record in records:
            validate(record, errors)
            if record["id"] in merged:
                errors.append(f"duplicate id {record['id']} in {path}")
            merged[record["id"]] = record

    missing_ids = sorted(set(range(1, 101)) - merged.keys())
    if missing_ids:
        errors.append(f"missing app ids: {missing_ids}")

    if errors:
        print("VALIDATION ERRORS:", file=sys.stderr)
        for e in errors:
            print(f"  - {e}", file=sys.stderr)
        sys.exit(1)

    ordered = [merged[i] for i in sorted(merged)]
    with open(args.output, "w") as f:
        json.dump(ordered, f, indent=2)
    print(f"wrote {len(ordered)} apps to {args.output}")


if __name__ == "__main__":
    main()
