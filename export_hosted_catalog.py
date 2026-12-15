"""Export repository metadata for the hosted search function."""
import json
from pathlib import Path

from search_core import records

SNAPSHOT = Path(__file__).resolve().parent / "crawler" / "hosted-catalog.jsonl"
KEYS = ("id", "full_name", "description", "stars", "forks", "language",
        "license", "pushed_at", "topics", "field", "starter")


def main():
    temporary = SNAPSHOT.with_suffix(".tmp")
    count = 0
    with temporary.open("w", encoding="utf-8") as output:
        for repo in records():
            entry = {key: repo[key] for key in KEYS if key in repo}
            output.write(json.dumps(entry, ensure_ascii=False) + "\n")
            count += 1
    temporary.replace(SNAPSHOT)
    print(f"Exported {count} projects to {SNAPSHOT}")


if __name__ == "__main__":
    main()
