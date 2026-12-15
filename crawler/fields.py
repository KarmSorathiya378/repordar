"""Fields shared by discovery, search facets, and historical imports."""
from pathlib import Path
import re
from collections import Counter

DEFAULT_SEEDS = Path(__file__).with_name("seeds_universal.txt")
FIELDS = {}
for line in DEFAULT_SEEDS.read_text(encoding="utf-8-sig").splitlines():
    if line.strip() and not line.startswith("#"):
        name, topics = line.split("|")
        FIELDS[name.strip()] = topics.split()
TOPICS = {topic: field for field, topics in FIELDS.items() for topic in topics}
TOPICS.update({term: "Databases" for term in "postgres databases db mysql redis mongodb vector-database".split()})
TOPICS.update({"ai": "AI & ML", "games": "Games", "photos": "Photography & video"})
PHRASES = re.compile(r"\b(?:" + "|".join(sorted(TOPICS, key=len, reverse=True)).replace("-", "[- ]") + r")\b")


def classify(repo, fallback="Other"):
    if repo.get("field") in FIELDS:
        return repo["field"]
    scores = Counter()
    for topic in repo.get("topics") or []:
        if topic in TOPICS:
            scores[TOPICS[topic]] += 3
    text = f"{repo.get('full_name', '')} {repo.get('description') or ''}".casefold()
    for match in PHRASES.finditer(text):
        scores[TOPICS[match[0].replace(" ", "-")]] += 1
    return scores.most_common(1)[0][0] if scores else fallback
