"""Generate and persist RAG chunks for parsed corpus documents."""

import argparse
import asyncio

from sqlalchemy import select

from nikshaynavigator.config import get_settings
from nikshaynavigator.db.chunks import ChunkRepository
from nikshaynavigator.db.models import Document, Page
from nikshaynavigator.db.session import make_engine, make_sessionmaker
from nikshaynavigator.ingest.chunk import chunk_pages


async def run(args: argparse.Namespace) -> None:
    """Chunk parsed documents and persist results in PostgreSQL."""

    settings = get_settings()
    strategy = args.strategy or settings.chunk_strategy

    engine = make_engine(settings)
    session_factory = make_sessionmaker(engine)

    processed = 0
    skipped = 0
    empty = 0
    total_chunks = 0

    try:
        async with session_factory() as session:
            statement = (
                select(Document)
                .join(Page, Page.document_id == Document.id)
                .distinct()
                .order_by(Document.id)
            )

            if args.limit:
                statement = statement.limit(args.limit)

            result = await session.scalars(statement)
            documents = list(result.all())

            print(f"Documents selected: {len(documents)}")
            print(f"Strategy: {strategy}")
            print(f"Chunk size: {settings.chunk_tokens}")
            print(f"Overlap: {settings.chunk_overlap}")
            print()

            repository = ChunkRepository(session)

            for index, document in enumerate(documents, start=1):
                if not args.force and await repository.has_chunks(
                    document.id, strategy
                ):
                    skipped += 1
                    print(f"[{index}/{len(documents)}] SKIPPED: {document.title}")
                    continue

                pages = await repository.get_pages(document.id)

                chunks = chunk_pages(
                    pages,
                    strategy=strategy,
                    chunk_tokens=settings.chunk_tokens,
                    overlap=settings.chunk_overlap,
                )

                if not chunks:
                    empty += 1
                    print(f"[{index}/{len(documents)}] EMPTY: {document.title}")
                    continue

                saved = await repository.store_chunks(
                    document.id,
                    strategy,
                    chunks,
                )

                await session.commit()

                processed += 1
                total_chunks += saved

                print(
                    f"[{index}/{len(documents)}] "
                    f"CHUNKED: {document.title} "
                    f"({saved} chunks)"
                )

        print("\nChunking summary")
        print(f"Strategy: {strategy}")
        print(f"Documents chunked: {processed}")
        print(f"Documents skipped: {skipped}")
        print(f"Documents without chunks: {empty}")
        print(f"Total chunks stored: {total_chunks}")

    finally:
        await engine.dispose()


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Generate RAG chunks for parsed corpus documents."
    )

    parser.add_argument(
        "--strategy",
        choices=["fixed", "structure"],
        default=None,
        help="Chunking strategy (defaults to configured strategy).",
    )

    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Maximum number of documents to process.",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Regenerate chunks even if they already exist.",
    )

    args = parser.parse_args()

    if args.limit is not None and args.limit < 1:
        parser.error("--limit must be at least 1")

    asyncio.run(run(args))


if __name__ == "__main__":
    main()
