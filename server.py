"""Serve the local RepoRadar search API and built React frontend."""
import argparse
import json
import os
import sys
import time
import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse


sys.path.insert(0, str(Path(__file__).parent))


def _load_env():
    """Load repo-local .env into os.environ (without clobbering existing)."""
    env_file = Path(__file__).parent / ".env"
    if not env_file.exists():
        return
    import re
    for line in env_file.read_text(encoding="utf-8").splitlines():
        m = re.match(r"^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*?)\s*$", line)
        if m and m.group(1) not in os.environ:
            os.environ[m.group(1)] = m.group(2).strip().strip('"').strip("'")


_load_env()

from engine import RepoRadarEngine, summary


_engine = None


class Handler(BaseHTTPRequestHandler):
    expose_query_log = True

    def log_message(self, *args):
        pass

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path
        root = Path(__file__).parent / "web" / "dist"
        if not path.startswith("/api/"):
            name = path.removeprefix("/static/") if path.startswith("/static/") else path.lstrip("/")
            if not (root / name).is_file() and "." not in name:
                name = "index.html"
            return self._serve_static(name, root)

        eng = _engine
        qs = {name: values[0] for name, values in parse_qs(parsed.query).items()}
        if path == "/api/health":
            return self._json(dict(status="ok", repos=eng.idx.N, semantic=eng.model is not None))
        if path == "/api/stats":
            with eng.lock:
                stats = dict(repos=eng.idx.N, uptime_sec=round(time.time()-eng.start_time),
                             total_queries=eng.query_counter.total(), unique_queries=len(eng.query_counter),
                             top_queries=[dict(q=q, count=c) for q,c in eng.query_counter.most_common(15)] if self.expose_query_log else [],
                             recent=list(eng.query_log) if self.expose_query_log else [])
            return self._json(stats)
        if path == "/api/popular":
            return self._json(dict(total=eng.idx.N, starter=eng.starter_count, semantic=eng.model is not None,
                                   popular=[summary(d) for d in eng.by_stars[:12]], fields=eng.fields,
                                   languages=[dict(language=lang, count=count,
                                                   pct=round(100*count/eng.languages.total(), 1))
                                              for lang, count in eng.languages.most_common()]))
        if path == "/api/repo":
            if not qs.get("name"):
                return self._json({"error": "missing name"}, 400)
            doc = eng.idx.docs_by_name.get(qs["name"])
            if not doc:
                return self._json({"error": "repository not found"}, 404)
            item = summary(doc)
            item.update(id=doc.get("id"), topics=doc["topics"], readme=doc.get("readme") or "")
            return self._json(item)
        if path in ("/api/search", "/api/discover"):
            query = qs.get("q", "").strip()
            sort = qs.get("sort", "rrf")
            try:
                limit = int(qs.get("limit", "12"))
                offset = int(qs.get("offset", "0"))
                minimum = int(qs["min_stars"]) if "min_stars" in qs else None
                after = qs.get("updated_after")
                if after:
                    after = datetime.date.fromisoformat(after).isoformat()
                if not (1 <= limit <= 100) or min(offset, minimum or 0) < 0:
                    raise ValueError
                if len(query) > 500 or (not query and path == "/api/search"):
                    raise ValueError
                if sort not in ("rrf", "stars", "updated", "sem", "bm25"):
                    raise ValueError
            except ValueError:
                return self._json({"error": "Invalid query, filter or pagination value"}, 400)
            lang = qs.get("language")
            result = eng.search(query, limit, minimum, None if lang == "all" else lang, sort,
                                qs.get("field"), offset, after)
            return self._json(result)
        self._json({"error": "not found"}, 404)

    def _serve_static(self, name, root):
        import mimetypes
        fp = (root / name).resolve()
        if not fp.is_relative_to(root.resolve()) or not fp.is_file():
            return self._json({"error": "not found"}, 404)
        body = fp.read_bytes()
        ctype = mimetypes.guess_type(fp.name)[0] or "application/octet-stream"
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _json(self, data, status=200):
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def main():
    ap = argparse.ArgumentParser(description="RepoRadar persistent search server")
    ap.add_argument("--port", type=int, default=8123)
    ap.add_argument("--no-llm", action="store_true", help="skip Groq (faster, keyword-only understanding)")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--open", action="store_true", help="Open a browser on this machine")
    args = ap.parse_args()

    global _engine
    _engine = RepoRadarEngine()
    _engine._skip_llm = args.no_llm

    server = ThreadingHTTPServer((args.host, args.port), Handler)
    print(f"🚀 RepoRadar server on http://{args.host}:{args.port}/", file=sys.stderr)
    if args.open:
        import webbrowser
        webbrowser.open(f"http://{args.host}:{args.port}")
    try:

        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down.", file=sys.stderr)


if __name__ == "__main__":
    main()
