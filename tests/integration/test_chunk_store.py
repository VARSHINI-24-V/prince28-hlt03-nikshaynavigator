from uuid import uuid4

import pytest
from sqlalchemy import select

from nikshaynavigator.config import Settings
from nikshaynavigator.db.chunks import ChunkRepository
from nikshaynavigator.db.models import Chunk
from nikshaynavigator.db.session import make_engine, make_sessionmaker
from nikshaynavigator.ingest.chunk import ChunkData
from nikshaynavigator.ingest.parse import ParsedDoc, ParsedPage
from nikshaynavigator.ingest.store import store_parsed_document


@pytest.fixture
async def db_engine(database_url):
    """Create an engine connected to the temporary test database."""

    settings = Settings(
        app_env="ci",
        database_url=database_url,
        _env_file=None,
    )

    engine = make_engine(settings)
    yield engine
    await engine.dispose()


async def test_store_chunks_preserves_parent_child_relationship(db_engine):
    """Stored child chunks should reference their correct parent."""

    async with make_sessionmaker(db_engine)() as session, session.begin():
        parsed = ParsedDoc(
            parser="test",
            kind="pdf",
            title="Chunk integration test",
            pages=[
                ParsedPage(
                    page_no=1,
                    text="Tuberculosis diagnosis and treatment.",
                    headings=["Tuberculosis"],
                )
            ],
        )

        document = await store_parsed_document(
            session,
            external_id=f"chunk-{uuid4().hex}",
            parsed=parsed,
            path=f"data/raw/test/{uuid4().hex}.pdf",
            sha256=uuid4().hex * 2,
        )

        repository = ChunkRepository(session)

        chunks = [
            ChunkData(
                text="Parent chunk containing TB information.",
                ordinal=0,
                kind="parent",
                page_no=1,
                page_end=1,
                tokens=10,
            ),
            ChunkData(
                text="Child chunk about TB diagnosis.",
                ordinal=1,
                kind="paragraph",
                page_no=1,
                page_end=1,
                headings=["Tuberculosis"],
                tokens=8,
                parent_ordinal=0,
                metadata={
                    "table_row_index": 2,
                    "continuation_index": 1,
                    "continuation_total": 3,
                },
            ),
        ]

        saved_count = await repository.store_chunks(
            document.id,
            "structure",
            chunks,
        )

        assert saved_count == 2

        result = await session.scalars(
            select(Chunk)
            .where(Chunk.document_id == document.id)
            .order_by(Chunk.ordinal)
        )

        stored_chunks = list(result.all())

        assert len(stored_chunks) == 2
        assert stored_chunks[0].parent_id is None
        assert stored_chunks[1].parent_id == stored_chunks[0].id
        assert stored_chunks[1].text == "Child chunk about TB diagnosis."

        assert stored_chunks[1].metadata_ == {
            "table_row_index": 2,
            "continuation_index": 1,
            "continuation_total": 3,
        }


async def test_store_chunks_replaces_existing_chunks(db_engine):
    """Reprocessing should replace old chunks without duplicates."""

    async with make_sessionmaker(db_engine)() as session, session.begin():
        parsed = ParsedDoc(
            parser="test",
            kind="pdf",
            title="Chunk idempotency test",
            pages=[
                ParsedPage(
                    page_no=1,
                    text="Tuberculosis diagnosis information.",
                    headings=["Diagnosis"],
                )
            ],
        )

        document = await store_parsed_document(
            session,
            external_id=f"chunk-{uuid4().hex}",
            parsed=parsed,
            path=f"data/raw/test/{uuid4().hex}.pdf",
            sha256=uuid4().hex * 2,
        )

        repository = ChunkRepository(session)

        first_chunks = [
            ChunkData(
                text="Old chunk content.",
                ordinal=0,
                kind="text",
                page_no=1,
                page_end=1,
                tokens=5,
            )
        ]

        second_chunks = [
            ChunkData(
                text="Updated chunk content.",
                ordinal=0,
                kind="text",
                page_no=1,
                page_end=1,
                tokens=6,
            )
        ]

        await repository.store_chunks(
            document.id,
            "fixed",
            first_chunks,
        )

        await repository.store_chunks(
            document.id,
            "fixed",
            second_chunks,
        )

        result = await session.scalars(
            select(Chunk).where(
                Chunk.document_id == document.id,
                Chunk.strategy == "fixed",
            )
        )

        stored_chunks = list(result.all())

        assert len(stored_chunks) == 1
        assert stored_chunks[0].text == "Updated chunk content."


async def test_has_chunks_detects_existing_strategy(db_engine):
    """Repository should detect chunks for a document and strategy."""

    async with make_sessionmaker(db_engine)() as session, session.begin():
        parsed = ParsedDoc(
            parser="test",
            kind="pdf",
            title="Chunk existence test",
            pages=[
                ParsedPage(
                    page_no=1,
                    text="TB diagnosis and treatment.",
                    headings=["Diagnosis"],
                )
            ],
        )

        document = await store_parsed_document(
            session,
            external_id=f"chunk-{uuid4().hex}",
            parsed=parsed,
            path=f"data/raw/test/{uuid4().hex}.pdf",
            sha256=uuid4().hex * 2,
        )

        repository = ChunkRepository(session)

        assert not await repository.has_chunks(document.id, "fixed")

        chunks = [
            ChunkData(
                text="Tuberculosis diagnosis information.",
                ordinal=0,
                kind="text",
                page_no=1,
                page_end=1,
                tokens=8,
            )
        ]

        await repository.store_chunks(
            document.id,
            "fixed",
            chunks,
        )

        assert await repository.has_chunks(document.id, "fixed")
        assert not await repository.has_chunks(document.id, "structure")


async def test_get_pages_returns_ordered_document_pages(db_engine):
    """Repository should retrieve pages in page-number order."""

    async with make_sessionmaker(db_engine)() as session, session.begin():
        parsed = ParsedDoc(
            parser="test",
            kind="pdf",
            title="Chunk page retrieval test",
            pages=[
                ParsedPage(
                    page_no=2,
                    text="Treatment and patient follow-up.",
                    headings=["Treatment"],
                ),
                ParsedPage(
                    page_no=1,
                    text="Tuberculosis diagnosis information.",
                    headings=["Diagnosis"],
                ),
            ],
        )

        document = await store_parsed_document(
            session,
            external_id=f"chunk-{uuid4().hex}",
            parsed=parsed,
            path=f"data/raw/test/{uuid4().hex}.pdf",
            sha256=uuid4().hex * 2,
        )

        repository = ChunkRepository(session)

        pages = await repository.get_pages(document.id)

        assert len(pages) == 2
        assert pages[0].page_no == 1
        assert pages[0].headings == ["Diagnosis"]
        assert "Tuberculosis diagnosis" in pages[0].text

        assert pages[1].page_no == 2
        assert pages[1].headings == ["Treatment"]
        assert "patient follow-up" in pages[1].text
