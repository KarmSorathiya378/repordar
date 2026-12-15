"""Budgeted GitHub discovery. One writer, resumable pages, fair turns by field."""
import argparse
from collections import Counter
from contextlib import closing, contextmanager
from datetime import date, datetime, timedelta, timezone
import json
import os
from pathlib import Path
import re
import sqlite3
import time
import urllib.error
import urllib.parse
import urllib.request

if __package__:
    from .fields import DEFAULT_SEEDS, FIELDS, classify
    from .purpose import task_for
else:
    from fields import DEFAULT_SEEDS, FIELDS, classify
    from purpose import task_for

DATA_DIR = Path(__file__).with_name("data")
OPEN = "Open discovery"
PAGE_SIZE = 100
DAY = 86400


def plan(path=DEFAULT_SEEDS):
    """Support plain seed files as well as grouped topic lists."""
    fields = {}
    seen = set()
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        line = " ".join(line.split())
        if not line or line.startswith("#"):
            continue
        if "|" in line:
            name, topics = line.split("|", 1)
            queries = ["topic:" + item for item in topics.split()]
        else:
            name, queries = line, [line]
        for query in queries:
            if query.casefold() not in seen:
                fields.setdefault(name.strip(), []).append(query)
                seen.add(query.casefold())
    if path.resolve() == DEFAULT_SEEDS.resolve():
        fields["Creator tools"].insert(0, 'instagram "comment" "DM" automation in:name,description')
        # Include small projects without a topic or programming language.
        fields = {OPEN: ["stars:20..250", "stars:251..2000", "stars:>2000", "stars:2..19", "stars:0..1"], **fields}
    return fields


def fresh_plan(today=None):
    """Independent age bands so older, popular projects can't fill every page."""
    today = today or datetime.now(timezone.utc).date()
    bands = ((0, 2, 8), (3, 7, 15), (8, 30, 25), (31, 90, 75))
    return {
        f"Recent ({youngest}–{oldest} days)": [
            f"created:{today-timedelta(days=oldest)}..{today-timedelta(days=youngest)} "
            f"stars:>={stars} is:public archived:false fork:false"
        ]
        for youngest, oldest, stars in bands
    }


def normalize_repo_name(name):
    name = re.sub(r"^(https?://github\.com/|git@github\.com:)", "", name.strip().casefold())
    return name.strip("/").removesuffix(".git")


def cheap_metadata_filter(repo: dict, *, allow_recent=False) -> tuple[bool, str]:
    """Reject low-quality candidates before fetching their README."""
    stars = repo.get("stargazers_count", 0)
    forks = repo.get("forks_count", 0)

    if repo.get("archived", False):
        return False, "archived"
    if repo.get("disabled", False):
        return False, "disabled"

    has_license = (repo.get("license") or {}).get("spdx_id") not in (None, "", "NOASSERTION")
    is_popular = (stars >= 50) or (forks >= 10)
    if not has_license and not is_popular:
        return False, "no real license"

    if repo.get("fork") or repo.get("private"):
        return False, "fork or private"
    if not allow_recent and repo.get("created_at"):
        try:
            created = datetime.fromisoformat(repo["created_at"].replace("Z", "+00:00"))
            if (datetime.now(timezone.utc) - created).days < 30:
                return False, "too_fresh"
        except (ValueError, TypeError):
            pass
    pushed_at = repo.get("pushed_at") or ""
    if pushed_at:
        try:
            pushed_dt = datetime.fromisoformat(pushed_at.replace("Z", "+00:00"))
            if (datetime.now(timezone.utc) - pushed_dt).days > 730:
                return False, f"inactive {(datetime.now(timezone.utc) - pushed_dt).days}d"
        except (ValueError, TypeError):
            pass

    return True, ""

# Backwards compatibility alias
def gate_meta(repo: dict) -> tuple[bool, str]:
    return cheap_metadata_filter(repo)


def credentials():
    token = os.getenv("GITHUB_TOKEN")
    path = Path(__file__).resolve().parents[1] / ".env"
    if not token and path.exists():
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            key, _, value = line.partition("=")
            if key.strip() == "GITHUB_TOKEN":
                token = value.strip().strip("'\"")
    return token


class Pause(Exception):
    """Stop this run and leave the current page or candidate pending."""


