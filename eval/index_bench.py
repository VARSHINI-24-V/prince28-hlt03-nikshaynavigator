"""Benchmark exact PostgreSQL search against pgvector HNSW."""

import argparse
import hashlib
import json
import sys
from pathlib import Path
from time import perf_counter
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from nikshaynavigator.config import get_settings
from nikshaynavigator.db.session import make_engine, make_sessionmaker
from nikshaynavigator.retrieval.evalset import (
    first_hit,
    load_cases,
    multi_document_recall_at_k,
    summarise,
)

DEFAULT_MODEL = "gemini-embedding-001"
DEFAULT_DIMS = 768
DEFAULT_STRATEGY = "structure"
DEFAULT_K = 10
DEFAULT_EF_SEARCH = [10, 40, 200]


def question_key(question: str, model: str, dims: int) -> str:
    """Build a stable cache key for one query and embedding configuration."""
    payload = f"{model}:{dims}:{question}".encode()
    return hashlib.sha256(payload).hexdigest()


def load_query_cache(path: Path) -> dict[str, list[float]]:
    """Load previously generated query vectors without calling an API."""
    if not path.exists():
        return {}

    cache = {}

    for line_number, line in enumerate(
        path.read_text(encoding="utf-8-sig").splitlines(),
        start=1,
    ):
        if not line.strip():
            continue

        try:
            item = json.loads(line)
            key = item["key"]
            vector = item["vector"]

            if not isinstance(vector, list) or not vector:
                raise ValueError("vector must be a non-empty list")

            cache[key] = [float(value) for value in vector]
        except (KeyError, TypeError, ValueError, json.JSONDecodeError) as error:
            raise ValueError(
                f"Invalid query cache entry at {path}:{line_number}"
            ) from error

    return cache


def save_query_cache(path: Path, cache: dict[str, list[float]]) -> None:
    """Persist query vectors separately from the corpus embedding cache."""
    path.parent.mkdir(parents=True, exist_ok=True)

    content = "".join(
        json.dumps({"key": key, "vector": vector}) + "\n"
        for key, vector in sorted(cache.items())
    )

    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(content, encoding="utf-8")
    temporary.replace(path)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Compare exact vector search with pgvector HNSW."
    )
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--dims", type=int, default=DEFAULT_DIMS)
    parser.add_argument("--strategy", default=DEFAULT_STRATEGY)
    parser.add_argument("--k", type=int, default=DEFAULT_K)
    parser.add_argument(
        "--ef-search",
        type=int,
        nargs="+",
        default=DEFAULT_EF_SEARCH,
        help="HNSW ef_search values (default: 10 40 200).",
    )
    parser.add_argument(
        "--query-cache",
        type=Path,
        help="Path for cached query embeddings.",
    )
    parser.add_argument(
        "--embed-missing",
        action="store_true",
        help="Explicitly allow the embedding API to generate missing query vectors.",
    )
    parser.add_argument(
        "--notes",
        type=Path,
        default=ROOT / "NOTES.md",
    )
    args = parser.parse_args()
    if args.query_cache is None:
        args.query_cache = (
            ROOT / "eval" / "cache" / "index_queries_gemini-embedding-001_768.jsonl"
        )
    return args


