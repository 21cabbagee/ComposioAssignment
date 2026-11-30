"""The two external services: Composio (web tools + toolkit catalog) and an LLM.
The LLM uses any OpenAI-compatible /chat/completions endpoint."""
import hashlib, json, os, re, time
import requests
from .common import DATA, load, save

def env(name):
    v = os.environ.get(name)
    if not v:
        raise SystemExit(f"Missing {name}. Copy .env.example to .env and fill it in.")
    return v

def retry(fn, tries=4):
    for i in range(tries):
        try:
            return fn()
        except Exception:
            if i == tries - 1:
                raise
            time.sleep(2 ** (i + 1))

def _cached(kind, key, fn):
    path = DATA / "cache" / kind / (hashlib.sha1(key.encode()).hexdigest() + ".json")
    hit = load(path)
    if hit is None:
        hit = fn()
        save(path, hit)
    return hit

class Web:
    SEARCH = "COMPOSIO_SEARCH_WEB"
    FETCH = "COMPOSIO_SEARCH_FETCH_URL_CONTENT"

    def __init__(self):
        from composio import Composio
        self.c = Composio(api_key=env("COMPOSIO_API_KEY"))
        self.user = os.environ.get("COMPOSIO_USER_ID", "app-research-agent")

    def _run(self, tool, args):
        def call():
            r = self.c.tools.execute(tool, args, user_id=self.user, dangerously_skip_version_check=True)
            r = r if isinstance(r, dict) else r.model_dump()
            if not r.get("successful", True):
                raise RuntimeError(f"{tool}: {r.get('error')}")
            return r.get("data")
        return retry(call)

    def input_schema(self, tool):
        self._schemas = getattr(self, "_schemas", {})
        if tool not in self._schemas:
            self._schemas[tool] = self.c.tools.get_raw_composio_tool_by_slug(tool).input_parameters
        return self._schemas[tool]

    def search(self, query):
        """Returns {'text': answer/summary, 'urls': [...]}"""
        def go():
            blob = json.dumps(self._run(self.SEARCH, {"query": query}), default=str)
            urls = list(dict.fromkeys(re.findall(r'https?://[^\s"\\\)\]<>]+', blob)))
            return {"text": blob[:6000], "urls": urls[:10]}
        return _cached("search", query, go)

    def fetch(self, url):
        """Returns page text, or '' if it could not be fetched."""
        def go():
            try:
                props = self.input_schema(self.FETCH).get("properties", {})
                args = {"urls": [url]} if "urls" in props else {"url": url}
                text = _strings(self._run(self.FETCH, args))
            except Exception as e:
                return {"text": "", "error": str(e)[:300], "via": "composio"}
            return {"text": text[:40000], "via": "composio"}
        page = _cached("fetch", url, go)
        if len(page["text"]) < 500:          # thin or JS-only page: render it in a browser
            page = _cached("render", url, lambda: render(url))
        return page["text"]

    def catalog(self, name):
        """Composio's own toolkit entry for this app, used as an independent cross-check."""
        base = re.sub(r"\(.*?\)", "", name).lower().strip()
        for s in dict.fromkeys([re.sub(r"[^a-z0-9]", "", base), re.sub(r"[^a-z0-9]+", "_", base).strip("_")]):
            try:
                t = self.c.toolkits.get(s)
            except Exception:
                continue
            modes = [d.mode for d in (t.auth_config_details or [])]
            return {"slug": s, "name": t.name, "auth_modes": modes}
        return None

def _strings(obj):
    """Longest-text-first flattening of an arbitrary tool response."""
    found = []
    def walk(o):
        if isinstance(o, str):
            found.append(o)
        elif isinstance(o, dict):
            [walk(v) for v in o.values()]
        elif isinstance(o, list):
            [walk(v) for v in o]
    walk(obj)
    return "\n".join(s for s in found if len(s) > 80)

def render(url):
    """Browser fallback. Optional: needs `playwright install chromium`."""
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            b = p.chromium.launch()
            pg = b.new_page()
            pg.goto(url, timeout=30000, wait_until="networkidle")
            text = pg.inner_text("body")
            b.close()
        return {"text": text[:40000], "via": "browser"}
    except Exception as e:
        return {"text": "", "error": str(e)[:300], "via": "browser"}

class LLM:
    def __init__(self, model_var="LLM_MODEL"):
        self.base = env("LLM_BASE_URL").rstrip("/")
        self.key = env("LLM_API_KEY")
        self.model = os.environ.get(model_var) or env("LLM_MODEL")

    def json(self, system, user):
        def call():
            r = requests.post(f"{self.base}/chat/completions",
                              headers={"Authorization": f"Bearer {self.key}"},
                              json={"model": self.model,
                                    "messages": [{"role": "system", "content": system},
                                                 {"role": "user", "content": user}]},
                              timeout=180)
            r.raise_for_status()
            text = r.json()["choices"][0]["message"]["content"]
            return json.loads(text[text.index("{"): text.rindex("}") + 1])
        return retry(call)
