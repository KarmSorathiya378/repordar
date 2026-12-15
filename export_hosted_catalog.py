"""Merge public, searchable metadata into the hosted snapshot atomically."""
import argparse
from datetime import date, timedelta
import json
from pathlib import Path
import re
from tempfile import NamedTemporaryFile

from crawler.purpose import task_for
from search_core import OUT_FILE, SNAPSHOT, STARTER, records

KEYS = ("id", "full_name", "description", "stars", "forks", "language",
        "license", "pushed_at", "topics", "field", "starter")
PROMOTION = re.compile(r"(?i)\b(?:cracked|keygen|free robux|casino bonus|crypto giveaway|"
                       r"airdrop claim|buy followers|essay writing service|onlyfans leak|"
                       r"free nitro|password stealer|token grabber)\b")


def public_entry(repo):
    if any(repo.get(flag) for flag in ("private", "archived", "disabled", "fork")):
        return None
    description = " ".join((repo.get("description") or "").split())
    if PROMOTION.search(description) or PROMOTION.search(repo["full_name"]):
        return None
    entry = {key: repo[key] for key in KEYS if key in repo}
    entry["description"] = description[:500]
    if isinstance(entry.get("license"), dict):
        entry["license"] = entry["license"].get("spdx_id")
    task = task_for(repo) or repo.get("problem")
    if task:
        entry["problem"] = task
    return entry


def export(source=OUT_FILE, destination=SNAPSHOT, history=None):
    names, ids = set(), set()
    cutoff = (date.today() - timedelta(days=730)).isoformat()
    with NamedTemporaryFile("w", encoding="utf-8", dir=destination.parent, delete=False) as output:
        temporary = Path(output.name)
        for path in (source, destination, STARTER, history):
            if path is None:
                continue
            if path == STARTER:
                projects = (dict(item, starter=True) for item in json.loads(STARTER.read_text(encoding="utf-8")))
            else:
                projects = records(path, include_starter=False)
            for repo in projects:
                name, rid = repo["full_name"].casefold(), repo.get("id")
                if name in names or (rid and rid in ids):
                    continue
                # The historical crawler used looser quality gates. Require
                # adoption, recent activity and an informative description.
                if path == history and (repo["stars"] < 20 or len(repo.get("description") or "") < 25
                                        or (repo.get("pushed_at") or "") < cutoff
                                        or len(repo.get("readme") or "") < 200):
                    continue
                entry = public_entry(repo)
                if not entry:
                    continue
                output.write(json.dumps(entry, ensure_ascii=False, separators=(",", ":")) + "\n")
                names.add(name)
                if rid:
                    ids.add(rid)
    temporary.replace(destination)
    print(f"Exported {len(names)} projects to {destination}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--history", type=Path, help="Import an older public crawler JSONL file")
    export(history=parser.parse_args().history)
