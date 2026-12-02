import asyncio

from sqlalchemy import func, select

from nikshaynavigator.config import get_settings
from nikshaynavigator.db.models import Chunk, Document, Page
from nikshaynavigator.db.session import make_engine, make_sessionmaker


async def main():
    engine = make_engine(get_settings())
    sessionmaker = make_sessionmaker(engine)

    try:
        async with sessionmaker() as session:
            result = await session.execute(
                select(
                    Document.id,
                    Document.title,
                    Document.doc_type,
                    func.count(Page.id).label("pages"),
                )
                .outerjoin(Page, Page.document_id == Document.id)
                .where(Document.id >= 21)
                .group_by(Document.id)
                .order_by(Document.id)
            )

            for row in result:
                chunks = await session.scalar(
                    select(func.count(Chunk.id)).where(Chunk.document_id == row.id)
                )

                print(f"\nID: {row.id}")
                print(f"Title: {row.title}")
                print(f"Type: {row.doc_type}")
                print(f"Pages: {row.pages}")
                print(f"Chunks: {chunks}")
                print("-" * 50)

    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
