"""Compile the hosted keyword index once, outside the request path."""
import gzip
import json

from search_core import BM25Index, SNAPSHOT


def build():
    index = BM25Index()
    index.load(SNAPSHOT)
    if not index.N:
        raise ValueError("Empty hosted catalog")
    destination = SNAPSHOT.with_name("catalog-index.json.gz")
    temporary = destination.with_suffix(".tmp")
    with gzip.open(temporary, "wt", encoding="utf-8", compresslevel=3) as stream:
        json.dump([index.docs, index.doc_len, index.postings, index.labels], stream,
                  ensure_ascii=False, separators=(",", ":"))
    temporary.replace(destination)
    print(f"Compiled {index.N:,} projects into {destination.name}")


if __name__ == "__main__":
    build()
