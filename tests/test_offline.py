"""Runs the whole pipeline with fake services (no keys, no network). Output goes to a temp dir."""
import csv, os, tempfile, unittest

tmp = tempfile.mkdtemp()
os.environ["DATA_DIR"] = tmp
from agent import build, review, verify          # noqa: E402
from agent.__main__ import process               # noqa: E402
from agent.common import apps, records, save     # noqa: E402

PAGE = "Authenticate with an API key. Anyone can sign up free. We offer a REST API. </script> " * 10
URL = "https://example.test/docs"

class FakeWeb:
    def search(self, q): return {"text": "summary", "urls": [URL]}
    def fetch(self, u): return PAGE
    def catalog(self, n): return {"slug": "x", "name": n, "auth_modes": ["API_KEY"]}

class FakeLLM:
    model = "fake"
    def json(self, system, user):
        if "fact-checker" in system:
            return {}
        q = lambda s: {"url": URL, "quote": s}
        return {"one_liner": "<img src=x>", "auth": ["api_key"], "access": "self_serve_free", "api": "rest",
                "breadth": "medium", "mcp": "none_found", "verdict": "ready",
                "evidence": {"auth": q("Authenticate with an API key"), "access": q("Anyone can sign up free"),
                             "api": q("We offer a REST API")}}

class Pipeline(unittest.TestCase):
    def test_grounding_rejects_invented_quote(self):
        rec = {"auth": ["oauth2"], "access": "unknown", "api": "rest", "mcp": "none_found", "sources": [URL],
               "evidence": {"auth": {"url": URL, "quote": "Use OAuth 2.0 for everything"}}}
        bad = verify.check_grounding(rec, lambda u: PAGE)
        self.assertEqual(set(bad), {"auth", "access", "api"})

    def test_end_to_end(self):
        for app in apps({1, 2}):
            self.assertEqual(process(app, FakeWeb(), FakeLLM(), FakeLLM()), "ok")
        self.assertEqual(len(records("final")), 2)
        review.sample()
        rows = list(csv.DictReader(open(review.SHEET)))
        for r in rows:
            r.update(auth="oauth2", access="self_serve_free", api="rest", mcp="none_found", verdict="ready")
        with open(review.SHEET, "w", newline="") as f:
            w = csv.DictWriter(f, rows[0].keys()); w.writeheader(); w.writerows(rows)
        acc = review.score()
        self.assertEqual((acc["stages"]["final"]["correct"], acc["stages"]["final"]["total"]), (8, 10))
        out = os.path.join(tmp, "page.html")
        build.build(out)
        html = open(out).read()
        self.assertNotIn("{{", html)
        self.assertNotIn("<img src=x>", html)

if __name__ == "__main__":
    unittest.main()
