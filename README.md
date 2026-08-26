# Composio App Research — 100 Apps, 10 Categories, One Verified Dataset

A production-shaped research pipeline that answers, for 100 real SaaS apps: **what
auth does it use, is it self-serve or gated, how broad is its API, does it already
have an MCP, and could Composio build an agent toolkit for it today?**

**Case study:** `index.html` (open it directly, no server needed — everything is
inlined) · **Live link:** _add after deploy, see below_.

This is the take-home for the Composio AI Product Ops Intern role. The brief: research
100 apps across 10 categories, do it with an agent rather than by hand, find the
patterns, and prove the answers are trustworthy with a real verification loop.

## What's actually in this repo

```
data/
  apps_seed.json           the 100 apps + category + doc hint, scraped verbatim from
                            the assignment (see scripts/fetch_assignment.py)
  raw/                      per-category research output (10 files, one per category)
  apps.json                 the merged, validated, corrected master dataset (100 rows)
  insights.json             macro pattern aggregation (auth mix, gating ratios, blockers...)
  verification_pass1.json   mechanical heuristic cross-check of a sampled subset
  verification_log.json     the deeper hand + independent-agent adjudication pass
scripts/
  fetch_assignment.py       pulls the assignment spec straight from Notion's API
  build_dataset.py          merges + schema-validates the per-category outputs
  analyze.py                computes the macro patterns in insights.json
  verify_sample.py          zero-dependency live re-fetch + keyword cross-check
index.html                  the single-file case study — data, charts, and table
                            are all inlined; no build step, no server
```

## How the research actually happened

Composio's own framing for this role is "do it with an agent, not by hand," so the
research step was **10 independent LLM agents run in parallel**, one per category,
each given its 10 apps + doc hints and told to actually fetch live developer docs
(not guess) and return a strict schema: description, auth method(s), self-serve vs.
gated (with the reasoning, not just the label), API surface + style, existing MCP
presence, a buildability verdict + blocker, an evidence URL, and a self-reported
confidence.

Nothing here was hand-typed from memory — every row's `evidence_url` is a real page
an agent (or, for the verification pass, a human) actually opened.

## Reproducing the pipeline

Zero dependencies beyond Python 3 — everything uses the stdlib on purpose, so there's
nothing to `pip install`.

```bash
# 1. Pull the assignment spec straight from source (optional — data/apps_seed.json
#    already has the result checked in)
python3 scripts/fetch_assignment.py > data/assignment_tables.json

# 2. Re-run the research fan-out. This step used 10 parallel Claude agents with
#    live web-fetch tools (see "Agent architecture" in index.html for the exact
#    prompts/schema) — that's an LLM orchestration step, not a deterministic
#    script, so it isn't a single `python3` command. data/raw/*.json is the
#    checked-in output of that run.

# 3. Merge + validate the 10 category outputs into the master dataset
python3 scripts/build_dataset.py "data/raw/*.json" -o data/apps.json

# 4. Compute macro patterns (auth mix, self-serve ratio, top blockers, easy wins...)
python3 scripts/analyze.py data/apps.json -o data/insights.json

# 5. Mechanical verification pass — live re-fetch + keyword cross-check on a
#    stratified sample
python3 scripts/verify_sample.py data/apps.json --n-per-category 2 -o data/verification_pass1.json

# 6. Open the case study
open index.html   # or just double-click it — it's fully self-contained
```

## Verification — how we know the findings are trustworthy

See the "Verification & Trustworthiness" section of `index.html` for the full
methodology and numbers. Short version: the 10 research agents' claims were
cross-checked two ways — a mechanical live re-fetch + keyword heuristic
(`verify_sample.py`, stdlib-only, no LLM) across a stratified sample, and a slower
hand + independent-blind-agent adjudication pass against the same sample plus every
app the team flagged as a likely trap (partner-gated enterprise tools, business-
verification-gated platforms, and thin-docs niche products). Both the initial and
corrected accuracy numbers are reported honestly on the page — including the specific
apps that beat clean automated extraction.

## Deployment

- **GitHub Pages:** `.github/workflows/deploy-pages.yml` deploys `index.html` on
  every push to `main`. Enable Pages → "GitHub Actions" as the source in repo
  settings, push, done.
- **Vercel:** `vercel.json` is a zero-config static passthrough — `vercel --prod`
  from the repo root deploys `index.html` as-is.

## Honesty notes

If you're reading this expecting a claim of 100% precision on 100 apps researched by
an LLM in a few hours: no. Where the agents got something wrong, or an app's real
gating status was genuinely ambiguous from public docs alone, that's called out
directly in the case study rather than smoothed over — see the verification section
and the `research_notes` / `confidence` fields in `data/apps.json`.
