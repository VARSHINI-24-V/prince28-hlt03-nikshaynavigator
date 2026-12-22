"""Integration tests for pgvector search and document metadata filters."""

from uuid import uuid4

import pytest

from nikshaynavigator.config import Settings
from nikshaynavigator.db.chunks import ChunkRepository
from nikshaynavigator.db.models import Chunk
from nikshaynavigator.db.session import make_engine, make_sessionmaker
from nikshaynavigator.ingest.chunk import ChunkData
from nikshaynavigator.ingest.parse import ParsedDoc, ParsedPage
from nikshaynavigator.ingest.store import store_parsed_document
from nikshaynavigator.retrieval.vector import vector_search


@pytest.fixture
async def db_engine(database_url):
    settings = Settings(
        app_env="ci",
        database_url=database_url,
        _env_file=None,
    )
    engine = make_engine(settings)
    yield engine
    await engine.dispose()


@pytest.mark.asyncio
async def test_vector_search_filters_using_document_metadata(db_engine):
    """Document metadata filters work even when chunk metadata is empty."""

    async with make_sessionmaker(db_engine)() as session:
        vectors = [
            ([0.9, 0.1] + [0.0] * 766, 2025, "NTEP Guidelines 2025"),
            ([1.0, 0.0] + [0.0] * 766, 2026, "NTEP Guidelines 2026"),
        ]

        for vector, year, title in vectors:
            identifier = uuid4().hex

            parsed = ParsedDoc(
                parser="test",
                kind="pdf",
                title=title,
                pages=[
                    ParsedPage(
                        page_no=1,
                        text="TB diagnosis and treatment guidelines.",
                        headings=["Tuberculosis"],
                    )
                ],
            )

            document = await store_parsed_document(
                session,
                external_id=f"vector-filter-{identifier}",
                parsed=parsed,
                path=f"data/raw/test/{identifier}.pdf",
                sha256=identifier * 2,
            )

            document.metadata_ = {
                **document.metadata_,
                "year": year,
            }

            await ChunkRepository(session).store_chunks(
                document.id,
                "structure",
                [
                    ChunkData(
                        text=f"Guideline content for {year}.",
                        ordinal=0,
                        kind="text",
                        page_no=1,
                        page_end=1,
                        tokens=5,
                    )
                ],
            )

            chunk = await session.scalar(
                __import__("sqlalchemy")
                .select(Chunk)
                .where(Chunk.document_id == document.id)
            )
            assert chunk is not None
            assert chunk.metadata_ == {}
            chunk.embedding = vector

        await session.flush()

        results = await vector_search(
            session,
            [1.0, 0.0] + [0.0] * 766,
            strategy="structure",
            k=5,
            filters={"year": "2025"},
        )

        assert len(results) == 1
        assert results[0].document == "NTEP Guidelines 2025"
        assert results[0].metadata == {}
