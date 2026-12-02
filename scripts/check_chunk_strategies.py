import asyncio

from sqlalchemy import func, select

from nikshaynavigator.config import get_settings
from nikshaynavigator.db.models import Chunk
from nikshaynavigator.db.session import make_engine, make_sessionmaker


async def main():
    engine = make_engine(get_settings())
    Session = make_sessionmaker(engine)

    try:
        async with Session() as session:
            stmt = (
                select(
                    Chunk.strategy,
                    Chunk.kind,
                    func.count(Chunk.id),
                )
                .group_by(Chunk.strategy, Chunk.kind)
                .order_by(Chunk.strategy, Chunk.kind)
            )

            rows = (await session.execute(stmt)).all()

            for strategy, kind, count in rows:
                print(f"Strategy: {strategy} | Kind: {kind} | Count: {count}")
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
