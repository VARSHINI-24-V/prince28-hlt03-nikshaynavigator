import asyncio
import hashlib

from sqlalchemy import select

from nikshaynavigator.config import get_settings
from nikshaynavigator.db.models import Document, Page
from nikshaynavigator.db.session import make_engine, make_sessionmaker
from nikshaynavigator.ingest.chunk import (
    chunk_structure,
    estimate_tokens,
    parse_blocks,
    split_table_block,
)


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
                print("Page not found.")
                return

            from nikshaynavigator.ingest.parse import ParsedPage

            parsed_page = ParsedPage(
                page_no=page.page_no,
                text=page.text,
                headings=page.headings or [],
            )
            blocks = parse_blocks(parsed_page.text)

            for index, block in enumerate(blocks):
                if block.kind == "table":
                    print(f"\nTABLE BLOCK {index}")
                    print(f"Original tokens: {estimate_tokens(block.text)}")

                    for row_index, row in enumerate(block.text.splitlines()):
                        print(
                            f"Row {row_index}: {estimate_tokens(row)} estimated tokens"
                        )

                split_result = split_table_block(block.text, chunk_tokens=400)

                print(f"Split into {len(split_result)} table chunks")

                for split_index, item in enumerate(split_result):
                    print(f"Split {split_index}: {estimate_tokens(item.text)} tokens")
            chunks = chunk_structure([parsed_page])

            seen = {}

            for chunk in chunks:
                if chunk.parent_ordinal is None:
                    continue

                digest = hashlib.sha256(chunk.text.encode("utf-8")).hexdigest()

                if digest in seen:
                    print(
                        f"DUPLICATE: ordinal={chunk.ordinal}, "
                        f"parent_ordinal={chunk.parent_ordinal}, "
                        f"same_as={seen[digest]}"
                    )
                else:
                    seen[digest] = chunk.ordinal

                if "GRADE 1:" in chunk.text:
                    print(
                        f"\nDAIDS chunk: ordinal={chunk.ordinal}, "
                        f"parent={chunk.parent_ordinal}, "
                        f"tokens={chunk.tokens}, "
                        f"hash={digest}"
                    )
                print("TEXT:")
                print(chunk.text)

    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
