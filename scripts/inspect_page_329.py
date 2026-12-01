"""Inspect stored source text for page 329."""

import asyncio

from sqlalchemy import select

from nikshaynavigator.config import get_settings
from nikshaynavigator.db.models import Document, Page
from nikshaynavigator.db.session import make_engine, make_sessionmaker


async def main():
    engine = make_engine(get_settings())
    session_factory = make_sessionmaker(engine)

    try:
        async with session_factory() as session:
            statement = (
                select(Page)
                .join(Document, Page.document_id == Document.id)
                .where(
                    Document.title
                    == "Guidelines for Programmatic Management of Drug Resistant Tuberculosis in India 2021",
                    Page.page_no == 329,
                )
            )

            page = await session.scalar(statement)

            if page is None:
                print("Page 329 not found.")
                return

            print(f"Page: {page.page_no}")
            print(f"Total characters: {len(page.text)}")
            print("\nFULL STORED PAGE TEXT:\n")
            print(page.text)

    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
