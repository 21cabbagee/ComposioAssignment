"""Turn data/ into one self-contained report.html. Every number is computed from real run files."""
import collections, html, json, os, pathlib
from . import review
from .common import DATA, ROOT, SCORED, load, records

e = lambda s: html.escape(str(s), quote=True)
SELF = ("self_serve_free", "self_serve_trial", "not_applicable")
GATE = {"paid_plan": "needs a paid plan", "admin_approval": "needs admin or app review",
        "partner_gated": "partnership / contact sales", "unknown": "access path not established"}
LABEL = lambda v: {"oauth2": "OAuth2", "api_key": "API key", "jwt_or_service_account": "JWT or service account"}.get(v, v.replace("_", " "))

def safe_url(u):
    return u if str(u).startswith(("https://", "http://")) else "#"

def patterns(rows):
    n = len(rows)
    auth = collections.Counter(a for r in rows for a in r["auth"])
    selfserve = [r for r in rows if r["access"] in SELF]
    cats = collections.defaultdict(list)
    for r in rows:
        cats[r["category"]].append(r)
    by_cat = sorted(((c, sum(r["access"] in SELF for r in v), len(v)) for c, v in cats.items()),
                    key=lambda x: -x[1] / x[2])
    blockers = collections.Counter(GATE[r["access"]] for r in rows if r["access"] in GATE and r["verdict"] != "ready")
    for r in rows:
        if r["api"] in ("no_public_api", "sdk_or_cli_only"):
            blockers["no public web API"] += 1
    return {"n": n, "auth": auth, "selfserve": len(selfserve), "by_cat": by_cat, "blockers": blockers,
            "mcp": collections.Counter(r["mcp"] for r in rows),
            "wins": [r for r in rows if r["verdict"] == "ready"],
            "new_wins": [r for r in rows if r["verdict"] == "ready" and not r.get("composio")],
            "outreach": [r for r in rows if r["verdict"] == "needs_outreach"]}

def bars(items, total):
    return "".join(f'<div class="bar"><span>{e(LABEL(k))}</span><i><b style="width:{100*v/total:.0f}%"></b></i><em>{v}</em></div>'
                   for k, v in items) or "<p>None.</p>"

def chips(rows):
    return " ".join(f'<span class="chip">{e(r["name"])}</span>' for r in rows) or "None."

def accuracy_html(acc, run_meta, rows):
    flagged = sum(bool(r.get("flags")) for r in rows)
    first = collections.Counter(f for r in rows for f in (r.get("history") or [{}])[0].get("failed", {}))
    left = collections.Counter(f for r in rows for f in r.get("flags", {}))
    loop = "".join(f"<tr><td>{f}</td><td>{first[f]}</td><td>{left[f]}</td></tr>" for f in SCORED if first[f] or left[f])
    out = ("<h3>Automated loops</h3><table><tr><th>field</th><th>apps failing before retries</th>"
           f"<th>still failing</th></tr>{loop}</table><p>{flagged} of {len(rows)} apps still carry a flag (marked ⚑ in the matrix). "
           "A passing check means the evidence holds up, not that the answer is proven right.</p>")
    if not acc:
        return ('<p class="warn"><b>Not yet human-verified.</b> No accuracy figure is claimed until the blind '
                "sample has been filled in and scored.</p>") + out
    cards = ""
    for key, label in (("pass1", "Pass 1 · search only"), ("pass2", "Pass 2 · reads the docs"), ("final", "After verify loops")):
        s = acc["stages"][key]
        cards += f'<div class="stat"><b>{100*s["correct"]/max(s["total"],1):.0f}%</b>{label}<small>{s["correct"]}/{s["total"]} fields</small></div>'
    per = "".join("<tr><td>%s</td>%s</tr>" % (f, "".join(
        "<td>%d/%d</td>" % tuple(acc["stages"][s]["by_field"][f]) for s in ("pass1", "pass2", "final"))) for f in SCORED)
    misses = "".join(f'<tr><td>{e(m["name"])}</td><td>{e(m["field"])}</td><td>{e(m["agent"])}</td><td>{e(m["human"])}</td>'
                     f'<td><a href="{e(safe_url(m["proof_url"]))}">proof</a> {e(m["note"])}</td></tr>' for m in acc["misses"])
    return (f'<p>A person checked {acc["apps_checked"]} apps (2 per category, random seed 7) against vendor docs, '
            "without seeing the agent's answers first.</p>"
            f'<div class="stats">{cards}</div><table><tr><th>field</th><th>pass 1</th><th>pass 2</th><th>final</th></tr>{per}</table>'
            f'<h3>Every miss left after the loops ({len(acc["misses"])})</h3>'
            f'<table><tr><th>app</th><th>field</th><th>agent said</th><th>docs say</th><th>evidence</th></tr>{misses}</table>') + out

