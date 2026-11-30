"""Human check. `sample` writes a BLIND sheet (no agent answers, so the reviewer is not anchored).
`score` compares each pass with what the human wrote."""
import csv, random
from .common import DATA, ENUMS, SCORED, records, save

SHEET = DATA / "human_review.csv"

def sample(per_category=2, seed=7):
    if SHEET.exists():
        raise SystemExit(f"{SHEET} already exists; delete it yourself to resample.")
    final = records("final")
    if not final:
        raise SystemExit("Run the research first.")
    rng, by_cat = random.Random(seed), {}
    for r in final.values():
        by_cat.setdefault(r["category"], []).append(r)
    chosen = [r for c in by_cat for r in rng.sample(by_cat[c], min(per_category, len(by_cat[c])))]
    with open(SHEET, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "name", "hint", *SCORED, "proof_url", "reviewer_note"])
        for r in sorted(chosen, key=lambda r: r["id"]):
            w.writerow([r["id"], r["name"], r["hint"]] + [""] * (len(SCORED) + 2))
    print(f"Wrote {SHEET} ({len(chosen)} apps). Fill it from the real docs. Allowed values:")
    for k in SCORED:
        print(f"  {k}: {', '.join(ENUMS[k])}" + ("   (use | for several)" if k == "auth" else ""))

def read_truth():
    if not SHEET.exists():
        return {}
    truth = {}
    for row in csv.DictReader(open(SHEET, newline="")):
        t = {}
        for f in SCORED:
            v = row[f].strip().lower()
            if not v:
                continue
            values = sorted(x.strip() for x in v.split("|")) if f == "auth" else [v]
            wrong = [x for x in values if x not in ENUMS[f]]
            if wrong:
                raise SystemExit(f"{row['name']}: {f} has invalid value {wrong}")
            t[f] = values if f == "auth" else v
        if t:
            truth[int(row["id"])] = {**t, "proof_url": row["proof_url"], "note": row["reviewer_note"]}
    return truth

def score():
    truth = read_truth()
    if not truth:
        raise SystemExit("No human answers yet.")
    out = {"apps_checked": len(truth), "stages": {}, "misses": []}
    for stage in ("pass1", "pass2", "final"):
        recs, hit, n, per = records(stage), 0, 0, {f: [0, 0] for f in SCORED}
        for i, t in truth.items():
            for f in SCORED:
                if f not in t or i not in recs:
                    continue
                ok = recs[i][f] == t[f]
                hit, n = hit + ok, n + 1
                per[f][0] += ok
                per[f][1] += 1
                if stage == "final" and not ok:
                    out["misses"].append({"id": i, "name": recs[i]["name"], "field": f,
                                          "agent": recs[i][f], "human": t[f], "proof_url": t["proof_url"],
                                          "note": t["note"]})
        out["stages"][stage] = {"correct": hit, "total": n, "by_field": per}
    save(DATA / "accuracy.json", out)
    for s, v in out["stages"].items():
        print(f'{s}: {v["correct"]}/{v["total"]}')
    return out
