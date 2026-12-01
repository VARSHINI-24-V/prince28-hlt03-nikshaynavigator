"""Report RAG chunk statistics and reproducible quality samples."""

import argparse
import asyncio
import random
from collections import defaultdict

from sqlalchemy import select

from nikshaynavigator.config import get_settings
from nikshaynavigator.db.models import Chunk, Document
from nikshaynavigator.db.session import make_engine, make_sessionmaker

SEED = 11
SMALL_CHUNK_TOKENS = 40
TOKEN_BINS = (
    (0, 39, "<40"),
    (40, 99, "40-99"),
    (100, 199, "100-199"),
    (200, 399, "200-399"),
    (400, 599, "400-599"),
    (600, float("inf"), "600+"),
)


def print_statistics(rows):
    """Print separate statistics for retrieval and parent-context chunks."""

    if not rows:
        print("No chunks found.")
        return

    grouped = defaultdict(list)

    for chunk, document_title in rows:
        grouped[(chunk.strategy, document_title)].append(chunk)

    def report(label, chunks):
        if not chunks:
            print(f"\n{label}: No chunks.")
            return

        token_counts = [chunk.tokens for chunk in chunks]

        print(f"\n{label}")
        print(f"Total chunks: {len(chunks)}")
        print(f"Minimum estimated tokens: {min(token_counts)}")
        print(f"Average estimated tokens: {sum(token_counts) / len(token_counts):.2f}")
        print(f"Maximum estimated tokens: {max(token_counts)}")
        print(
            f"Small chunks (<{SMALL_CHUNK_TOKENS}): "
            f"{sum(t < SMALL_CHUNK_TOKENS for t in token_counts)}"
        )

        print("Token distribution:")
        for lower, upper, bin_label in TOKEN_BINS:
            count = sum(lower <= t <= upper for t in token_counts)
            print(f"  {bin_label}: {count}")

    print("\n" + "=" * 75)
    print("RAG CHUNK STATISTICS — SEPARATED BY CHUNK ROLE")
    print("Token counts are estimates based on characters / 4.")
    print("=" * 75)

    for (strategy, title), chunks in sorted(grouped.items()):
        print(f"\n{'-' * 75}")
        print(f"DOCUMENT: {title}")
        print(f"STRATEGY: {strategy.upper()}")

        if strategy == "fixed":
            report("STANDALONE RETRIEVAL CHUNKS", chunks)
            continue

        parents = [c for c in chunks if c.kind == "parent"]
        children = [c for c in chunks if c.parent_id is not None]
        other_roots = [c for c in chunks if c.kind != "parent" and c.parent_id is None]

        report("CHILD RETRIEVAL CHUNKS", children)
        report("PARENT CONTEXT CHUNKS", parents)

        if other_roots:
            report("OTHER ROOT CHUNKS", other_roots)

    print("\n" + "=" * 75)
    print("OVERALL SUMMARY")
    print("=" * 75)

    for strategy in sorted({chunk.strategy for chunk, _ in rows}):
        chunks = [chunk for chunk, _ in rows if chunk.strategy == strategy]

        print(f"\n{strategy.upper()}")
        print(f"Total database rows: {len(chunks)}")

        parents = [c for c in chunks if c.kind == "parent"]
        children = [c for c in chunks if c.parent_id is not None]

        print(f"Parent context chunks: {len(parents)}")
        print(f"Child retrieval chunks: {len(children)}")

        if strategy == "fixed":
            report("STANDALONE RETRIEVAL CHUNKS", chunks)
        else:
            report("CHILD RETRIEVAL CHUNKS", children)
            report("PARENT CONTEXT CHUNKS", parents)


