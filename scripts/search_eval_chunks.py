import asyncio

from sqlalchemy import or_, select

from nikshaynavigator.config import get_settings
from nikshaynavigator.db.models import Chunk, Document
from nikshaynavigator.db.session import make_engine, make_sessionmaker

SEARCHES = {
    "Q4 PTE": (21, ["pre-treatment evaluation"]),
}


async def main():
    engine = make_engine(get_settings())
    Session = make_sessionmaker(engine)

    try:
        async with Session() as session:
            for label, (doc_id, terms) in SEARCHES.items():
                conditions = [Chunk.text.ilike(f"%{term}%") for term in terms]

                stmt = (
                    select(
                        Document.title,
                        Chunk.id,
                        Chunk.page_no,
                        Chunk.page_end,
                        Chunk.headings,
                        Chunk.text,
                    )
                    .join(Document, Document.id == Chunk.document_id)
                    .where(
                        Chunk.document_id == doc_id,
                        or_(*conditions),
                        Chunk.page_no.between(29, 31),
                        ~Chunk.text.ilike("%3.1. Evidence on newer oral drugs%"),
                        ~Chunk.text.ilike("%Table of Contents%"),
                        ~Chunk.text.ilike("%Contents Abbreviations%"),
                        ~Chunk.headings.contains(["Table of Contents"]),
                        ~Chunk.headings.contains(["Contents"]),
                    )
                    .order_by(
                        Chunk.text.ilike("%eligibility%").desc(),
                        Chunk.text.ilike("%inclusion%").desc(),
                        Chunk.text.ilike("%exclusion%").desc(),
                        Chunk.page_no,
                    )
                    .limit(15)
                )

                rows = (await session.execute(stmt)).all()

                print(f"\n{'=' * 70}\n{label} | Document ID: {doc_id}")

                for row in rows:
                    print(
                        f"\nChunk {row.id} | Pages {row.page_no}-{row.page_end}"
                        f"\nHeadings: {row.headings}"
                        f"\n{row.text[:5000]}"
                    )

    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
