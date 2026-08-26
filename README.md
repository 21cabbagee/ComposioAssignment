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
  apps_seed.json                    the 100 apps + category + doc hint, scraped verbatim
                                     from the assignment (see scripts/fetch_assignment.py)
  raw/                               per-category research output (10 files, one per category)
  apps.json                          the merged, validated master dataset (100 rows)
  apps_pass1.json                    immutable snapshot of the dataset right after the
                                     research fan-out, before any verification — the "before"
  insights.json                      macro pattern aggregation (auth mix, gating ratios,
                                     blockers, easy wins...), computed by scripts/analyze.py
  verification_pass1_mechanical.json live re-fetch + keyword heuristic output (zero-LLM)
  verification_meta.json            the 3-layer verification methodology + headline numbers
  verification_sample.json          the 18-row hand/blind-agent audit trail (claim vs.
                                     independently verified, with evidence links)
  defeated_apps.json                apps that genuinely beat clean automated extraction
  human_loop.json                   exactly where a human made a judgment call
scripts/
  fetch_assignment.py       pulls the assignment spec straight from Notion's API
  build_dataset.py          merges + schema-validates the per-category outputs
  analyze.py                computes the macro patterns in insights.json
  verify_sample.py          zero-dependency live re-fetch + keyword cross-check
  inject_data.py            bakes every data/*.json file into index.html's placeholders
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
#    stratified sample (zero LLM calls, stdlib only)
python3 scripts/verify_sample.py data/apps.json --n-per-category 1 --seed 7 \
  -o data/verification_pass1_mechanical.json

# 6. Bake data/*.json into index.html's placeholders
python3 scripts/inject_data.py --repo-url https://github.com/<org>/<repo>

# 7. Open the case study
open index.html   # or just double-click it — it's fully self-contained
```

## Verification — how we know the findings are trustworthy

Full methodology and the row-by-row audit trail are in the "Verification &
Trustworthiness" section of `index.html` (backed by `data/verification_meta.json` and
`data/verification_sample.json`). Three independent layers, cheapest first — this is
not one pass grading itself:

1. **Internal consistency** (script, 100/100 apps) — checks every row for logical
   contradictions (a "Ready" verdict paired with "Gated" status, a blocker-less
   non-Ready verdict, an invalid evidence URL). **0 found.**
2. **Mechanical live re-check** (script, zero-LLM, stdlib-only, stratified sample) —
   re-fetches each sampled `evidence_url` live and keyword-scans the real page text,
   independent of anything a research agent said. **77.8% raw agreement** (9/10 pages
   fetched — the 10th, PitchBook, returned HTTP 403 to this script too). Both
   disagreements were root-caused, not just scored: one was an API endpoint literally
   named "request access to a team" (Vercel), the other a generic sitewide "Contact
   sales" nav link (a Google Workspace marketing page) — false alarms from the naive
   check, not dataset errors.
3. **Independent hand + blind-agent verification** (18 checks across all 10
   categories) — including a fully blind re-research pass, done *before* reading any
   agent output, on the 6 apps flagged as classic gating traps (DealCloud, PitchBook,
   Salesforce, Salesforce Commerce Cloud, WhatsApp Business, Amazon SP-API).
   **17 of 18 confirmed** directly against live docs; 1 (an exact approval-process
   detail for Copper's OAuth flow) was inconclusive rather than contradicted.

**Net result: 0 confirmed factual errors in the shipped dataset**, and we're reporting
that honestly rather than manufacturing a more dramatic before/after — see the case
study for the handful of apps (Paygent Connect, Otter.ai, Consensus, fanbasis/Commas)
that genuinely beat clean automated extraction and are flagged Low/Medium confidence
rather than guessed at.

## Deployment

- **GitHub Pages:** `.github/workflows/deploy-pages.yml` deploys `index.html` on
  every push to `main`. Enable Pages → "GitHub Actions" as the source in repo
  settings, push, done.
- **Vercel:** `vercel.json` is a zero-config static passthrough — `vercel --prod`
  from the repo root deploys `index.html` as-is.

## On Composio's own SDK/MCP

The research and verification agents here are Claude Code sub-agents calling live
web-fetch tools — the same tool-calling pattern Composio's SDK and MCP servers exist
to standardize, just without a Composio account provisioned in this environment. The
natural next step is swapping that fetch layer for Composio-hosted MCP tools once
credentials are available; the pipeline's shape (fan out research agents, validate,
verify independently, correct) doesn't change.

## Honesty notes

If you're reading this expecting a claim of 100% precision on 100 apps researched by
an LLM in a few hours: no. Where the agents got something wrong, or an app's real
gating status was genuinely ambiguous from public docs alone, that's called out
directly in the case study rather than smoothed over — see the verification section
and the `research_notes` / `confidence` fields in `data/apps.json`.
