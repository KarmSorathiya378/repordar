"""Local discovery and hybrid retrieval shared by HTTP and CLI clients."""
from collections import Counter, deque
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from difflib import get_close_matches
import json
import math
import re
import sys
import threading
import time

from query_understand import parse_query
from crawler.purpose import FILLER, task_queries
from search_core import BM25Index, OUT_FILE, concepts, extract_snippet, highlight

# Historical names for repositories that have moved or been renamed.
REPO_ALIASES = {"wrong-nebula/forma": "wrong-nebula/sculta", "forma 3d": "wrong-nebula/sculta"}

# Start with everyday tasks across different fields. Other projects in each
# field keep their popularity order, and explicit sorts ignore this selection.
FEATURED = {name: rank for rank, name in enumerate((
    "immich-app/immich", "excalidraw/excalidraw", "n8n-io/n8n",
    "openai/whisper", "actualbudget/actual", "godotengine/godot",
    "organicmaps/organicmaps", "mealie-recipes/mealie", "brightbeanxyz/brightbean-chat",
    "localsend/localsend", "paperless-ngx/paperless-ngx", "ankitects/anki",
))}


def rrf_fuse(bm25, sem, k=60):
    merged = {}
    for key, results in (("bm25", bm25), ("sem", sem)):
        for rank, item in enumerate(results, 1):
            name = item["full_name"]
            row = merged.setdefault(name, dict(full_name=name, stars=item["stars"], rrf=0.,
                                                bm25_score=None, sem_score=None,
                                                bm25_rank=None, sem_rank=None))
            row[key + "_score"] = item["score"]
            row[key + "_rank"] = rank
            row["rrf"] += 1 / (k + rank)
    return sorted(merged.values(), key=lambda r: -r["rrf"])


def diversify(docs):
    """Interleave fields. Preserve the existing ranking inside each field."""
    buckets = {}
    for doc in docs:
        buckets.setdefault(doc["field"], deque()).append(doc)
    active = deque(buckets.values())
    while active:
        group = active.popleft()
        yield group.popleft()
        if group:
            active.append(group)


def summary(doc):
    name = doc["full_name"]
    license_id = doc.get("license")
    return dict(full_name=name, stars=doc["stars"], forks=doc["forks"],
                description=doc.get("description") or "", field=doc["field"],
                problem=doc.get("problem", ""), solution=doc.get("description") or "",
                topics=doc["topics"][:10], language=doc.get("language"),
                license=license_id.get("spdx_id") if isinstance(license_id, dict) else license_id,
                pushed_at=doc.get("pushed_at"), url="https://github.com/"+name,
                starter=bool(doc.get("starter")), snippet="", sem_score=None, bm25_score=None, rrf=0)


