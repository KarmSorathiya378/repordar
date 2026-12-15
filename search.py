"""Search using the same index, ranking, and filters as the web app."""
import argparse
from server import RepoRadarEngine
from engine import rrf_fuse as rrf_fuse  # public compatibility export


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("query", nargs="+")
    parser.add_argument("--limit", type=int, default=10)
    parser.add_argument("--min-stars", type=int)
    parser.add_argument("--raw", action="store_true", help="Skip query understanding")
    parser.add_argument("--field")
    parser.add_argument("--language")
    parser.add_argument("--no-llm", action="store_true")
    args = parser.parse_args()
    engine = RepoRadarEngine()
    engine._skip_llm = args.no_llm
    res = engine.search(" ".join(args.query), args.limit, args.min_stars, args.language,
                        field=args.field, raw=args.raw)
    print(f"{res['total']} matches in {res['elapsed_ms']} ms · {res['understood']}")
    for i, row in enumerate(res["results"], 1):
        print(f"{i}. {row['full_name']} ({row['stars']} stars, "
              f"keyword {row['bm25_score']}, semantic {row['sem_score']})")
        print(row["snippet"] or row["description"])


if __name__ == "__main__":
    main()
