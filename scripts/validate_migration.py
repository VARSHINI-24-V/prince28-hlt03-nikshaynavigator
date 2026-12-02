import json
from pathlib import Path

base = Path("backups/2026-12-02")


def load(name):
    with (base / name).open(encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


prod = load("production_chunks.jsonl")
day11 = load("day11_chunks.jsonl")
cache = load("day11_embedding_cache.jsonl")

ids = {r["id"] for r in day11}
duplicate_ids = len(ids) != len(day11)

missing_parents = [
    r["id"] for r in day11 if r["parent_id"] is not None and r["parent_id"] not in ids
]

prod_docs = {r["document_id"] for r in prod}
day11_docs = {r["document_id"] for r in day11}

bad_vectors = [r["sha256"] for r in cache if len(r["vector"]) != 768]

print("PRODUCTION CHUNKS:", len(prod))
print("DAY11 CHUNKS:", len(day11))
print("UNIQUE DAY11 IDS:", len(ids))
print("DUPLICATE IDS:", duplicate_ids)
print("MISSING PARENT REFERENCES:", len(missing_parents))
print("PRODUCTION DOCUMENT IDS:", len(prod_docs))
print("DAY11 DOCUMENT IDS:", len(day11_docs))
print("DOCUMENT ID SETS MATCH:", prod_docs == day11_docs)
print("DAY11 CACHE ROWS:", len(cache))
print("INVALID VECTOR DIMENSIONS:", len(bad_vectors))

passed = (
    len(day11) == 8704
    and len(ids) == 8704
    and not duplicate_ids
    and not missing_parents
    and prod_docs == day11_docs
    and len(cache) == 978
    and not bad_vectors
)

print("\nPREFLIGHT:", "PASS" if passed else "FAIL")
if missing_parents[:10]:
    print("Example missing parent IDs:", missing_parents[:10])