def matrix(rows):
    body = ""
    for r in rows:
        links = " ".join(f'<a href="{e(safe_url(v.get("url")))}" title="{e(v.get("quote",""))}">{k}</a>'
                         for k, v in r["evidence"].items() if v.get("url"))
        mark = ("⚑ " if r.get("flags") else "") + ("✎ " if r.get("human_corrected") else "")
        body += (f'<tr data-v="{e(r["verdict"])}"><td>{r["id"]}</td><td><b>{mark}{e(r["name"])}</b><small>{e(r["one_liner"])}</small></td>'
                 f'<td>{e(r["category"])}</td><td>{e(", ".join(map(LABEL, r["auth"])))}</td><td>{e(LABEL(r["access"]))}</td>'
                 f'<td>{e(LABEL(r["api"]))}<small>{e(r["breadth"])}</small></td><td>{e(LABEL(r["mcp"]))}</td>'
                 f'<td><span class="v {e(r["verdict"])}">{e(LABEL(r["verdict"]))}</span><small>{e(r["blocker"])}</small></td><td>{links}</td></tr>')
    return body

def build(out_path=None):
    recs = records("final")
    if not recs:
        raise SystemExit("No research results in data/final. Run the agent first; this page never uses placeholder data.")
    truth, acc = review.read_truth(), load(DATA / "accuracy.json")
    rows = []
    for i in sorted(recs):
        r = dict(recs[i])
        for f in SCORED:
            if f in truth.get(i, {}) and r[f] != truth[i][f]:
                r[f], r["human_corrected"] = truth[i][f], True
        rows.append(r)
    p, run_meta = patterns(rows), load(DATA / "run.json", {})
    n = p["n"]
    top_auth, top_n = p["auth"].most_common(1)[0]
    blocker = p["blockers"].most_common(1)
    headline = (f"{LABEL(top_auth)} leads ({top_n} of {n}); {p['selfserve']} of {n} are self-serve; "
                f"{len(p['wins'])} are ready to build today"
                + (f"; the top blocker is “{blocker[0][0]}” ({blocker[0][1]})." if blocker else "."))
    takeaways = DATA / "takeaways.md"
    mine = "".join(f"<li>{e(l.lstrip('- '))}</li>" for l in takeaways.read_text().splitlines() if l.strip()) if takeaways.exists() else ""
    cat_rows = "".join(f'<div class="bar"><span>{e(c)}</span><i><b style="width:{100*a/t:.0f}%"></b></i><em>{a}/{t}</em></div>' for c, a, t in p["by_cat"])
    repo = os.environ.get("REPO_URL", "").rstrip("/")
    proof = (f'<p><a href="{e(repo)}">Source and README</a> · <a href="{e(repo)}/actions/workflows/research.yml">Run it (GitHub Actions)</a></p>'
             if repo else '<p class="warn">Set REPO_URL and rebuild to link the source and the runnable trigger.</p>')
    errors = run_meta.get("errors", {})
    defeated = ("".join(f"<li><b>{e(k)}</b>: {e(v)}</li>" for k, v in errors.items())
                + "".join(f'<li><b>{e(r["name"])}</b>: unresolved {e(", ".join(r["flags"]))}</li>' for r in rows if r.get("flags")))
    data = json.dumps({"apps": [{k: v for k, v in r.items() if k not in ("history", "sources")} for r in rows],
                       "accuracy": acc, "run": run_meta}, ensure_ascii=False).replace("<", "\\u003c")
    page = (pathlib.Path(__file__).parent / "template.html").read_text()
    fill = {"N": n, "HEADLINE": e(headline[0].upper() + headline[1:]),
            "MINE": f"<ul class='mine'>{mine}</ul>" if mine else "",
            "AUTH": bars(p["auth"].most_common(), n), "CATS": cat_rows,
            "BLOCKERS": bars(p["blockers"].most_common(), n), "MCP": bars(p["mcp"].most_common(), n),
            "NWINS": len(p["wins"]), "NNEW": len(p["new_wins"]), "NEWWINS": chips(p["new_wins"]),
            "NOUT": len(p["outreach"]), "OUTREACH": chips(p["outreach"]),
            "ACCURACY": accuracy_html(acc, run_meta, rows), "PROOF": proof,
            "MODEL": e(f'{run_meta.get("model","?")} (checker: {run_meta.get("checker_model","?")})'),
            "DEFEATED": defeated or "<li>No errors or unresolved flags in this run.</li>",
            "MATRIX": matrix(rows), "DATA": data}
    # DATA goes last so text inside it is never treated as a placeholder.
    for k, v in fill.items():
        page = page.replace("{{" + k + "}}", str(v))
    out = pathlib.Path(out_path or DATA / "report.html")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page)
    print(f"Wrote {out} ({n} apps)")
