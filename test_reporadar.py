"""Offline regression tests. No GitHub, Groq or model downloads."""
from collections import Counter
from datetime import date, datetime, timezone
import json
from pathlib import Path
import tempfile
from threading import Thread
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import urlopen

import server
from crawler.crawler import Discovery, GitHub, Pause, append, fresh_plan, plan, rows, single_writer
from crawler.fields import FIELDS, classify
from crawler.purpose import task_for
from export_hosted_catalog import export
from engine import RepoRadarEngine, rrf_fuse
from query_understand import parse_query
from search_core import BM25Index, extract_snippet, highlight, tokenize


def project(number, topic="music", **changes):
    data = dict(id=number, full_name=f"owner{number}/project", topics=[topic],
                stargazers_count=24, license={"spdx_id": "MIT"})
    return dict(data, **changes)


class FakeGitHub:
    def __init__(self, pages, budget=48, fail=False):
        self.calls = Counter()
        self.pages = iter(pages)
        self.budget = budget
        self.fail = fail
        self.paths = []

    def get(self, path, raw=False):
        if self.calls.total() >= self.budget:
            raise Pause("Test budget reached")
        self.paths.append(path)
        self.calls["readme" if raw else "search"] += 1
        if raw:
            if self.fail:
                raise Pause("Transient network error")
            return "README " * 40
        return {"items": next(self.pages)}


class DiscoveryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)

    def run_crawl(self, pages, seeds, budget=48, cap=3, fail=False, loop=False):
        crawler = Discovery(self.path)
        crawler.client = FakeGitHub(pages, budget, fail)
        crawler.run(seeds, cap, loop)
        return crawler

    def test_universal_and_custom_queries(self):
        schedule = plan()
        self.assertGreaterEqual(len(FIELDS), 30)
        self.assertIn("Open discovery", schedule)
        self.assertTrue(set(FIELDS).issubset(schedule))
        self.assertEqual(classify({"topics": ["postgresql"]}), "Databases")
        path = self.path / "seeds"
        path.write_text(" # comment\n My Query\n my   query\n", encoding="utf-8")
        self.assertEqual(plan(path), {"My Query": ["My Query"]})

    def test_zero_readme_cost_for_known_forks_and_rejections(self):
        append(self.path / "repos.jsonl", {"id": 1, "full_name": "one/demo"})
        page = [project(1), project(2, full_name="ONE/DEMO"), project(3, archived=True),
                project(4, fork=True), project(5, license=None), project(6, private=True)]
        crawler = self.run_crawl([page], {"music": ["music"]})
        self.assertEqual(crawler.client.calls, {"search": 1})
        self.assertEqual(len(list(rows(crawler.rejected))), 3)

    def test_fresh_scan_rechecks_top_results_and_admits_new_projects(self):
        schedule = fresh_plan(date(2026, 1, 1))
        self.assertEqual(len(schedule), 4)
        field, query = next(iter(schedule.items()))
        self.assertIn("created:2025-12-30..2026-01-01 stars:>=8", query[0])
        new = project(1, created_at=datetime.now(timezone.utc).isoformat())
        self.run_crawl([[new]], {field: query})
        self.assertFalse(list(rows(self.path / "repos.jsonl")))

        for index in (1, 2):
            scan = Discovery(self.path, fresh=True)
            scan.client = FakeGitHub([[new, project(index)]])
            scan.run({field: query})
            self.assertIn("page=1", scan.client.paths[0])
            self.assertEqual(scan.saved.total(), 1)
        self.assertEqual([r["id"] for r in rows(scan.output)], [1, 2])

    def test_real_field_cap_and_round_robin_resume(self):
        seeds = {"Music & audio": ["music"], "Games": ["game"], "Design": ["design"]}
        pages = [[project(1,"database"),project(2,"database")],
                 [project(3,"database"),project(4,"game")]]
        first = self.run_crawl(pages, seeds, budget=4, cap=1)
        self.assertEqual(first.client.calls.total(), 4)
        self.assertEqual(first.saved, {"Databases": 1, "Games": 1})
        second = self.run_crawl([[project(5,"design")]], seeds, budget=2, cap=1)
        self.assertIn("q=design", second.client.paths[0])
        self.assertEqual(second.saved, {"Design": 1})

    def test_budget_reuses_pending_page_and_deduplicates(self):
        seeds = {"custom": ["one query"]}
        first = self.run_crawl([[project(1),project(1),project(2)]], seeds, budget=2, loop=True)
        self.assertEqual(first.client.calls.total(), 2)
        second = self.run_crawl([], seeds)
        self.assertEqual(second.client.calls, {"readme": 1})
        self.assertEqual([r["id"] for r in rows(first.output)], [1,2])
        self.assertFalse(first.rejected.exists())
        third = self.run_crawl([], seeds, loop=True)
        self.assertEqual(third.client.calls.total(), 0)

    def test_large_duplicate_page_and_resume_next_page(self):
        seeds = {"Demo": ["topic:music"]}
        first = self.run_crawl([[project(1)] * 100], seeds, cap=1)
        self.assertEqual(first.client.calls, {"search": 1, "readme": 1})
        second = self.run_crawl([], seeds)
        self.assertEqual(second.client.calls.total(), 0)
        # Once the duplicate tail is drained, resume at page 2, never page 1.
        third = self.run_crawl([[project(2)]], seeds)
        self.assertIn("page=2", third.client.paths[0])
        self.assertEqual(third.saved.total(), 1)

    def test_checkpoint_keeps_other_fields_and_single_call_budget(self):
        seeds = {"Music & audio": ["topic:music"], "Games": ["topic:game"]}
        first = self.run_crawl([[project(1),project(2)]], seeds, budget=1)
        self.assertEqual(first.client.calls, {"search": 1})
        second = self.run_crawl([[project(3, "game"), project(4, "game")]], seeds, cap=1)
        self.assertEqual(second.client.calls, {"readme": 2, "search": 1})
        third = self.run_crawl([], seeds, cap=1)
        self.assertEqual(third.client.calls, {"readme": 2})
        self.assertEqual(len(list(rows(third.output))), 4)

    def test_transient_failure_does_not_reject(self):
        seeds = {"custom": ["one query"]}
        with self.assertRaises(Pause):
            self.run_crawl([[project(7)]], seeds, fail=True)
        self.assertFalse((self.path / "rejections.jsonl").exists())
        second = self.run_crawl([], seeds)
        self.assertEqual(second.client.calls, {"readme": 1})
        self.assertEqual(second.saved.total(), 1)

    def test_exclusive_writer(self):
        with single_writer(self.path):
            with self.assertRaises(SystemExit):
                with single_writer(self.path):
                    self.fail("Double writer")

    def test_rate_limit_stops_without_recursive_retries(self):
        state = {}
        client = GitHub(state, 8)
        error = HTTPError("https://api.github.com", 429, "Too many", {"Retry-After": "60"}, None)
        with patch("urllib.request.urlopen", side_effect=error) as request:
            for _ in range(2):
                with self.assertRaises(Pause):
                    client.get("repos/a/b/readme", raw=True)
            request.assert_called_once()
        self.assertIn("resume_at", state)
        self.assertEqual(client.calls.total(), 1)


class SearchTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "repos.jsonl"
        for i, lang in enumerate(["Python", "Go", "Python", "C++"]):
            append(self.path, dict(full_name=f"team/pdf-{i}", language=lang, stars=i*100,
                                   description="PDF invoice parser", topics=["pdf"],
                                   pushed_at=f"202{i+1}-01-01T00:00:00Z"))
        self.engine = RepoRadarEngine(False, self.path, semantic=False)
        self.engine._skip_llm = True

    def test_independent_ranks(self):
        a,b = [dict(full_name=name, stars=0, score=1) for name in ["a", "b"]]
        result = rrf_fuse([a,b],[b])
        self.assertEqual(result[0]["full_name"], "b")
        self.assertAlmostEqual(result[0]["rrf"], 1/61 + 1/62)

    def test_renamed_repository_lookup(self):
        append(self.path, dict(full_name="wrong-nebula/sculta", language="Rust",
                               stars=100, description="3D modeling engine"))
        engine = RepoRadarEngine(False, self.path, semantic=False)
        engine._skip_llm = True
        for query in ("sculta", "Forma 3D", "https://github.com/wrong-nebula/forma.git"):
            self.assertEqual(engine.search(query)["results"][0]["full_name"], "wrong-nebula/sculta")
        self.assertEqual(engine.search("Forma 3D", language_override="Python")["total"], 0)

    def test_conversational_search_ranks_the_task_and_preserves_filters(self):
        for name, language, desc in (
            ("demo/budget", "Python", "A personal budget and expense tracker"),
            ("demo/metrics", "Go", "See how much money goes into cloud compute every month"),
            ("demo/uptime", "TypeScript", "Uptime monitor for web services"),
            ("demo/maps", "C++", "Offline maps and navigation"),
        ):
            append(self.path, dict(full_name=name, language=language, stars=500, description=desc))
        engine = RepoRadarEngine(False, self.path, semantic=False)
        engine._skip_llm = True
        for query, expected in (
            ("I want to see where my money goes every month", "demo/budget"),
            ("alert me if my website stops responding", "demo/uptime"),
            ("go offline with maps", "demo/maps"),
        ):
            self.assertEqual(engine.search(query)["results"][0]["full_name"], expected)
        self.assertEqual(parse_query("a web server written in Go", False)["filters"]["language"], "go")
        self.assertEqual(parse_query("go offline with maps in Python", False)["filters"]["language"], "python")
        self.assertEqual(engine.search("go offline with maps", language_override="Go")["total"], 0)

    def test_task_search_and_catalog_refresh(self):
        source = self.path.with_name("new.jsonl")
        snapshot = self.path.with_name("public.jsonl")
        append(snapshot, dict(id=42, full_name="team/old", description="A previously crawled repository"))
        append(source, dict(id=43, full_name="team/inbox", description="Instagram comment-to-DM automation",
                            readme="Local content only", topics=["instagram-automation"]))
        append(source, dict(id=44, full_name="team/hidden", private=True))
        export(source, snapshot)
        export(source, snapshot)
        catalog = list(rows(snapshot))
        self.assertEqual(sum(d["full_name"] == "team/old" for d in catalog), 1)
        self.assertEqual(sum(d["full_name"] == "team/inbox" for d in catalog), 1)
        self.assertFalse(any("readme" in d or d["full_name"] == "team/hidden" for d in catalog))
        engine = RepoRadarEngine(False, snapshot, semantic=False)
        engine._skip_llm = True
        for phrase in ("Zorcha.com", "send a DM when someone comments on Instagram"):
            first = engine.search(phrase)["results"][0]
            self.assertEqual(first["full_name"], "team/inbox")
            self.assertIn("Instagram", first["problem"])
            self.assertIn("comment-to-DM", first["solution"])
        self.assertEqual(engine.search("back up my pictures")["results"][0]["full_name"], "immich-app/immich")
        self.assertFalse(task_for({"description": "A toolkit for Python"}))

    def test_real_character_offsets_case_and_tokens(self):
        text = "line " * 100 + "PDF Invoice Parser"
        self.assertIn("**PDF** Invoice", highlight(extract_snippet(text, {"pdf"}), {"pdf"}))
        self.assertEqual(tokenize("C++ C# 日本語 game-engine"), ["c++", "c#", "日本語", "game", "engine"])

    def test_filters_pagination_and_exact_name(self):
        search = self.engine.search
        result = search("pdf in python 100+ stars")
        self.assertEqual([item["stars"] for item in result["results"]], [200])
        self.assertEqual(search("pdf in C++")["total"], 1)
        self.assertEqual(search("pdf in Python")["total"], 2)
        self.assertEqual(search("https://github.com/team/pdf-2.git/")["results"][0]["full_name"], "team/pdf-2")
        self.assertEqual(search("", field="Documents", offset=1, sort_by="stars", limit=1)["results"][0]["stars"], 200)
        self.assertEqual(search("pdf", updated_after="2024-01-01")["total"], 1)
        self.assertEqual(search("unfindable")["total"], 0)
        self.assertEqual(search("documnts")["total"], 0)
        misspelt = search("ownerr")
        self.assertIsNone(misspelt["correction"])
        self.assertIsNone(parse_query("newspaper", False)["filters"]["updated_after"])

    def test_reload_is_idempotent(self):
        idx = BM25Index()
        for _ in range(2):
            idx.load(self.path)
            self.assertEqual(idx.df["pdf"], 4)
            self.assertEqual(len(idx.doc_len), 4)

    def test_starter_and_http(self):
        server._engine = RepoRadarEngine(False, semantic=False)
        server._engine._skip_llm = True
        http = server.ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        self.addCleanup(http.server_close)
        Thread(target=http.serve_forever, daemon=True).start()
        self.addCleanup(http.shutdown)
        def get(path):
            with urlopen(f"http://127.0.0.1:{http.server_port}/api/{path}", timeout=10) as response:
                return json.load(response)
        repos = get("discover")["results"]
        self.assertEqual(len({r["field"] for r in repos}), 12)
        self.assertGreaterEqual(get("health")["repos"], 100)
        self.assertEqual(get("search?q=godot")["results"][0]["full_name"].lower(), "godotengine/godot")
        self.assertIn("readme", get("repo?name=" + repos[0]["full_name"]))
        typo = get("search?q=excalidrw")
        self.assertEqual(typo["correction"], "excalidraw")
        self.assertEqual(typo["results"][0]["full_name"], "excalidraw/excalidraw")
        with self.assertRaises(HTTPError) as error:
            get("search?q=test&limit=wrong")
        self.assertEqual(error.exception.code, 400)


if __name__ == "__main__":
    unittest.main()
