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
            page_count = (
                select(func.count(Page.id))
                .where(Page.document_id == Document.id)
                .scalar_subquery()
            )

            chunk_count = (
                select(func.count(Chunk.id))
                .where(Chunk.document_id == Document.id)
                .scalar_subquery()
            )

            result = await session.execute(
                select(
                    Document.id,
                    Document.external_id,
                    page_count.label("pages"),
                    chunk_count.label("chunks"),
                    Document.metadata_,
                )
                .where(Document.id <= 20)
                .order_by(Document.id)
            )

            print("\nDOCUMENT STRUCTURE\n")

            for row in result:
                print(f"ID: {row.id}")
                print(f"External ID: {row.external_id}")
                print(f"Pages: {row.pages}")
                print(f"Chunks: {row.chunks}")
                print(f"Metadata: {row.metadata_}")
                print("-" * 60)

    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
