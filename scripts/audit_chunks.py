"""Run a quality audit against stored RAG chunks."""

import argparse
import asyncio
from collections import defaultdict

from sqlalchemy import select

from nikshaynavigator.config import get_settings
from nikshaynavigator.db.models import Chunk, Document
from nikshaynavigator.db.session import make_engine, make_sessionmaker
from nikshaynavigator.ingest.audit import audit_chunks


def print_report(rows):
    """Print document-level and overall chunk quality reports."""

    if not rows:
        print("No chunks found.")
        return

    grouped = defaultdict(list)

    for chunk, title in rows:
        grouped[(chunk.strategy, title)].append(chunk)

    overall = defaultdict(int)

    print("\n" + "=" * 65)
    print("RAG CHUNK QUALITY AUDIT")
    print("=" * 65)

    for (strategy, title), chunks in sorted(grouped.items()):
        report = audit_chunks(chunks)

        print(f"\nDocument: {title}")
        print(f"Strategy: {strategy.upper()}")
        print("-" * 45)

        for metric, value in report.items():
            print(f"{metric.replace('_', ' ').title()}: {value}")

            if metric != "heading_coverage_percent":
                overall[metric] += value
    print("OVERALL QUALITY REPORT")
    print("=" * 65)

    retrieval_chunks = overall["child_chunks"] + overall["standalone_chunks"]

    if retrieval_chunks:
        overall["heading_coverage_percent"] = round(
            overall["retrieval_chunks_with_headings"] / retrieval_chunks * 100,
            2,
        )
    else:
        overall["heading_coverage_percent"] = 0.0

    for metric, value in overall.items():
        print(f"{metric.replace('_', ' ').title()}: {value}")


async def run(args):
    """Load chunks and execute the quality audit."""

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

            print(f"Chunks loaded: {len(rows)}")
            print_report(rows)

    finally:
        await engine.dispose()


def main():
    parser = argparse.ArgumentParser(
        description="Audit stored RAG chunks for quality issues."
    )

    parser.add_argument(
        "--strategy",
        choices=("fixed", "structure"),
        default=None,
        help="Restrict audit to one chunking strategy.",
    )

    args = parser.parse_args()
    asyncio.run(run(args))


if __name__ == "__main__":
    main()
