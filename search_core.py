"""RepoRadar — Search Core (Phase 2)
Local BM25 keyword search over crawled GitHub repos.

Reads crawler/data/repos.jsonl, builds an in-memory inverted index,
scores queries with BM25, and returns ranked repos with matched snippets.

Usage:
    python search_core.py "find me a pdf invoice parser for gst"
    python search_core.py --limit 10 --min-stars 50 "pdf invoice parser"
"""

import argparse
import gzip
import json
import math
import re
import sys
import time
from collections import Counter, defaultdict
from crawler.fields import classify
from crawler.purpose import CANONICAL, normalize, task_for
from pathlib import Path

DATA_DIR = Path(__file__).parent / "crawler" / "data"
OUT_FILE = DATA_DIR / "repos.jsonl"

# Small stopword set — frequent English words that carry no meaning for retrieval.
STOPWORDS = set("""
a an and are as at be but by for from has have how if in into is it its of on
or that the their them then there these they this to was we what when where
which who why will with you your not can do did does done i me my
""".split())

TOKEN_RE = re.compile(r"[^\W_]+(?:\.[^\W_]+)*(?:\+\+|#)?")
STARTER = Path(__file__).parent / "crawler" / "starter.json"
SNAPSHOT = STARTER.with_name("hosted-catalog.jsonl")


def records(path=OUT_FILE, include_starter=True):
    """Crawled records take precedence over the bundled metadata snapshot."""
    seen_names, seen_ids = set(), set()

    def read():
        if path.is_file():
            with path.open(encoding="utf-8", errors="replace") as f:
                for line in f:
                    try:
                        yield json.loads(line)
                    except ValueError:
                        continue
        if include_starter:
            if path == OUT_FILE and SNAPSHOT.is_file():
                yield from records(SNAPSHOT, include_starter=False)
            for item in json.loads(STARTER.read_text(encoding="utf-8")):
                yield dict(item, starter=True)

    for rec in read():
        if not isinstance(rec, dict):
            continue
        name = str(rec.get("full_name") or "").strip()
        if not re.fullmatch(r"[\w.-]+/[\w.-]+", name):
            continue
        rid = str(rec.get("id") or "")
        if name.casefold() in seen_names or (rid and rid in seen_ids):
            continue
        seen_names.add(name.casefold())
        if rid:
            seen_ids.add(rid)
        rec["full_name"] = name
        rec["field"] = classify(rec)
        for key in ("stars", "forks"):
            rec[key] = rec.get(key) or 0
        rec["topics"] = rec.get("topics") or []
        if "problem" not in rec and path != SNAPSHOT:
            rec["problem"] = task_for(rec)
        yield rec


def tokenize(text: str) -> list[str]:
    """Lowercase, split on non-alphanumeric, drop stopwords/short tokens."""
    toks = []
    for m in TOKEN_RE.finditer((text or "").lower()):
        t = m.group(0)
        if t in STOPWORDS:
            continue
        toks.append(t)
    return toks


def concepts(text):
    return [CANONICAL.get(word, word) for word in tokenize(normalize(text))]


