"""Shared schema, paths and small helpers."""
import csv, json, os, re, pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
DATA = pathlib.Path(os.environ.get("DATA_DIR", ROOT / "data" / "agent_run"))
APPS_CSV = ROOT / "agent" / "apps.csv"

ENUMS = {
    "auth": ["oauth2", "api_key", "bearer_token", "basic", "jwt_or_service_account", "none", "other", "unknown"],
    "access": ["self_serve_free", "self_serve_trial", "paid_plan", "admin_approval", "partner_gated", "not_applicable", "unknown"],
    "api": ["rest", "graphql", "rest_and_graphql", "sdk_or_cli_only", "no_public_api", "unknown"],
    "breadth": ["broad", "medium", "narrow", "unknown"],
    "mcp": ["official", "community", "none_found", "unknown"],
    "verdict": ["ready", "ready_with_friction", "needs_outreach", "not_viable", "unknown"],
}
# Fields scored against human truth.
SCORED = ["auth", "access", "api", "mcp", "verdict"]
# Fields that must carry a verbatim quote from a fetched page.
CITED = ["auth", "access", "api", "mcp"]

def apps(only=None):
    with open(APPS_CSV, newline="") as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        r["id"] = int(r["id"])
    return [r for r in rows if not only or r["id"] in only]

def slug(app):
    return f'{app["id"]:03d}-' + re.sub(r"[^a-z0-9]+", "-", app["name"].lower()).strip("-")

def load(path, default=None):
    path = pathlib.Path(path)
    return json.loads(path.read_text()) if path.exists() else default

def save(path, obj):
    path = pathlib.Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, indent=2, ensure_ascii=False))
    tmp.replace(path)

def records(stage):
    return {r["id"]: r for p in sorted((DATA / stage).glob("*.json")) for r in [load(p)]}

def clean(rec):
    """Coerce model output into the schema. Anything off-enum becomes 'unknown'."""
    out = dict(rec or {})
    auth = out.get("auth") or []
    if isinstance(auth, str):
        auth = [auth]
    out["auth"] = sorted({a for a in auth if a in ENUMS["auth"]}) or ["unknown"]
    for k in ("access", "api", "breadth", "mcp", "verdict"):
        if out.get(k) not in ENUMS[k]:
            out[k] = "unknown"
    for k in ("one_liner", "blocker", "notes"):
        out[k] = str(out.get(k) or "").strip()
    ev = out.get("evidence")
    out["evidence"] = {k: v for k, v in ev.items() if isinstance(v, dict)} if isinstance(ev, dict) else {}
    return out