class GitHub:
    def __init__(self, state, budget):
        self.state = state
        self.budget = budget
        self.calls = Counter()
        self.token = credentials()

    def get(self, path, raw=False):
        if self.calls.total() >= self.budget:
            raise Pause("Request budget reached")
        remaining = self.state.get("resume_at", 0) - time.time()
        if remaining > 0:
            raise Pause(f"GitHub cooldown, retry in {remaining:.0f}s")
        if not raw:
            time.sleep(max(0, self.state.get("next_search", 0) - time.time()))
            self.state["next_search"] = time.time() + (2.1 if self.token else 6.1)
        headers = {"Accept": "application/vnd.github.raw+json" if raw else "application/vnd.github+json",
                   "User-Agent": "RepoRadar/1.0", "X-GitHub-Api-Version": "2022-11-28"}
        if self.token:
            headers["Authorization"] = "Bearer " + self.token
        request = urllib.request.Request("https://api.github.com/" + path, headers=headers)
        self.calls["readme" if raw else "search"] += 1
        try:
            with urllib.request.urlopen(request, timeout=20) as response:
                if response.headers.get("X-RateLimit-Remaining") == "0":
                    self.state["resume_at"] = int(response.headers.get("X-RateLimit-Reset") or time.time()+60) + 1
                if raw:
                    return response.read(48000).decode("utf-8", "replace")[:12000]
                return json.load(response)
        except urllib.error.HTTPError as e:
            if raw and e.code in (404, 410, 451):
                return ""
            if e.code in (403, 429):
                delay = int(e.headers.get("Retry-After") or 60)
                reset = int(e.headers.get("X-RateLimit-Reset") or 0) if e.headers.get("X-RateLimit-Remaining") == "0" else 0
                self.state["resume_at"] = max(time.time()+delay, reset) + 1
            raise Pause(f"GitHub HTTP {e.code}, progress retained") from e
        except (OSError, ValueError) as e:
            raise Pause(f"GitHub request failed ({type(e).__name__}), progress retained") from e


@contextmanager
def single_writer(directory):
    """The OS releases this lock on exit, including after a crash."""
    directory.mkdir(parents=True, exist_ok=True)
    with (directory / "writer.lock").open("a+b") as f:
        f.seek(0)
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise SystemExit("Another crawler is already using this data directory.") from exc
        yield


def rows(path):
    if path.exists():
        with path.open(encoding="utf-8", errors="replace") as f:
            for line in f:
                try:
                    yield json.loads(line)
                except ValueError:
                    continue


def append(path, item):
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(item, ensure_ascii=False) + "\n")


def compact(repo, field):
    return dict(id=repo["id"], full_name=repo["full_name"], description=repo.get("description") or "",
                stars=repo.get("stargazers_count", 0), forks=repo.get("forks_count", 0),
                license=(repo.get("license") or {}).get("spdx_id"), language=repo.get("language"),
                topics=repo.get("topics") or [], pushed_at=repo.get("pushed_at"),
                field=classify(repo, field if field in FIELDS else "Other"))


