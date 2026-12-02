import asyncio

from sqlalchemy import func, select

from nikshaynavigator.config import get_settings
from nikshaynavigator.db.models import Chunk, Document
from nikshaynavigator.db.session import make_engine, make_sessionmaker


async def main():
    engine = make_engine(get_settings())
    Session = make_sessionmaker(engine)

    try:
        async with Session() as session:
            stmt = (
                select(
                    Document.id,
                    Document.title,
                    func.count(Chunk.id).label("chunks"),
                    func.min(Chunk.page_no).label("first_page"),
                    func.max(Chunk.page_end).label("last_page"),
                )
                .join(Chunk, Chunk.document_id == Document.id)
                .where(Document.doc_type == "pdf")
                .group_by(Document.id, Document.title)
                .order_by(Document.id)
            )
            for row in (await session.execute(stmt)).all():
                print(row)
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
