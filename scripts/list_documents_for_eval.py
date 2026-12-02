import asyncio

from sqlalchemy import select

from nikshaynavigator.config import get_settings
from nikshaynavigator.db.models import Document
from nikshaynavigator.db.session import make_engine, make_sessionmaker


async def main():
    engine = make_engine(get_settings())
    sessionmaker = make_sessionmaker(engine)

    try:
        async with sessionmaker() as session:
            result = await session.execute(
                select(Document.id, Document.title).order_by(Document.id)
            )

            documents = result.all()

            print(f"\nTotal documents: {len(documents)}\n")

            for document_id, title in documents:
                print(f"[{document_id}] {title}")
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
