import asyncio

from sqlalchemy import select

from nikshaynavigator.config import get_settings
from nikshaynavigator.db.models import Document
from nikshaynavigator.db.session import make_engine, make_sessionmaker


async def main():
    engine = make_engine(get_settings())
    Session = make_sessionmaker(engine)

    try:
        async with Session() as session:
            result = await session.execute(
                select(
                    Document.id,
                    Document.title,
                    Document.doc_type,
                    Document.published_on,
                ).order_by(Document.title)
            )

            for row in result:
                print(row)
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
