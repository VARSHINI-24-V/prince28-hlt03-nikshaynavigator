"""Inspect exact duplicate structure-aware child chunks."""

import argparse
import asyncio
from collections import defaultdict

from sqlalchemy import select

from nikshaynavigator.config import get_settings
from nikshaynavigator.db.models import Chunk, Document
from nikshaynavigator.db.session import make_engine, make_sessionmaker


async def run(limit: int):
    settings = get_settings()
    engine = make_engine(settings)
    session_factory = make_sessionmaker(engine)

    try:
        async with session_factory() as session:
            statement = (
                select(Chunk, Document.title)
                .join(Document, Chunk.document_id == Document.id)
                .where(Chunk.id.in_({1092, 1093}))
                .order_by(Chunk.document_id, Chunk.ordinal)
            )

            result = await session.execute(statement)
            rows = result.all()
            rows = [
                (chunk, title)
                for chunk, title in rows
                if chunk.id in {3966, 3967, 3968, 3969}
            ]
            duplicate_groups = defaultdict(list)

            for chunk, title in rows:
                normalized = chunk.text.strip().casefold()

                if normalized:
                    duplicate_groups[normalized].append((chunk, title))

            duplicates = [
                entries for entries in duplicate_groups.values() if len(entries) > 1
            ]

            duplicates.sort(key=len, reverse=True)

            duplicate_occurrences = sum(len(entries) - 1 for entries in duplicates)

            print(f"Structure child chunks inspected: {len(rows)}")
            print(f"Duplicate groups: {len(duplicates)}")
            print(f"Duplicate occurrences: {duplicate_occurrences}")

            for index, entries in enumerate(duplicates[:limit], start=1):
                print("\n" + "=" * 65)
                print(f"DUPLICATE GROUP {index} ({len(entries)} occurrences)")
                print("=" * 65)

                for chunk, title in entries:
                    print(
                        f"ID={chunk.id} | Parent={chunk.parent_id} | "
                        f"Page={chunk.page_no} | Tokens={chunk.tokens}"
                    )
                    print(f"Document: {title}")
                    print(f"Ordinal: {chunk.ordinal}")
                    print(f"Kind: {chunk.kind}")
                    print(f"SHA256: {chunk.sha256}")
                    print(f"Complete text:\n{chunk.text}")

    finally:
        await engine.dispose()


def main():
    parser = argparse.ArgumentParser(
        description="Inspect duplicate structure-aware child chunks."
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=20,
        help="Maximum duplicate groups to display.",
    )

    args = parser.parse_args()

    if args.limit <= 0:
        parser.error("--limit must be positive")

    asyncio.run(run(args.limit))


if __name__ == "__main__":
    main()