def print_samples(rows, sample_size, strategy=None):
    """Print deterministic samples per document and strategy."""

    grouped = defaultdict(list)

    for chunk, document_title in rows:
        if strategy and chunk.strategy != strategy:
            continue

        grouped[(chunk.strategy, document_title)].append(chunk)

    print("\n" + "=" * 75)
    print(f"REPRODUCIBLE CHUNK SAMPLES (seed={SEED})")
    print("=" * 75)

    rng = random.Random(SEED)

    for (strategy_name, title), candidates in sorted(grouped.items()):
        count = min(sample_size, len(candidates))
        samples = rng.sample(candidates, count)

        print(f"\n{'=' * 75}")
        print(f"STRATEGY: {strategy_name.upper()}")
        print(f"DOCUMENT: {title}")
        print(f"SAMPLES: {count}")
        print("=" * 75)

        for index, chunk in enumerate(samples, start=1):
            print(f"\nSample {index}")
            print(f"Document: {title}")
            print(f"Chunk ID: {chunk.id}")
            print(f"Ordinal: {chunk.ordinal}")
            print(f"Kind: {chunk.kind}")
            print(f"Parent ID: {chunk.parent_id}")
            print(f"Page: {chunk.page_no}-{chunk.page_end}")
            print(f"Tokens: {chunk.tokens}")
            print(f"Headings: {' > '.join(chunk.headings or [])}")
            print("-" * 60)
            print(chunk.text[:1800])

            if len(chunk.text) > 1800:
                print("\n[Text truncated for display]")


def print_query_matches(rows, query):
    """Find and compare chunks containing a query phrase."""

    normalized_query = query.casefold()
    matches = [
        (chunk, title)
        for chunk, title in rows
        if normalized_query in chunk.text.casefold()
    ]

    print("\n" + "=" * 75)
    print(f"QUERY: {query}")
    print(f"TOTAL MATCHES: {len(matches)}")
    print("=" * 75)

    if not matches:
        print("No matching chunks found.")
        return

    for chunk, title in matches:
        print("\n" + "-" * 75)
        print(f"Strategy: {chunk.strategy.upper()}")
        print(f"Document: {title}")
        print(f"Chunk ID: {chunk.id}")
        print(f"Ordinal: {chunk.ordinal}")
        print(f"Kind: {chunk.kind}")
        print(f"Parent ID: {chunk.parent_id}")
        print(f"Page: {chunk.page_no}-{chunk.page_end}")
        print(f"Tokens: {chunk.tokens}")
        print(f"Headings: {' > '.join(chunk.headings or [])}")
        print("-" * 60)
        print(chunk.text[:2500])


async def run(args):
    """Load chunks and print requested reports."""

    settings = get_settings()
    engine = make_engine(settings)
    session_factory = make_sessionmaker(engine)

    try:
        async with session_factory() as session:
            statement = (
                select(Chunk, Document.title)
                .join(Document, Chunk.document_id == Document.id)
                .order_by(
                    Chunk.strategy,
                    Chunk.document_id,
                    Chunk.ordinal,
                )
            )

            if args.strategy:
                statement = statement.where(Chunk.strategy == args.strategy)

            result = await session.execute(statement)
            rows = list(result.all())

            if not rows:
                print("No chunks found for the selected strategy.")
                return

            print(f"Chunks loaded: {len(rows)}")

            if args.query:
                print_query_matches(rows, args.query)
            elif args.spot:
                print_samples(rows, args.spot, args.strategy)
            else:
                print_statistics(rows)

    finally:
        await engine.dispose()


def main():
    parser = argparse.ArgumentParser(
        description="Report RAG chunk statistics and inspect samples."
    )

    parser.add_argument(
        "--spot",
        type=int,
        default=0,
        help="Print this many reproducible samples per strategy.",
    )

    parser.add_argument(
        "--strategy",
        choices=("fixed", "structure"),
        default=None,
        help="Restrict the report to one chunking strategy.",
    )
    parser.add_argument(
        "--query",
        type=str,
        default=None,
        help="Search chunk text for an exact phrase.",
    )

    args = parser.parse_args()

    if args.spot < 0:
        parser.error("--spot cannot be negative")

    asyncio.run(run(args))


if __name__ == "__main__":
    main()