class BM25Index:
    """In-memory Okapi BM25 index. No database — everything loaded from JSONL."""

    def __init__(self, k1: float = 1.5, b: float = 0.75):
        self.k1 = k1
        self.b = b
        self.docs: list[dict] = []          # original records
        self.doc_text: list[str] = []       # text (desc + readme) per doc
        self.doc_len: list[int] = []        # token counts
        self.avgdl = 0.0
        self.df: dict[str, int] = defaultdict(int)   # doc freq per term
        self.postings = defaultdict(list)
        self.N = 0

    def _build_text(self, rec: dict) -> str:
        """Combine searchable fields into one text block."""
        parts = []
        if rec.get("full_name"):
            parts.append(rec["full_name"])       # owner/name
        if rec.get("description"):
            parts.append(rec["description"])
        if rec.get("problem"):
            parts.append(rec["problem"])
        if rec.get("topics"):
            parts.append(" ".join(rec["topics"]))
        if rec.get("language"):
            parts.append(rec["language"])
        parts.append(rec["field"])
        if rec.get("readme"):
            parts.append(rec["readme"])
        return "\n".join(parts)

    def load(self, path: Path = OUT_FILE, max_repos: int | None = None, include_starter=None) -> int:
        if path.suffix == ".gz":
            with gzip.open(path, "rt", encoding="utf-8") as stream:
                self.docs, self.doc_len, self.postings, self.labels = json.load(stream)
            self.docs_by_name = {doc["full_name"]: doc for doc in self.docs}
            self.df = {term: len(values) for term, values in self.postings.items()}
            self.N = len(self.docs)
            self.avgdl = sum(self.doc_len) / max(self.N, 1) or 1.0
            return self.N
        if include_starter is None:
            include_starter = path == OUT_FILE
        self.docs, self.doc_text, self.doc_len = [], [], []
        self.df = defaultdict(int)
        self.postings = defaultdict(list)
        self.docs_by_name = {}
        for rec in records(path, include_starter):
            idx = len(self.docs)
            self.docs.append(rec)
            self.docs_by_name[rec["full_name"]] = rec
            text = self._build_text(rec)
            self.doc_text.append(text)
            counts = Counter(concepts(text))
            self.doc_len.append(counts.total())
            # Weight title, description and topic hits above incidental README hits.
            counts.update(concepts(rec["full_name"]) * 3)
            counts.update(concepts(" ".join(rec["topics"])) * 2)
            counts.update(concepts(rec.get("description") or ""))
            counts.update(concepts(rec.get("problem") or "") * 2)
            for term, freq in counts.items():
                self.df[term] += 1
                self.postings[term].append((idx, freq))
            if max_repos and len(self.docs) >= max_repos:
                break
        self.N = len(self.docs)
        self.labels = sorted({term for d in self.docs
                              for term in tokenize(d["full_name"] + " " + " ".join(d["topics"]))
                              if len(term) >= 5})
        self.avgdl = sum(self.doc_len) / max(self.N, 1) or 1.0
        return self.N

    def _idf(self, term: str) -> float:
        df = self.df.get(term, 0)
        return math.log(1 + (self.N - df + 0.5) / (df + 0.5))

    def score_terms(self, terms: list[str], allowed=None) -> list[tuple[int, float]]:
        """Return list of (doc_idx, score) for docs matching any term."""
        accum: dict[int, float] = defaultdict(float)
        matches = Counter()
        for term in terms:
            idf = self._idf(term)
            if idf == 0:
                continue
            for doc, cnt in self.tf_entries(term):
                if allowed is not None and not allowed(self.docs[doc]):
                    continue
                matches[doc] += 1
                denom = cnt + self.k1 * (1 - self.b + self.b * self.doc_len[doc] / self.avgdl)
                accum[doc] += idf * (cnt * (self.k1 + 1)) / max(denom, 1e-9)
        if len(terms) > 1 and matches:
            # Prefer broad coverage of a user's task to one rare word.
            best_match = max(matches.values())
            threshold = best_match if best_match <= 3 else max(3, best_match * 0.7)
            accum = {doc: score * matches[doc] for doc, score in accum.items()
                     if matches[doc] >= threshold}
        return sorted(accum.items(), key=lambda kv: -kv[1])

    def tf_entries(self, term):
        return self.postings.get(term, ())


def extract_snippet(text: str, terms: set[str], span: int = 160) -> str:
    """Use character offsets. Prefer windows covering distinct query words."""
    hits = [m for m in TOKEN_RE.finditer(text) if CANONICAL.get(m[0].casefold(), m[0].casefold()) in terms]
    if not hits:
        return ""
    left, best, start = 0, (0, 0), 0
    counts = Counter()
    for right, hit in enumerate(hits):
        counts[hit.group().casefold()] += 1
        while left < right and hit.end() - hits[left].start() > span:
            key = hits[left].group().casefold()
            counts[key] -= 1
            if not counts[key]:
                del counts[key]
            left += 1
        score = (len(counts), right - left + 1)
        if score > best:
            best = score
            start = max(0, (hits[left].start() + hit.end() - span) // 2)
    start = min(start, max(0, len(text)-span))
    stop = start + span
    return ("…" if start else "") + text[start:stop] + ("…" if stop < len(text) else "")


def highlight(text: str, terms: set[str]) -> str:
    return TOKEN_RE.sub(lambda m: f"**{m[0]}**" if CANONICAL.get(m[0].casefold(), m[0].casefold()) in terms else m[0], text)


def search(query: str, index: BM25Index, limit: int = 10, min_stars: int = 0) -> list[dict]:
    terms = set(concepts(query))
    if not terms:
        return []
    scored = index.score_terms(list(terms))
    out = []
    for doc, score in scored:
        rec = index.docs[doc]
        if min_stars and rec.get("stars", 0) < min_stars:
            continue
        snippet = extract_snippet(index.doc_text[doc], terms)
        out.append({
            "full_name": rec["full_name"],
            "stars": rec.get("stars", 0),
            "language": rec.get("language"),
            "description": rec.get("description", ""),
            "score": round(score, 3),
            "matched_terms": sorted(terms & set(set(tokenize(index.doc_text[doc])))),
            "snippet": highlight(snippet, terms).replace("\n", " "),
        })
        if len(out) >= limit:
            break
    return out


def main():
    ap = argparse.ArgumentParser(description="RepoRadar local search")
    ap.add_argument("query", nargs="+", help="plain-English query")
    ap.add_argument("--limit", type=int, default=10)
    ap.add_argument("--min-stars", type=int, default=0)
    args = ap.parse_args()

    t0 = time.time()
    idx = BM25Index()
    n = idx.load(OUT_FILE)
    print(f"📚 Indexed {n} repos in {time.time()-t0:.2f}s\n", file=sys.stderr)

    query = " ".join(args.query)
    results = search(query, idx, limit=args.limit, min_stars=args.min_stars)
    print(f"🔍 \"{query}\" — {len(results)} results\n")
    for r in results:
        print(f"#{r['score']:.1f}  {r['full_name']}  ⭐{r['stars']}  ({r['language'] or '?'})")
        if r["description"]:
            print(f"   {r['description'][:120]}")
        if r["snippet"]:
            print(f"   ↳ {r['snippet'][:200]}")
        print()


if __name__ == "__main__":
    main()
