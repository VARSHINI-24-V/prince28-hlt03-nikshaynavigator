import argparse
import asyncio
import sys

from nikshaynavigator.config import get_settings
from nikshaynavigator.db.session import make_engine, make_sessionmaker
from nikshaynavigator.ingest.embed import (
    TokenPace,
    build_embedder,
    cache_counts,
    embed_chunks,
)
from nikshaynavigator.ingest.project_pool import EmbeddingProjectPool
from nikshaynavigator.retrieval.vector import clear_embeddings, index_embeddings


async def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--model", default=None)
    parser.add_argument("--dims", type=int, default=None)
    parser.add_argument("--strategy", default=None)
    parser.add_argument("--reindex", action="store_true")
    args = parser.parse_args()

    settings = get_settings()

    pool = EmbeddingProjectPool(settings)
    project = pool.get_active_project()

    # Token pacing is updated whenever the active project changes.
    pace = TokenPace(project.tpm)

    # These callbacks use the embedder's CURRENT project ID,
    # not the project selected when the script started.
    async def before_embed():
        await pool.wait_until_available(embedder.project_id)

    async def switch_to_next_project():
        current_project_id = embedder.project_id

        pool.mark_quota_exhausted(current_project_id)

        next_project = pool.get_next_available_project()

        pace.set_limit(next_project.tpm)

        print(
            f"\nQuota exhausted for Project {current_project_id}. "
            f"Switching to Project {next_project.project_id}.",
            flush=True,
        )
        print(
            f"New RPM limit: {next_project.rpm} | New TPM limit: {next_project.tpm}",
            flush=True,
        )

        return next_project

    embedder = build_embedder(
        settings,
        model=args.model,
        dims=args.dims,
        project=project,
        on_rate_limit=lambda delay: pool.record_rate_limit(
            embedder.project_id,
            delay,
        ),
        before_embed=before_embed,
        on_quota_exhausted=switch_to_next_project,
    )

    if embedder is None:
        print("ERROR: Embedding provider could not be initialized.")
        return 1

    engine = make_engine(settings)

    try:
        async with make_sessionmaker(engine)() as session:
            strategy = args.strategy or settings.chunk_strategy
            if args.reindex:
                cleared = await clear_embeddings(session)
                print(f"Cleared {cleared} existing chunk vectors.")

            before = await cache_counts(
                session,
                embedder,
                strategy,
            )

            print(f"Initial embedding project: {project.project_id}")
            print(f"RPM limit: {project.rpm}")
            print(f"TPM limit: {project.tpm}")
            print(f"Model: {embedder.model} | Dimensions: {embedder.dims}")
            print(f"Total texts: {before['texts']}")
            print(f"Cached: {before['cached']} | Missing: {before['missing']}")

            result = await embed_chunks(
                session,
                embedder,
                strategy,
                batch=settings.embed_batch,
                pace=pace,
                limit=args.limit,
                progress=lambda done, total: print(
                    f"Progress: {done}/{total}",
                    flush=True,
                ),
            )

            indexed = await index_embeddings(
                session,
                embedder.model,
                embedder.dims,
                strategy,
            )
            print(f"Indexed: {indexed} chunk(s) now have vectors in chunks.embedding.")

            after = await cache_counts(
                session,
                embedder,
                strategy,
            )

            print(f"Embedded: {result['embedded']}")
            print(f"Tokens estimated: {result['tokens']}")
            print(f"Batches: {result['batches']}")
            print(f"Cache after run: {after}")

            print("\nFinal project pool status:")
            print(pool.status())

    finally:
        if hasattr(embedder, "aclose"):
            await embedder.aclose()

        await engine.dispose()

    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
