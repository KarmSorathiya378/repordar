"""RepoRadar — Query Understanding (Phase 3)
Uses Groq's free LLM to parse plain-English queries into a structured search:
    semantic query    (for the embedding layer)
    keywords          (for BM25)
    filters           (language, min-stars, recency) — applied after ranking

Usage:
    env -u PYTHONPATH .venv/Scripts/python.exe query_understand.py "a pdf invoice parser for gst in python"
    or imported by search.py for the unified pipeline
"""

import json
import os
import re
import sys
from datetime import date

from functools import lru_cache

# Model selection: fast + strong on free tier
MODEL = "llama-3.3-70b-versatile"

SYSTEM_PROMPT = """You are the query-understanding engine for RepoRadar, a semantic GitHub repo search.
Your ONLY job: turn the user's plain-English request into a strict JSON object.

TODAY'S DATE IS {today}. Use it to interpret recency ("this year" → {year}-01-01, "last month" → the date 30 days ago, etc.).

Return EXACTLY this shape, no commentary, no markdown fences:
{
  "semantic": "short noun phrase for embedding search",
  "keywords": ["3-8 important search terms"],
  "filters": {
    "language": null or "python",
    "min_stars": 0,
    "updated_after": null or "YYYY-MM-DD"
  }
}

Rules:
- semantic: the core intent in 3-8 words, WITHOUT filters or filler. The thing they want to find.
- keywords: distinctive terms that MUST appear (names, tech, formats). Skip generic words (a, the, find, best, tool, app).
- filters.language: only set to a real programming language if explicitly stated (python, rust, go, typescript, c++, java, javascript). Else null.
- filters.min_stars: integer threshold ONLY if they ask for popularity ("popular", "well-known", "150+ stars", "most starred"). Else 0 (no floor) so long-tail repos surface.
- filters.updated_after: only if they mention recency ("last year", "recent", "updated 2025"). Else null.
- Never invent facts. Only put info present in the query.
""" 

_EXAMPLE = """Example — user says: "find me a popular pdf invoice parser for gst, built in python, updated this year"
Response:
{"semantic": "pdf invoice parser for gst", "keywords": ["pdf", "invoice", "parser", "gst"], "filters": {"language": "python", "min_stars": 500, "updated_after": "2025-01-01"}}"""

_LANG_ALIASES = {
    "python": "python", "py": "python",
    "rust": "rust", "rs": "rust",
    "javascript": "javascript", "js": "javascript", "nodejs": "javascript",
    "typescript": "typescript", "ts": "typescript",
    "golang": "go", "go": "go",
    "java": "java", "c++": "c++", "cpp": "c++", "c": "c",
    "ruby": "ruby", "php": "php", "c#": "c#", "csharp": "c#", ".net": "c#",
    "swift": "swift", "kotlin": "kotlin", "scala": "scala", "shell": "shell", "bash": "bash",
}

def parse_query(query: str, use_llm: bool = True) -> dict:
    """Cache only successful remote parses. Short queries and repository URLs stay local."""
    if use_llm and os.getenv("GROQ_API_KEY") and "/" not in query and len(query.split()) > 2:
        try:
            return _cached(query, date.today())
        except Exception as exc:
            print(f"Query parser unavailable ({type(exc).__name__}), using local rules", file=sys.stderr)
    return _local_parse(query)


@lru_cache(maxsize=256)
def _cached(query, today):
    parsed = _llm_parse(query)
    if not isinstance(parsed["semantic"], str) or not isinstance(parsed["keywords"], list):
        raise ValueError("Malformed parser response")
    if not all(isinstance(word, str) for word in parsed["keywords"]):
        raise ValueError("Malformed keywords")
    filters = parsed["filters"]
    if filters["language"] and not isinstance(filters["language"], str):
        raise ValueError("Malformed language")
    if filters["updated_after"]:
        date.fromisoformat(filters["updated_after"])
    return parsed


