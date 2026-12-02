import asyncio
from collections import Counter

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
                select(
                    Document.id,
                    Document.external_id,
                    Document.sha256,
                    Document.source_url,
                    Document.published_on,
                )
                .where(Document.id <= 20)
                .order_by(Document.id)
            )

            documents = result.all()

            print(f"\nRecords inspected: {len(documents)}\n")

            for doc in documents:
                print(f"ID: {doc.id}")
                print(f"External ID: {doc.external_id}")
                print(f"SHA256: {doc.sha256}")
                print(f"Source URL: {doc.source_url}")
                print(f"Published: {doc.published_on}")
                print("-" * 70)

            hash_counts = Counter(doc.sha256 for doc in documents)

            print("\nHASH SUMMARY")
            print(f"Unique hashes: {len(hash_counts)}")
            print(f"Repeated hashes: {sum(c - 1 for c in hash_counts.values())}")

    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
