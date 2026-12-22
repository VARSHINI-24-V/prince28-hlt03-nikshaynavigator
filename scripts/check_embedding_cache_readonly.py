import asyncio

from sqlalchemy import func, select

from nikshaynavigator.config import get_settings
from nikshaynavigator.db.models import Chunk, EmbeddingCache
from nikshaynavigator.db.session import make_engine, make_sessionmaker


async def main():
    settings = get_settings()
    engine = make_engine(settings)

    try:
        async with make_sessionmaker(engine)() as session:
            eligible = (
                select(Chunk.sha256)
                .where(
                    Chunk.strategy == settings.chunk_strategy,
                    Chunk.kind != "parent",
                )
                .distinct()
            )

            row_count = await session.scalar(
                select(func.count())
                .select_from(Chunk)
                .where(
                    Chunk.strategy == settings.chunk_strategy,
                    Chunk.kind != "parent",
                )
            )
            unique_count = await session.scalar(
                select(func.count()).select_from(eligible.subquery())
            )

            print(f"Eligible chunk rows: {row_count}")
            print(f"Unique chunk hashes: {unique_count}")

            for model in ("gemini-embedding-001", "gemini-embedding-2"):
                cached = await session.scalar(
                    select(func.count(func.distinct(EmbeddingCache.sha256))).where(
                        EmbeddingCache.model == model,
                        EmbeddingCache.dims == settings.embed_dims,
                        EmbeddingCache.sha256.in_(eligible),
                    )
                )
                cached = cached or 0
                print(f"{model}: cached={cached}, missing={unique_count - cached}")

    finally:
        await engine.dispose()


asyncio.run(main())
