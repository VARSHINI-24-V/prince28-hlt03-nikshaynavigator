import asyncio

from sqlalchemy import func, select

from nikshaynavigator.config import get_settings
from nikshaynavigator.db.models import EmbeddingCache
from nikshaynavigator.db.session import make_engine, make_sessionmaker
from nikshaynavigator.ingest.embed import build_embedder, cache_counts


async def main():
    settings = get_settings()
    embedder = build_embedder(settings)

    if embedder is None:
        print("ERROR: Embedding API key is not configured.")
        return

    engine = make_engine(settings)
    Session = make_sessionmaker(engine)

    try:
        async with Session() as session:
            print(f"Model: {embedder.model}")
            print(f"Dimensions: {embedder.dims}")

            counts = await cache_counts(
                session,
                embedder,
                strategy="structure",
            )

            print("\nEmbedding cache status:")
            for key, value in counts.items():
                print(f"{key}: {value}")

            stmt = select(
                EmbeddingCache.model,
                EmbeddingCache.dims,
                func.count(EmbeddingCache.sha256),
            ).group_by(
                EmbeddingCache.model,
                EmbeddingCache.dims,
            )

            rows = (await session.execute(stmt)).all()

            print("\nExisting cache entries:")
            for model, dims, count in rows:
                print(f"Model: {model} | Dimensions: {dims} | Count: {count}")

    finally:
        await engine.dispose()

    if hasattr(embedder, "aclose"):
        await embedder.aclose()


if __name__ == "__main__":
    asyncio.run(main())
