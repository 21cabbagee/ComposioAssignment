#!/usr/bin/env python3
"""Aggregate the 100-app dataset into macro patterns: auth dominance, self-serve vs
gated ratios, common blockers, MCP coverage, and easy-wins vs partner-gated-walls
lists. This is the "find the patterns, don't just produce 100 rows" step.

Usage:
    python3 scripts/analyze.py data/apps.json -o data/insights.json
"""
import argparse
import json
import re
from collections import Counter, defaultdict

BLOCKER_PATTERNS = [
    (r"partner|reseller|isv|sales.{0,15}(call|demo|contact|led|gated)|contact sales|business development|book(ing)? a demo|schedule a demo", "Partner / sales-gated approval"),
    (r"business verification|meta business|identity verification|\bkyc\b", "Business / identity verification"),
    (r"existing.{0,15}(client|customer|seller|account)|current customer|must be a (customer|registered)|already be a (registered|paying)|enterprise contract", "Existing-customer-only access"),
    (r"enterprise[\s-]*(plan|only|tier)|no public (tier|pricing)|contact for pricing", "Enterprise-only / no public self-serve tier"),
    (r"approv\w*|\breview(ed|s)?\b|whitelist|allowlist|waitlist", "Manual approval / review process"),
    (r"paid.{0,20}(plan|tier|subscription|account|business|professional|team)|no (free|perpetual free) tier|\$[\d,]+(-[\d,]+)?\s*/\s*mo|funded.{0,20}account", "Requires a paid plan or account"),
    (r"no public (api|docs)|no documented api|closed api|private api|no discoverable public (api|product)", "No public API / docs"),
    (r"no centralized oauth|per-instance|own (bolt|database) connection|no universal.*oauth|tied.{0,15}(1:1|one-to-one|to each)", "Per-instance credentials, no centralized OAuth"),
    (r"open[- ]source|local (cli|tool|package)|no hosted api", "Local/OSS tool, no hosted API to gate"),
]


def classify_blocker(text):
    if not text or not text.strip():
        return None
    low = text.lower()
    for pattern, label in BLOCKER_PATTERNS:
        if re.search(pattern, low):
            return label
    return "Other / app-specific blocker"


def pct(n, total):
    return round(100 * n / total, 1) if total else 0.0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("input", default="data/apps.json", nargs="?")
    ap.add_argument("-o", "--output", default="data/insights.json")
    args = ap.parse_args()

    with open(args.input) as f:
        apps = json.load(f)
    total = len(apps)

    auth_overall = Counter()
    for a in apps:
        for m in a["auth_methods"]:
            auth_overall[m] += 1

    self_serve_overall = Counter(a["self_serve_status"] for a in apps)
    mcp_overall = Counter(a["mcp_presence"] for a in apps)
    build_overall = Counter(a["buildability_verdict"] for a in apps)
    confidence_overall = Counter(a["confidence"] for a in apps)

    blockers = Counter()
    for a in apps:
        label = classify_blocker(a.get("blocker", ""))
        if label:
            blockers[label] += 1

    by_category = defaultdict(list)
    for a in apps:
        by_category[a["category"]].append(a)

    category_stats = {}
    for cat, rows in by_category.items():
        n = len(rows)
        cat_auth = Counter()
        for a in rows:
            for m in a["auth_methods"]:
                cat_auth[m] += 1
        cat_self_serve = Counter(a["self_serve_status"] for a in rows)
        cat_mcp = Counter(a["mcp_presence"] for a in rows)
        cat_build = Counter(a["buildability_verdict"] for a in rows)
        category_stats[cat] = {
            "n": n,
            "dominant_auth": cat_auth.most_common(1)[0][0] if cat_auth else None,
            "auth_distribution": dict(cat_auth),
            "self_serve_pct": pct(cat_self_serve.get("Self-serve", 0), n),
            "gated_pct": pct(cat_self_serve.get("Gated", 0), n),
            "mixed_pct": pct(cat_self_serve.get("Mixed", 0), n),
            "mcp_coverage_pct": pct(cat_mcp.get("Official MCP", 0) + cat_mcp.get("Community MCP", 0), n),
            "ready_pct": pct(cat_build.get("Ready", 0), n),
        }

    easy_wins = [
        a for a in apps
        if a["self_serve_status"] == "Self-serve" and a["buildability_verdict"] == "Ready"
    ]
    partner_gated_walls = [
        a for a in apps
        if a["self_serve_status"] == "Gated" and a["buildability_verdict"] == "Blocked"
    ]
    friction_middle = [
        a for a in apps
        if a not in easy_wins and a not in partner_gated_walls
    ]

    insights = {
        "total_apps": total,
        "headline": {
            "self_serve_pct": pct(self_serve_overall.get("Self-serve", 0), total),
            "gated_pct": pct(self_serve_overall.get("Gated", 0), total),
            "mixed_pct": pct(self_serve_overall.get("Mixed", 0), total),
            "dominant_auth": auth_overall.most_common(1)[0][0] if auth_overall else None,
            "mcp_coverage_pct": pct(mcp_overall.get("Official MCP", 0) + mcp_overall.get("Community MCP", 0), total),
            "official_mcp_pct": pct(mcp_overall.get("Official MCP", 0), total),
            "ready_pct": pct(build_overall.get("Ready", 0), total),
            "blocked_pct": pct(build_overall.get("Blocked", 0), total),
            "easy_wins_count": len(easy_wins),
            "partner_gated_walls_count": len(partner_gated_walls),
        },
        "auth_distribution_overall": dict(auth_overall),
        "self_serve_distribution_overall": dict(self_serve_overall),
        "mcp_distribution_overall": dict(mcp_overall),
        "buildability_distribution_overall": dict(build_overall),
        "confidence_distribution_overall": dict(confidence_overall),
        "top_blockers": blockers.most_common(),
        "category_stats": category_stats,
        "easy_wins": [{"id": a["id"], "app": a["app"], "category": a["category"]} for a in easy_wins],
        "partner_gated_walls": [{"id": a["id"], "app": a["app"], "category": a["category"], "blocker": a["blocker"]} for a in partner_gated_walls],
        "friction_middle_count": len(friction_middle),
    }

    with open(args.output, "w") as f:
        json.dump(insights, f, indent=2)
    print(f"wrote insights to {args.output}")
    print(json.dumps(insights["headline"], indent=2))


if __name__ == "__main__":
    main()