def _llm_parse(query: str) -> dict:
    if not os.environ.get("GROQ_API_KEY"):
        raise RuntimeError("GROQ_API_KEY not set")
    from groq import Groq
    client = Groq(api_key=os.environ["GROQ_API_KEY"], timeout=4, max_retries=0)
    today = date.today()
    system = SYSTEM_PROMPT.replace("{today}", today.isoformat()).replace("{year}", str(today.year)) + "\n" + _EXAMPLE
    resp = client.chat.completions.create(
        model=MODEL,
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": query},
        ],
        temperature=0,
        max_tokens=200,
    )
    raw = resp.choices[0].message.content.strip()
    # strip any accidental markdown fences
    raw = raw.strip("`")
    if raw.startswith("json"):
        raw = raw[4:].strip()
    data = json.loads(raw)
    return {
        "semantic": data.get("semantic", query),
        "keywords": data.get("keywords", [query]),
        "filters": {
            "language": data.get("filters", {}).get("language"),
            "min_stars": int(data.get("filters", {}).get("min_stars", 0) or 0),
            "updated_after": data.get("filters", {}).get("updated_after"),
        },
        "source": "llm",
    }


def _local_parse(query: str) -> dict:
    from datetime import timedelta
    low = query.casefold().strip()
    language, stars, after = None, 0, None
    low = re.sub(r"^https?://github\.com/", "", low).strip("/").removesuffix(".git")
    if not re.fullmatch(r"[\w.-]+/[\w.-]+", low):
        aliases = "|".join(re.escape(name) for name in sorted(_LANG_ALIASES, key=len, reverse=True))
        for lang in re.finditer(r"(?<![\w./-])(?:language:)?(" + aliases + r")(?![\w./+#-])", low):
            if lang[0] == "go" and low != "go":
                # Require a language cue when "go" could be a verb.
                prefix, suffix = low[:lang.start()], low[lang.end():]
                if not (re.search(r"\b(?:in|using|with)\s+$", prefix)
                        or re.match(r"\s+(?:package|library|sdk|framework|module|code)\b", suffix)):
                    continue
            language = _LANG_ALIASES[lang[1]]
            low = low[:lang.start()] + " " + low[lang.end():]
            break
        match = re.search(r"\bstars:>=?(\d+)|\b(\d+)\+?\s*stars?\b|\b(popular|most starred|well-known)\b", low)
        if match:
            stars = int(match[1] or match[2] or 500)
            if match[0].startswith("stars:>") and "=" not in match[0]:
                stars += 1
            low = low.replace(match[0], " ")
        recent = re.search(r"\b(?:(?:updated |pushed:>?)(20\d\d(?:-\d\d-\d\d)?)|(this year|last year|last month|recently|recent))\b", low)
        if recent:
            term = recent[1] or recent[2]
            if term == "this year":
                after = f"{date.today().year}-01-01"
            elif term.isdigit() or term.startswith("20"):
                after = term if "-" in term else term + "-01-01"
            else:
                days = {"last month": 30, "last year": 365}.get(term, 180)
                after = (date.today() - timedelta(days=days)).isoformat()
            low = low.replace(recent[0], " ")
        low = re.sub(r"\b(find|the|a|an|me|for|is|that|please|and|with|best|in|made|built|using|written|want|need|to|repository|repositories|repo|repos|i)\b", " ", low)
    semantic = " ".join(low.split())
    return {"semantic": semantic, "keywords": semantic.split(),
            "filters": {"language": language, "min_stars": stars, "updated_after": after},
            "source": "rules"}


def main():
    import sys
    q = " ".join(sys.argv[1:])
    if not q:
        print("Usage: python query_understand.py 'your query'")
        sys.exit(1)
    result = parse_query(q)
    print(f"📝 Parsed: \"{q}\"")
    print(json.dumps(result, indent=2, ensure_ascii=False))
    print(f"→ source: {result['source']}")


if __name__ == "__main__":
    main()
