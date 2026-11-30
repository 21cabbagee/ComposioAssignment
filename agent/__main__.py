"""python -m agent {doctor|run|sample|score|build}"""
import argparse, collections, traceback
from concurrent.futures import ThreadPoolExecutor
from .common import DATA, apps, load, save, slug

def load_dotenv():
    import os, pathlib
    p = pathlib.Path(".env")
    if p.exists():
        for line in p.read_text().splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip())

def process(app, web, llm, checker, max_rounds=2):
    from . import research, verify
    name = slug(app) + ".json"
    p1 = load(DATA / "pass1" / name)
    if not p1:
        p1 = research.baseline(app, web, llm)
        save(DATA / "pass1" / name, p1)
    p2 = load(DATA / "pass2" / name)
    if not p2:
        p2 = research.grounded(app, web, llm)
        save(DATA / "pass2" / name, p2)
    if load(DATA / "final" / name):
        return "cached"
    entry = web.catalog(app["name"])
    rec, history = {**p2, "composio": entry}, []
    for round_no in range(max_rounds + 1):
        bad = verify.run_checks(rec, web, checker)
        history.append({"round": round_no, "failed": bad})
        if not bad or round_no == max_rounds:
            break
        extra = [f'{app["name"]} {f} developer documentation' for f in bad]
        feedback = "\n".join(f"- {f}: {why}" for f, why in bad.items())
        new = research.grounded(app, web, llm, feedback, extra)
        for f in rec.get("evidence", {}):          # keep evidence for fields that already passed
            if f not in bad:
                new["evidence"][f] = rec["evidence"][f]
                new[f] = rec[f]
        new["sources"] = list(dict.fromkeys(rec["sources"] + new["sources"]))
        rec = {**new, "composio": entry}
    rec["flags"] = history[-1]["failed"]
    rec["history"] = history
    save(DATA / "final" / name, rec)
    return "flagged " + ",".join(rec["flags"]) if rec["flags"] else "ok"

def run(args):
    from .clients import Web, LLM
    web, llm, checker = Web(), LLM(), LLM("LLM_CHECKER_MODEL")
    todo = apps(set(args.ids) if args.ids else None)
    errors = {}
    def one(app):
        try:
            print(f'[{app["id"]:3}] {app["name"]}: {process(app, web, llm, checker)}', flush=True)
        except Exception as e:
            errors[app["name"]] = f"{type(e).__name__}: {e}"[:400]
            print(f'[{app["id"]:3}] {app["name"]}: ERROR {errors[app["name"]]}', flush=True)
    with ThreadPoolExecutor(args.workers) as pool:
        list(pool.map(one, todo))
    save(DATA / "run.json", {"model": llm.model, "checker_model": checker.model,
                             "attempted": len(todo), "errors": errors})
    print(f"Done. {len(errors)} errors. Re-run the same command to retry them.")

def doctor(_):
    """One cheap live call to each dependency before spending money on 100 apps."""
    from .clients import Web, LLM
    web = Web()
    for t in (web.SEARCH, web.FETCH):
        print(t, "inputs:", list(web.input_schema(t).get("properties", {})))
    hit = web.search("HubSpot API authentication docs")
    print("search urls:", hit["urls"][:3])
    print("fetch chars:", len(web.fetch(hit["urls"][0])) if hit["urls"] else 0)
    print("catalog:", web.catalog("HubSpot"))
    print("llm:", LLM().json('Reply with JSON {"ok": true}', "ping"))

def main():
    load_dotenv()
    ap = argparse.ArgumentParser(prog="agent")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("doctor").set_defaults(fn=doctor)
    r = sub.add_parser("run")
    r.add_argument("--ids", type=int, nargs="*")
    r.add_argument("--workers", type=int, default=4)
    r.set_defaults(fn=run)
    from . import review, build
    sub.add_parser("sample").set_defaults(fn=lambda a: review.sample())
    sub.add_parser("score").set_defaults(fn=lambda a: review.score())
    sub.add_parser("build").set_defaults(fn=lambda a: build.build())
    args = ap.parse_args()
    args.fn(args)

if __name__ == "__main__":
    main()