async def prepare_query_vectors(
    args: argparse.Namespace,
    questions: list[str],
    cache: dict[str, list[float]],
) -> dict[str, list[float]]:
    """Load cached vectors and explicitly generate any missing query vectors."""
    keys = {
        question: question_key(question, args.model, args.dims)
        for question in questions
    }
    missing = [question for question in questions if keys[question] not in cache]

    if missing and not args.embed_missing:
        raise RuntimeError(
            f"{len(missing)} query vector(s) are missing. "
            "Run with --embed-missing only when API quota is available."
        )

    if not missing:
        print(f"Loaded all {len(questions)} query vectors from cache.")
        return cache

    from nikshaynavigator.ingest.embed import EmbeddingError, build_embedder
    from nikshaynavigator.ingest.project_pool import EmbeddingProjectPool

    settings = get_settings()
    pool = EmbeddingProjectPool(settings)
    project = pool.get_active_project()

    async def before_embed():
        await pool.wait_until_available(embedder.project_id)

    async def switch_to_next_project():
        current = embedder.project_id
        pool.mark_quota_exhausted(current)
        next_project = pool.get_next_available_project()
        print(
            f"Project {current} quota exhausted; switching to "
            f"Project {next_project.project_id}.",
            flush=True,
        )
        return next_project

    embedder = build_embedder(
        settings,
        model=args.model,
        dims=args.dims,
        project=project,
        on_rate_limit=lambda delay: pool.record_rate_limit(embedder.project_id, delay),
        before_embed=before_embed,
        on_quota_exhausted=switch_to_next_project,
    )

    if embedder is None:
        raise EmbeddingError("Embedding provider could not be initialized.")

    try:
        for question in missing:
            vectors = await embedder.embed([question], query=True)

            if len(vectors) != 1 or len(vectors[0]) != args.dims:
                raise ValueError(f"Expected one {args.dims}-dimensional query vector.")

            cache[keys[question]] = vectors[0]
            save_query_cache(args.query_cache, cache)
            print(f"Cached query vector {len(cache)}/{len(questions)}.")
    finally:
        await embedder.aclose()

    return cache


from sqlalchemy import select, text

from nikshaynavigator.db.models import Chunk, Document
from nikshaynavigator.retrieval.vector import to_hit


async def run_search(
    session,
    query_vector: list[float],
    *,
    strategy: str,
    k: int,
    ef_search: int | None = None,
) -> tuple[list[dict[str, Any]], float]:
    """Run exact or HNSW vector search and return rows plus elapsed milliseconds."""
    async with session.begin():
        if ef_search is None:
            await session.execute(text("SET LOCAL enable_indexscan = off"))
            await session.execute(text("SET LOCAL enable_bitmapscan = off"))
            await session.execute(text("SET LOCAL enable_seqscan = on"))
        else:
            await session.execute(text(f"SET LOCAL hnsw.ef_search = {int(ef_search)}"))
            await session.execute(text("SET LOCAL enable_seqscan = off"))

        distance = Chunk.embedding.cosine_distance(query_vector)
        stmt = (
            select(
                Chunk, Document.title, Document.source_url, distance.label("distance")
            )
            .join(Document, Document.id == Chunk.document_id)
            .where(
                Chunk.embedding.is_not(None),
                Chunk.strategy == strategy,
                Chunk.kind != "parent",
            )
            .order_by(distance)
            .limit(k)
        )

        started = perf_counter()
        rows = await session.execute(stmt)
        hits = [
            to_hit(chunk, title, url, 1.0 - float(dist)).row()
            for chunk, title, url, dist in rows
        ]
        elapsed_ms = (perf_counter() - started) * 1000

    return hits, elapsed_ms


async def explain_search(
    session,
    query_vector: list[float],
    *,
    strategy: str,
    k: int,
    ef_search: int | None = None,
) -> list[str]:
    """Return PostgreSQL's execution plan for a vector search."""
    vector_literal = "[" + ",".join(str(float(value)) for value in query_vector) + "]"

    async with session.begin():
        if ef_search is None:
            await session.execute(text("SET LOCAL enable_indexscan = off"))
            await session.execute(text("SET LOCAL enable_bitmapscan = off"))
            await session.execute(text("SET LOCAL enable_seqscan = on"))
        else:
            await session.execute(text(f"SET LOCAL hnsw.ef_search = {int(ef_search)}"))
            await session.execute(text("SET LOCAL enable_seqscan = off"))

        statement = text(
            """
            EXPLAIN (ANALYZE, BUFFERS, FORMAT TEXT)
            SELECT c.id
            FROM chunks AS c
            JOIN documents AS d ON d.id = c.document_id
            WHERE c.embedding IS NOT NULL
              AND c.strategy = :strategy
              AND c.kind <> 'parent'
            ORDER BY c.embedding <=> CAST(:query_vector AS vector)
            LIMIT :k
            """
        )
        result = await session.execute(
            statement,
            {
                "strategy": strategy,
                "query_vector": vector_literal,
                "k": k,
            },
        )
        return [row[0] for row in result]