class Discovery:
    def __init__(self, directory, budget=48, gate=True, *, fresh=False):
        self.output = directory / "repos.jsonl"
        self.rejected = directory / "rejections.jsonl"
        self.file = directory / ("fresh.sqlite3" if fresh else "discovery.sqlite3")
        self.fresh = fresh
        self.active = None
        # Keep each query page separate, so a turn never rewrites all the
        # other fields' queued metadata. The empty key holds scheduler state.
        with closing(sqlite3.connect(self.file)) as db:
            db.execute("CREATE TABLE IF NOT EXISTS progress (seed TEXT PRIMARY KEY, payload TEXT NOT NULL)")
            self.queries = {seed: json.loads(data) for seed, data in db.execute("SELECT seed, payload FROM progress")}
            self.state = self.queries.pop("", {})
            old = directory / "discovery.json"
            if not fresh and not self.state and old.is_file():
                self.state = json.loads(old.read_text(encoding="utf-8"))
                self.queries = self.state.pop("queries", {})
                with db:
                    db.executemany("INSERT OR REPLACE INTO progress VALUES (?, ?)",
                                   [(seed, json.dumps(entry)) for seed, entry in self.queries.items()]
                                   + [("", json.dumps(self.state))])
        self.fields = self.state.setdefault("fields", {})
        if fresh:
            # Rescan the top results on every run. Recently rising repos
            # can move between pages between consecutive GitHub searches.
            self.fields.clear()
            self.queries.clear()
            with closing(sqlite3.connect(self.file)) as db, db:
                db.execute("DELETE FROM progress WHERE seed != ''")
        self.client = GitHub(self.state, budget)
        self.gate = gate
        self.ids, self.names = set(), set()
        self.coverage, self.saved = Counter(), Counter()
        for repo in rows(self.output):
            if repo.get("full_name") and not self.known(repo):
                self.remember(repo)
                self.coverage[classify(repo)] += 1
        for item in rows(self.rejected):
            # Old duplicate logs do not prove a README was fetched.
            if item.get("reason") in ("duplicate", "too_fresh") or not item.get("repo"):
                continue
            try:
                age = time.time() - datetime.fromisoformat(item["timestamp"]).timestamp()
            except (KeyError, ValueError, TypeError):
                continue
            if age < (6 * 3600 if fresh else 30 * DAY) and gate:
                self.remember({"id": item.get("id"), "full_name": item["repo"]})

    def known(self, repo):
        return str(repo.get("id")) in self.ids or normalize_repo_name(repo["full_name"]) in self.names

    def remember(self, repo):
        if repo.get("id"):
            self.ids.add(str(repo["id"]))
        self.names.add(normalize_repo_name(repo["full_name"]))

    def reject(self, repo, query, reason):
        self.remember(repo)
        append(self.rejected, dict(id=repo["id"], repo=repo["full_name"], seed=query, reason=reason,
                                   timestamp=datetime.now(timezone.utc).isoformat()))

    def checkpoint(self):
        updates = [("", json.dumps(self.state))]
        if self.active:
            updates.append((self.active, json.dumps(self.queries[self.active])))
        with closing(sqlite3.connect(self.file)) as db, db:
            db.executemany("INSERT OR REPLACE INTO progress VALUES (?, ?)", updates)

    def choose(self, schedule, excluded):
        # Underserved fields win ties. Continue the rotation across restarts.
        def priority(field):
            return (self.fields.get(field, {}).get("turns", 0), self.coverage[field])
        for field in sorted(schedule, key=priority):
            if field in excluded:
                continue
            queries = schedule[field]
            start = self.fields.get(field, {}).get("cursor", 0)
            for i in range(start, start + len(queries)):
                seed = queries[i % len(queries)]
                entry = self.queries.get(seed, {})
                if entry.get("retry_at", 0) > time.time():
                    continue
                if entry.get("pending") or entry.get("after", 0) <= time.time():
                    return field, seed, (i+1) % len(queries)
        return None

    def fetch_page(self, field, seed, entry):
        page = entry.get("page", 1)
        search = seed
        if field == OPEN:
            end = date.fromisoformat(entry.setdefault("end", (date.today()-timedelta(days=31)).isoformat()))
            search += f" created:{end-timedelta(days=89)}..{end}"
        if field in FIELDS or field == OPEN:
            search += " is:public archived:false fork:false"
        params = dict(q=search, sort=entry.get("sort", "stars"), order="desc", per_page=PAGE_SIZE, page=page)
        data = self.client.get("search/repositories?" + urllib.parse.urlencode(params))
        if not isinstance(data.get("items"), list) or data.get("incomplete_results"):
            raise Pause("Incomplete page, cursor retained")
        pending = []
        owners = set()
        for item in data["items"]:
            if item.get("private") or self.known(item):
                entry["skipped"] = entry.get("skipped", 0) + 1
                continue
            if self.gate:  # use the search response before spending a README request
                ok, reason = cheap_metadata_filter(item, allow_recent=self.fresh)
                if not ok:
                    if reason != "too_fresh":
                        self.reject(item, seed, reason)
                    continue
            owner = item["full_name"].split("/")[0].casefold()
            if owner not in owners:
                pending.insert(len(owners), compact(item, field))
                owners.add(owner)
            else:
                pending.append(compact(item, field))
        entry["pending"] = pending
        entry["fetched"] = entry.get("fetched", 0) + len(data["items"])
        last = page*PAGE_SIZE >= min(1000, data.get("total_count", 1000)) or len(data["items"]) < PAGE_SIZE
        if last:
            entry.update(page=1, after=time.time() + 7*DAY)
            entry["sort"] = "updated" if entry.get("sort", "stars") == "stars" else "stars"
            if field == OPEN:
                previous = end - timedelta(days=90)
                if previous.year < 2008:
                    entry.pop("end")
                else:
                    entry["end"] = previous.isoformat()
                    entry["after"] = 0
        else:
            entry["page"] = page + 1
            if len(pending) < 5:
                entry["after"] = time.time() + DAY

    def turn(self, field, seed, cursor, per_field, quotas):
        self.active = seed
        entry = self.queries.setdefault(seed, {})
        if not entry.get("pending"):
            self.fetch_page(field, seed, entry)
        if entry["pending"] and self.client.calls.total() >= self.client.budget:
            # A search-only final request must not push this page to the back
            # of a full topic rotation.
            return
        meta = self.fields.setdefault(field, {})
        meta.update(cursor=cursor, turns=meta.get("turns", 0) + 1)
        self.checkpoint()
        attempts = 0
        for repo in entry["pending"][:]:
            if attempts >= per_field or self.client.calls.total() >= self.client.budget:
                break
            if self.known(repo):
                entry["pending"].remove(repo)
                continue
            category = repo["field"]
            if quotas[category] >= per_field:
                continue
            readme = self.client.get(f"repos/{repo['full_name']}/readme", raw=True)
            attempts += 1
            quotas[category] += 1
            if self.gate and len(readme.strip()) < 200:
                self.reject(repo, seed, "readme_too_short")
            else:
                append(self.output, dict(repo, readme=readme, problem=task_for(repo)))
                self.remember(repo)
                self.coverage[category] += 1
                self.saved[category] += 1
                entry["saved"] = entry.get("saved", 0) + 1
            entry["pending"].remove(repo)
        print(f"{field} / {seed} - {attempts} README requests, {len(entry['pending'])} queued", flush=True)

    def run(self, schedule, per_field=3, loop=False, defer_failures=False):
        visited, quotas = set(), Counter()
        try:
            while self.client.calls.total() < self.client.budget:
                choice = self.choose(schedule, visited)
                if not choice:
                    if not loop or not visited:
                        break
                    visited.clear()
                    quotas.clear()
                    continue
                try:
                    self.turn(*choice, per_field, quotas)
                except Pause:
                    # A stale page or broken README must not starve unrelated fields.
                    if defer_failures and self.state.get("resume_at", 0) <= time.time() and self.active:
                        self.queries[self.active]["retry_at"] = time.time() + 900
                    raise
                visited.add(choice[0])
                self.checkpoint()
        finally:
            self.checkpoint()
            print(f"{dict(self.client.calls)} calls, {self.saved.total()} saved across {len(self.saved)} fields")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--seed")
    group.add_argument("--fresh", action="store_true", help="Scan recent GitHub projects by age and stars")
    group.add_argument("--seeds-file", type=Path, default=DEFAULT_SEEDS)
    parser.add_argument("--gate", action=argparse.BooleanOptionalAction, default=True)
    parser.add_argument("--loop", action="store_true", help="Allow multiple rotations within this budget")
    parser.add_argument("--continuous", action="store_true", help="Repeat bounded runs with cooldowns")
    parser.add_argument("--skip-hosted", action="store_true", help="Skip projects in the public snapshot")
    parser.add_argument("--max-requests", type=int, default=48)
    parser.add_argument("--per-field", type=int, default=3, help="README attempts per turn")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    def schedule():
        if args.fresh:
            return fresh_plan()
        return {args.seed: [args.seed]} if args.seed else plan(args.seeds_file)

    if args.max_requests < 1 or args.per_field < 1 or not schedule():
        parser.error("Provide seeds and positive limits")
    if args.dry_run:
        seeds = schedule()
        print(f"{len(seeds)} fields, {sum(map(len, seeds.values()))} queries, "
              f"at most {args.max_requests} requests, {args.per_field} READMEs per turn")
        for field, queries in seeds.items():
            print(field, "->", queries[0])
        return
    with single_writer(DATA_DIR):
        while True:
            crawl = Discovery(DATA_DIR, args.max_requests, args.gate, fresh=args.fresh)
            if args.skip_hosted:
                for repo in rows(DATA_DIR.parent / "hosted-catalog.jsonl"):
                    if not crawl.known(repo):
                        crawl.remember(repo)
                        crawl.coverage[classify(repo)] += 1
            try:
                crawl.run(schedule(), args.per_field, not args.fresh and (args.loop or args.continuous),
                          defer_failures=args.continuous or args.skip_hosted)
            except Pause as e:
                if not args.continuous and not (args.skip_hosted and crawl.saved.total()):
                    raise SystemExit(str(e)) from e
                print(e, flush=True)
            if not args.continuous:
                break
            delay = max(300, crawl.state.get("resume_at", 0) - time.time())
            print(f"Next batch in {delay:.0f}s", flush=True)
            time.sleep(delay)


if __name__ == "__main__":
    main()
