"""Vercel Python Function for the RepoRadar catalog."""
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit

import server
from engine import RepoRadarEngine

snapshot = Path(__file__).resolve().parents[1] / "crawler" / "hosted-catalog.jsonl"
compiled = snapshot.with_name("catalog-index.json.gz")
server._engine = RepoRadarEngine(path=compiled if compiled.is_file() else snapshot, semantic=False)
server._engine._skip_llm = True


class handler(server.Handler):
    expose_query_log = False

    def do_GET(self):
        request = urlsplit(self.path)
        params = parse_qs(request.query)
        routes = params.pop("__route", [])
        route = request.path.removeprefix("/api/")
        if request.path in ("/api/catalog", "/api/catalog.py"):
            route = routes[0] if routes else ""
        if route not in {"health", "stats", "popular", "repo", "search", "discover"}:
            return self._json({"error": "not found"}, 404)
        query = urlencode(params, doseq=True)
        self.path = f"/api/{route}" + (f"?{query}" if query else "")
        return super().do_GET()