def calculate_metrics(
    cases,
    exact_results: list[list[dict[str, Any]]],
    ann_results: list[list[dict[str, Any]]],
    exact_times: list[float],
    ann_times: list[float],
    k: int,
) -> dict[str, float]:
    """Calculate ANN fidelity and guideline evidence retrieval metrics."""
    answerable = [index for index, case in enumerate(cases) if case.answerable]

    ranks = [first_hit(cases[index], ann_results[index]) for index in answerable]

    ranking = summarise(ranks, k=k)

    expected_targets = [
        multi_document_recall_at_k(cases[index], ann_results[index], k=k)
        for index in answerable
    ]

    recalls = []
    for exact, ann in zip(exact_results, ann_results, strict=True):
        exact_ids = {item["chunk_id"] for item in exact}
        ann_ids = {item["chunk_id"] for item in ann}
        recalls.append(len(exact_ids & ann_ids) / len(exact_ids) if exact_ids else 0.0)

    return {
        "ann_recall": sum(recalls) / len(recalls) if recalls else 0.0,
        "hit": ranking["hit"],
        "mrr": ranking["mrr"],
        "evidence_recall": (
            sum(expected_targets) / len(expected_targets) if expected_targets else 0.0
        ),
        "exact_median_ms": sorted(exact_times)[len(exact_times) // 2],
        "ann_median_ms": sorted(ann_times)[len(ann_times) // 2],
    }


def format_benchmark_notes(
    results: dict[int, dict[str, float]],
    corpus_count: int,
    model: str,
    dims: int,
    strategy: str,
) -> str:
    """Format benchmark results for the Day 13 NOTES section."""
    lines = [
        "## Day 13 · Exact Search vs HNSW",
        "",
        f"- Embedding model: `{model}` ({dims} dimensions)",
        f"- Chunk strategy: `{strategy}`",
        f"- Indexed corpus rows: {corpus_count:,}",
        "- Corpus status: partial; results apply only to currently indexed vectors.",
        "- ANN Recall@10 compares HNSW results against exact nearest neighbours.",
        "- Evidence Recall@10 measures expected document/page retrieval.",
        "",
        "| ef_search | ANN Recall@10 | Hit@10 | MRR | Evidence Recall@10 | Exact median ms | HNSW median ms |",
        "|---:|---:|---:|---:|---:|---:|---:|",
    ]

    for ef_search, metrics in sorted(results.items()):
        lines.append(
            f"| {ef_search} "
            f"| {metrics['ann_recall']:.1%} "
            f"| {metrics['hit']:.1%} "
            f"| {metrics['mrr']:.3f} "
            f"| {metrics['evidence_recall']:.1%} "
            f"| {metrics['exact_median_ms']:.2f} "
            f"| {metrics['ann_median_ms']:.2f} |"
        )

    return "\n".join(lines)


def update_notes(path: Path, content: str) -> None:
    """Update only the Day 13 benchmark block in NOTES.md."""
    start_marker = "<!-- day13-index-benchmark:start -->"
    end_marker = "<!-- day13-index-benchmark:end -->"

    existing = path.read_text(encoding="utf-8") if path.exists() else ""

    if start_marker in existing and end_marker in existing:
        before, remainder = existing.split(start_marker, 1)
        _, after = remainder.split(end_marker, 1)
        updated = before + start_marker + "\n" + content + "\n" + end_marker + after
    else:
        updated = (
            existing.rstrip()
            + "\n\n"
            + start_marker
            + "\n"
            + content
            + "\n"
            + end_marker
            + "\n"
        )

    path.write_text(updated, encoding="utf-8")


async def benchmark() -> int:
    """Execute exact and HNSW benchmarks against the configured database."""
    from sqlalchemy import func, select

    args = parse_args()

    if args.k < 1 or args.dims < 1:
        raise ValueError("--k and --dims must be positive.")
    if any(value < 1 for value in args.ef_search):
        raise ValueError("Every --ef-search value must be positive.")

    cases = load_cases(ROOT / "eval" / "retrieval_set.jsonl")
    if not cases:
        raise RuntimeError("No evaluation questions found.")

    questions = [case.q for case in cases]
    cache = load_query_cache(args.query_cache)
    cache = await prepare_query_vectors(args, questions, cache)

    vectors = [
        cache[question_key(question, args.model, args.dims)] for question in questions
    ]

    if any(len(vector) != args.dims for vector in vectors):
        raise ValueError("A cached query vector has incorrect dimensions.")

    settings = get_settings()
    engine = make_engine(settings)
    session_factory = make_sessionmaker(engine)

    try:
        async with session_factory() as session:
            corpus_count = await session.scalar(
                select(func.count(Chunk.id)).where(
                    Chunk.embedding.is_not(None),
                    Chunk.strategy == args.strategy,
                    Chunk.kind != "parent",
                )
            )

        if not corpus_count:
            raise RuntimeError(
                f"No indexed vectors found for strategy '{args.strategy}'."
            )

        print(f"Indexed corpus rows: {corpus_count}")
        print(f"Evaluation questions: {len(cases)}")

        exact_results = []
        exact_times = []

        for vector in vectors:
            async with session_factory() as session:
                hits, elapsed = await run_search(
                    session,
                    vector,
                    strategy=args.strategy,
                    k=args.k,
                )
            exact_results.append(hits)
            exact_times.append(elapsed)

        results = {}
        plans = {}

        for ef in args.ef_search:
            ann_results = []
            ann_times = []

            for vector in vectors:
                async with session_factory() as session:
                    hits, elapsed = await run_search(
                        session,
                        vector,
                        strategy=args.strategy,
                        k=args.k,
                        ef_search=ef,
                    )
                ann_results.append(hits)
                ann_times.append(elapsed)

            results[ef] = calculate_metrics(
                cases,
                exact_results,
                ann_results,
                exact_times,
                ann_times,
                args.k,
            )

            async with session_factory() as session:
                plans[ef] = await explain_search(
                    session,
                    vectors[0],
                    strategy=args.strategy,
                    k=args.k,
                    ef_search=ef,
                )

        async with session_factory() as session:
            exact_plan = await explain_search(
                session,
                vectors[0],
                strategy=args.strategy,
                k=args.k,
            )

        print("\nEXACT SEARCH PLAN:")
        print("\n".join(exact_plan))

        for ef, plan in plans.items():
            print(f"\nHNSW PLAN — ef_search={ef}:")
            print("\n".join(plan))

        index_name = "ix_chunks_embedding_hnsw"
        index_verified = {
            ef: any(index_name in line for line in plan) for ef, plan in plans.items()
        }

        for ef, used in index_verified.items():
            print(f"ef_search={ef}: HNSW index used = {used}")

        report = format_benchmark_notes(
            results,
            corpus_count,
            args.model,
            args.dims,
            args.strategy,
        )

        report += "\n\n### HNSW index verification\n\n"
        for ef, used in index_verified.items():
            report += f"- ef_search={ef}: HNSW index used: **{used}**\n"

        report += "\n### Execution plans\n\n**Exact search**\n\n```text\n"
        report += "\n".join(exact_plan)
        report += "\n```\n"

        for ef, plan in plans.items():
            report += f"\n**HNSW ef_search={ef}**\n\n```text\n"
            report += "\n".join(plan)
            report += "\n```\n"

        update_notes(args.notes, report)

        print("\nBENCHMARK RESULTS")
        print(report)
        print(f"\nUpdated: {args.notes}")

        if not all(index_verified.values()):
            print(
                "\nWARNING: PostgreSQL did not use the HNSW index "
                "for every configuration."
            )

        return 0

    finally:
        await engine.dispose()


if __name__ == "__main__":
    import asyncio

    raise SystemExit(asyncio.run(benchmark()))
