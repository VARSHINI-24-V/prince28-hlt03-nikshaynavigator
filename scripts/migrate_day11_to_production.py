import argparse
import asyncio
import json
from datetime import datetime
from pathlib import Path

import asyncpg
from dotenv import dotenv_values

BASE = Path("backups/2026-12-02")

CHUNK_COLUMNS = [
    "id",
    "document_id",
    "parent_id",
    "strategy",
    "ordinal",
    "kind",
    "page_no",
    "page_end",
    "headings",
    "metadata",
    "tokens",
    "sha256",
    "text",
]

CACHE_COLUMNS = ["sha256", "model", "dims", "vector", "created_at"]


def load_jsonl(name):
    with (BASE / name).open(encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def jsonb_value(value):
    return json.dumps(json.loads(value) if isinstance(value, str) else value)


def parse_datetime(value):
    return datetime.fromisoformat(value) if isinstance(value, str) else value


async def main(apply):
    env = dotenv_values(".env")
    prod_url = env.get("DATABASE_URL")

    if not prod_url:
        raise RuntimeError("DATABASE_URL missing from .env")

    chunks = load_jsonl("day11_chunks.jsonl")
    cache = load_jsonl("day11_embedding_cache.jsonl")

    ids = {r["id"] for r in chunks}
    if len(ids) != len(chunks):
        raise RuntimeError("Duplicate Day 11 chunk IDs")

    if any(r["parent_id"] is not None and r["parent_id"] not in ids for r in chunks):
        raise RuntimeError("Missing parent reference in Day 11 backup")

    if len(chunks) != 8704 or len(cache) != 978:
        raise RuntimeError("Unexpected backup row counts")

    if any(len(r["vector"]) != 768 for r in cache):
        raise RuntimeError("Invalid embedding vector dimensions")

    cache_keys = {(r["sha256"], r["model"], r["dims"]) for r in cache}
    if len(cache_keys) != len(cache):
        raise RuntimeError("Duplicate embedding cache keys")

    conn = await asyncpg.connect(prod_url)
    try:
        document_ids = {r["document_id"] for r in chunks}
        existing_docs = set(await conn.fetch("SELECT id FROM public.documents"))
        existing_doc_ids = {r["id"] for r in existing_docs}

        missing_docs = document_ids - existing_doc_ids
        if missing_docs:
            raise RuntimeError(
                f"Production is missing document IDs: {sorted(missing_docs)}"
            )

        current_chunks = await conn.fetchval("SELECT COUNT(*) FROM public.chunks")
        current_cache = await conn.fetchval(
            "SELECT COUNT(*) FROM public.embedding_cache"
        )

        print("PRODUCTION CURRENT CHUNKS:", current_chunks)
        print("PRODUCTION CURRENT CACHE:", current_cache)
        print("DAY11 CHUNKS TO IMPORT:", len(chunks))
        print("DAY11 CACHE ROWS TO IMPORT:", len(cache))
        print("DAY11 DOCUMENT IDS:", len(document_ids))
        print("MISSING DOCUMENT IDS:", len(missing_docs))

        if not apply:
            print("\nDRY RUN: PASS — no database records changed.")
            return

        async with conn.transaction():
            await conn.execute("LOCK TABLE public.chunks IN ACCESS EXCLUSIVE MODE")
            await conn.execute(
                "LOCK TABLE public.embedding_cache IN ACCESS EXCLUSIVE MODE"
            )

            # Remove old production chunk set.
            await conn.execute("DELETE FROM public.chunks")

            # Insert all chunks first without parent references.
            chunk_sql = """
                INSERT INTO public.chunks (
                    id, document_id, parent_id, strategy, ordinal,
                    kind, page_no, page_end, headings, metadata,
                    tokens, sha256, text
                ) VALUES (
                    $1,$2,NULL,$3,$4,$5,$6,$7,$8::jsonb,$9::jsonb,
                    $10,$11,$12
                )
            """

            await conn.executemany(
                chunk_sql,
                [
                    (
                        r["id"],
                        r["document_id"],
                        r["strategy"],
                        r["ordinal"],
                        r["kind"],
                        r["page_no"],
                        r["page_end"],
                        jsonb_value(r["headings"]),
                        jsonb_value(r["metadata"]),
                        r["tokens"],
                        r["sha256"],
                        r["text"],
                    )
                    for r in chunks
                ],
            )

            # Restore parent links only after every chunk exists.
            parent_rows = [
                (r["parent_id"], r["id"]) for r in chunks if r["parent_id"] is not None
            ]
            if parent_rows:
                await conn.executemany(
                    "UPDATE public.chunks SET parent_id=$1 WHERE id=$2",
                    parent_rows,
                )

            # Replace the test cache row with Day 11's cache.
            await conn.execute("DELETE FROM public.embedding_cache")

            await conn.executemany(
                """
                INSERT INTO public.embedding_cache
                    (sha256, model, dims, vector, created_at)
                VALUES ($1,$2,$3,$4,$5)
                """,
                [
                    (
                        r["sha256"],
                        r["model"],
                        r["dims"],
                        r["vector"],
                        parse_datetime(r["created_at"]),
                    )
                    for r in cache
                ],
            )

            # Reset the sequence so future inserts use IDs above the imported range.
            await conn.execute("""
                SELECT setval(
                    'public.chunks_id_seq',
                    (SELECT MAX(id) FROM public.chunks),
                    true
                )
            """)

            final_chunks = await conn.fetchval("SELECT COUNT(*) FROM public.chunks")
            final_cache = await conn.fetchval(
                "SELECT COUNT(*) FROM public.embedding_cache"
            )
            orphan_parents = await conn.fetchval("""
                SELECT COUNT(*)
                FROM public.chunks c
                LEFT JOIN public.chunks p ON p.id = c.parent_id
                WHERE c.parent_id IS NOT NULL AND p.id IS NULL
            """)

            if final_chunks != 8704 or final_cache != 978 or orphan_parents != 0:
                raise RuntimeError(
                    f"Post-migration verification failed: chunks={final_chunks}, "
                    f"cache={final_cache}, orphan_parents={orphan_parents}"
                )

        print("\nMIGRATION COMMITTED")
        print("PRODUCTION CHUNKS:", final_chunks)
        print("PRODUCTION CACHE:", final_cache)
        print("ORPHAN PARENT REFERENCES:", orphan_parents)
        print(
            "NEXT CHUNK ID:",
            await conn.fetchval("SELECT nextval('public.chunks_id_seq')"),
        )

    finally:
        await conn.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    asyncio.run(main(args.apply))
