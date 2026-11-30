#!/usr/bin/env python3
"""Mechanical first-pass verification layer.

For a stratified sample of apps from data/apps.json, re-fetch the claimed
evidence_url live and run keyword heuristics over the real page text to sanity-check
the claimed auth_methods and self_serve_status. This is the cheap, fast, zero-LLM
check that runs before the slower human/agent adjudication pass (see
data/verification_sample.json for that deeper pass, produced by hand + a blind
independent research agent, not by this script).

This script deliberately uses only the Python stdlib (urllib + re) so it runs with
zero pip installs.

Usage:
    python3 scripts/verify_sample.py data/apps.json --n-per-category 2 -o data/verification_pass1.json
"""
import argparse
import json
import random
import re
import sys
import urllib.error
import urllib.request
from collections import defaultdict

UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36"

SELF_SERVE_SIGNALS = [
    r"sign up free", r"start free", r"free trial", r"get your api key",
    r"create an? (free )?account", r"try it free", r"free tier", r"get started for free",
]
GATED_SIGNALS = [
    r"contact sales", r"talk to sales", r"request a demo", r"book a demo",
    r"apply for access", r"request access", r"become a partner", r"partner program",
    r"enterprise only", r"request a quote", r"get in touch with our team",
]
AUTH_SIGNALS = {
    "OAuth2": [r"oauth\s*2", r"oauth2", r"authorization code flow", r"client_id.{0,40}client_secret"],
    "API Key": [r"api[\s_-]?key", r"x-api-key"],
    "Basic": [r"basic auth", r"http basic"],
    "Token": [r"bearer token", r"personal access token", r"\bpat\b"],
}


def fetch_text(url):
    if not url.startswith(("http://", "https://")):
        url = "https://" + url
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=15) as resp:
        raw = resp.read().decode("utf-8", errors="ignore")
    text = re.sub(r"<[^>]+>", " ", raw)
    text = re.sub(r"\s+", " ", text)
    return text.lower()


def heuristic_self_serve(text):
    self_serve_hits = sum(1 for p in SELF_SERVE_SIGNALS if re.search(p, text))
    gated_hits = sum(1 for p in GATED_SIGNALS if re.search(p, text))
    if gated_hits and not self_serve_hits:
        return "Gated", gated_hits, self_serve_hits
    if self_serve_hits and not gated_hits:
        return "Self-serve", gated_hits, self_serve_hits
    if self_serve_hits and gated_hits:
        return "Mixed", gated_hits, self_serve_hits
    return "Inconclusive", gated_hits, self_serve_hits


def heuristic_auth(text):
    found = [name for name, patterns in AUTH_SIGNALS.items() if any(re.search(p, text) for p in patterns)]
    return found


def stratified_sample(apps, n_per_category, seed=42):
    by_cat = defaultdict(list)
    for a in apps:
        by_cat[a["category"]].append(a)
    rng = random.Random(seed)
    sample = []
    for cat, rows in by_cat.items():
        sample.extend(rng.sample(rows, min(n_per_category, len(rows))))
    return sample


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("input", default="data/apps.json", nargs="?")
    ap.add_argument("--n-per-category", type=int, default=2)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("-o", "--output", default="data/verification_pass1.json")
    args = ap.parse_args()

    with open(args.input) as f:
        apps = json.load(f)

    sample = stratified_sample(apps, args.n_per_category, args.seed)
    results = []
    for app in sample:
        row = {
            "id": app["id"], "app": app["app"], "category": app["category"],
            "evidence_url": app["evidence_url"],
            "claimed_auth_methods": app["auth_methods"],
            "claimed_self_serve_status": app["self_serve_status"],
        }
        try:
            text = fetch_text(app["evidence_url"])
            guess_status, gated_hits, self_serve_hits = heuristic_self_serve(text)
            guess_auth = heuristic_auth(text)
            row.update({
                "fetch_ok": True,
                "heuristic_self_serve_guess": guess_status,
                "heuristic_signal_counts": {"gated_signals": gated_hits, "self_serve_signals": self_serve_hits},
                "heuristic_auth_guess": guess_auth,
                "self_serve_match": None if guess_status == "Inconclusive" else guess_status == app["self_serve_status"],
                "auth_overlap": bool(set(guess_auth) & set(app["auth_methods"])) if guess_auth else None,
            })
        except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, ValueError) as e:
            row.update({"fetch_ok": False, "fetch_error": str(e)})
        results.append(row)

    with open(args.output, "w") as f:
        json.dump(results, f, indent=2)

    checked = [r for r in results if r.get("fetch_ok")]
    decided = [r for r in checked if r.get("self_serve_match") is not None]
    matches = [r for r in decided if r["self_serve_match"]]
    print(f"sampled {len(sample)} apps, {len(checked)} fetched successfully")
    print(f"no signal either way: {len(checked) - len(decided)}")
    if decided:
        print(f"agreement where the heuristic had a signal: {len(matches)}/{len(decided)}")
    print(f"wrote {args.output}")


if __name__ == "__main__":
    main()