class RepoRadarEngine:
    def __init__(self, verbose=True, path=OUT_FILE, semantic=True):
        self._skip_llm = False
        self.idx = BM25Index()
        self.idx.load(path)
        self.start_time = time.time()
        self.lock = threading.Lock()
        self.query_log = deque(maxlen=200)
        self.query_counter = Counter()
        self.fields = Counter(d["field"] for d in self.idx.docs)
        self.languages = Counter(d["language"] for d in self.idx.docs if d.get("language"))
        self.starter_count = sum(bool(d.get("starter")) for d in self.idx.docs)
        self.by_stars = sorted(self.idx.docs, key=lambda d: -d["stars"])
        # A useful starting task for each field, followed by other projects in star order.
        discover = sorted(self.by_stars, key=lambda d: (
            FEATURED.get(d["full_name"], len(FEATURED)), not d.get("problem")
        ))
        self.featured = list(diversify(discover))
        self.label_terms = self.idx.labels
        self.model = None
        if semantic:
            self._vectors(path.parent)
        if verbose:
            print(f"Indexed {self.idx.N} projects across {len(self.fields)} fields. "
                  f"Semantic search: {self.model is not None}", file=sys.stderr)

    def _vectors(self, directory: Path):
        vectors = directory / "vectors.npy"
        names = directory / "vector_names.jsonl"
        if not vectors.is_file() or not names.is_file():
            return
        try:
            import numpy as np
            from fastembed import TextEmbedding
            from embed import MODEL_NAME
            self.vecs = np.load(vectors, mmap_mode="r")
            with names.open(encoding="utf-8") as f:
                self.names = [json.loads(line)["full_name"] for line in f if line.strip()]
            if len(self.names) != len(self.vecs) or self.vecs.shape[1] != 384:
                raise ValueError("Rebuild vectors with python embed.py build")
            self.norms = np.linalg.norm(self.vecs, axis=1)
            self.model = TextEmbedding(MODEL_NAME)
        except Exception as exc:
            print(f"Using keyword search. Vector setup failed ({exc})", file=sys.stderr)

    @lru_cache(maxsize=128)
    def _embed(self, text):
        import numpy as np
        return np.array(next(iter(self.model.embed([text]))), dtype=np.float32)

    def _semantic(self, text, allowed):
        import numpy as np
        q = self._embed(text)
        sims = (self.vecs @ q) / (self.norms * np.linalg.norm(q) + 1e-9)
        results = []
        for idx in np.argsort(-sims):
            score = float(sims[idx])
            if score < 0.25:
                break
            doc = self.idx.docs_by_name.get(self.names[idx])
            if doc and allowed(doc):
                results.append(dict(full_name=doc["full_name"], stars=doc["stars"], score=round(score, 4)))
                if len(results) == 250:
                    break
        return results

    def search(self, query, limit=10, min_stars=None, language_override=None, sort_by="rrf",
               field=None, offset=0, updated_after=None, raw=False):
        start = time.perf_counter()
        query = query.strip()
        parsed = (dict(semantic=query, keywords=[query], filters={}, source="manual")
                  if raw else parse_query(query, use_llm=not self._skip_llm))
        filters = dict(parsed["filters"])
        if language_override:
            filters["language"] = language_override
        if min_stars is not None:
            filters["min_stars"] = min_stars
        if updated_after:
            filters["updated_after"] = updated_after
        language = (filters.get("language") or "").casefold()
        minimum = filters.get("min_stars") or 0
        after = filters.get("updated_after") or ""

        def allowed(doc):
            return (doc["stars"] >= minimum and (not field or doc["field"] == field)
                    and (not language or (doc.get("language") or "").casefold() == language)
                    and (doc.get("pushed_at") or "")[:10] >= after)

        text = parsed["semantic"]
        terms = set(concepts(" ".join(parsed["keywords"]) or text))
        if not raw:
            terms = terms - FILLER or terms
        target = re.sub(r"^https?://github\.com/", "", query.casefold()).rstrip("/").removesuffix(".git")
        alias = REPO_ALIASES.get(target)
        if alias and alias in self.idx.docs_by_name:
            target = alias
            terms = set(concepts(alias.rsplit("/", 1)[-1]))
        scores = {}
        correction = None
        # Only suggest close spellings for a single unknown token. Never silently
        # replace a known term, a filter, or part of a multi-word request.
        if len(terms) == 1:
            word = next(iter(terms))
            if 5 <= len(word) <= 40 and word not in self.idx.df:
                candidates = (term for term in self.label_terms if abs(len(term) - len(word)) <= 2
                              and term[:1] == word[:1])
                close = get_close_matches(word, candidates, n=1, cutoff=0.84)
                if close:
                    correction = close[0]
                    target = correction
                    terms = set(concepts(correction))
        if terms:
            original_scores = dict(self.idx.score_terms(sorted(terms), allowed))
            expanded_scores = {}
            matched_terms = terms
            if not raw and not correction and not alias:
                for phrase in task_queries(query):
                    intent_terms = set(concepts(phrase))
                    matches = self.idx.score_terms(sorted(intent_terms), allowed)
                    if not matches:
                        continue
                    matched_terms |= intent_terms
                    peak = matches[0][1]
                    for idx, score in matches:
                        expanded_scores[idx] = max(expanded_scores.get(idx, 0), score / peak)
            if expanded_scores:
                # Use the original wording to break ties, without letting a
                # rare incidental word outrank the recognized task.
                original_peak = max(original_scores.values(), default=1)
                lexical_scores = {
                    idx: score + 0.12 * original_scores.get(idx, 0) / original_peak
                    for idx, score in expanded_scores.items()
                }
            else:
                lexical_scores = original_scores
            terms = matched_terms
            lexical = []
            for idx, score in lexical_scores.items():
                doc = self.idx.docs[idx]
                # A small adoption prior breaks near ties, without excluding small projects.
                score *= 1 + min(5, math.log10(1 + doc["stars"])) * 0.07
                lexical.append(dict(full_name=doc["full_name"], stars=doc["stars"], score=round(score, 4)))
            lexical.sort(key=lambda item: -item["score"])
            semantic = []
            if self.model is not None and text:
                try:
                    semantic = self._semantic(text, allowed)
                except Exception as exc:
                    print(f"Semantic search unavailable ({type(exc).__name__})", file=sys.stderr)
            scores = {row["full_name"]: row for row in rrf_fuse(lexical, semantic)}
            ranked = [self.idx.docs_by_name[name] for name in scores]
            ranked.sort(key=lambda d: target not in (d["full_name"].casefold(), d["full_name"].split("/")[1].casefold()))
        elif query and not (minimum or language or after):
            ranked = []
        else:
            ranked = [doc for doc in self.featured if allowed(doc)]

        if sort_by == "stars":
            ranked.sort(key=lambda d: -d["stars"])
        elif sort_by == "updated":
            ranked.sort(key=lambda d: d.get("pushed_at") or "", reverse=True)
        elif sort_by in ("sem", "bm25") and scores:
            ranked.sort(key=lambda d: -(scores[d["full_name"]][sort_by + "_score"] or 0))

        out = []
        for doc in ranked[offset:offset+limit]:
            result = summary(doc)
            if scores:
                result.update(scores[doc["full_name"]])
                snippet = extract_snippet(doc.get("problem") or "", terms)
                snippet = snippet or extract_snippet(doc.get("readme") or "", terms)
                snippet = snippet or extract_snippet(result["description"], terms)
                if not snippet:
                    snippet = extract_snippet(result["full_name"] + " " + " ".join(doc["topics"]), terms)
                if not snippet and result["sem_score"] is not None:
                    snippet = result["description"][:160]
                result["snippet"] = highlight(snippet, terms).replace("\n", " ")
            out.append(result)

        elapsed = round((time.perf_counter()-start)*1000)
        if query and not offset:
            with self.lock:
                self.query_counter[query.casefold()] += 1
                self.query_log.append(dict(q=query, ts=datetime.now().isoformat(timespec="seconds"),
                                           limit=limit, source=parsed["source"], elapsed=elapsed))
        return dict(query=query, correction=correction, understood=dict(parsed, filters=filters), total=len(ranked),
                    results=out, elapsed_ms=elapsed)
