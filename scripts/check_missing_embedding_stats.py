import argparse
import asyncio

from sqlalchemy import func, select

from nikshaynavigator.config import get_settings
from nikshaynavigator.db.models import Chunk, EmbeddingCache
from nikshaynavigator.db.session import make_engine, make_sessionmaker


async def main(model: str, dims: int):
    settings = get_settings()
    engine = make_engine(settings)

    try:
        async with make_sessionmaker(engine)() as session:
            cached = select(EmbeddingCache.sha256).where(
                EmbeddingCache.model == model,
                EmbeddingCache.dims == dims,
            )

            stmt = select(
                func.count(Chunk.id),
                func.count(func.distinct(Chunk.sha256)),
                func.avg(Chunk.tokens),
                func.min(Chunk.tokens),
                func.max(Chunk.tokens),
                func.avg(func.length(Chunk.text)),
                func.max(func.length(Chunk.text)),
            ).where(
                Chunk.strategy == "structure",
                Chunk.kind != "parent",
                Chunk.sha256.not_in(cached),
            )

            row = (await session.execute(stmt)).one()

            print(f"Missing-text statistics: {model} ({dims} dims)")
            print(f"Chunk rows: {row[0]}")
            print(f"Unique texts: {row[1]}")
            print(f"Average stored tokens: {row[2]}")
            print(f"Minimum stored tokens: {row[3]}")
            print(f"Maximum stored tokens: {row[4]}")
            print(f"Average characters: {row[5]}")
            print(f"Maximum characters: {row[6]}")

    finally:
        await engine.dispose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", default=None)
    parser.add_argument("--dims", type=int, default=None)
    args = parser.parse_args()

    settings = get_settings()
    asyncio.run(
        main(
            model=args.model or settings.embed_model,
            dims=args.dims or settings.embed_dims,
        )
    )
