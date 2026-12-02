import hashlib
from uuid import uuid4

import pytest

from nikshaynavigator.config import Settings
from nikshaynavigator.db.chunks import ChunkRepository
from nikshaynavigator.db.models import EmbeddingCache
from nikshaynavigator.db.retrieval import RetrievalRepository
from nikshaynavigator.db.session import make_engine, make_sessionmaker
from nikshaynavigator.ingest.chunk import ChunkData
from nikshaynavigator.ingest.parse import ParsedDoc, ParsedPage
from nikshaynavigator.ingest.store import store_parsed_document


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


async def test_retrieval_returns_top_chunks_from_postgres(db_engine):
    """Retrieve and rank chunks using real PostgreSQL embeddings."""

    async with make_sessionmaker(db_engine)() as session, session.begin():
        parsed = ParsedDoc(
            parser="test",
            kind="pdf",
            title="Retrieval integration test",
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
            external_id=f"retrieval-{uuid4().hex}",
            parsed=parsed,
            path=f"data/raw/test/{uuid4().hex}.pdf",
            sha256=uuid4().hex * 2,
        )

        chunks = [
            ChunkData(
                text="Unrelated nutrition information.",
                ordinal=0,
                kind="text",
                page_no=1,
                page_end=1,
                tokens=5,
            ),
            ChunkData(
                text="TB treatment eligibility criteria.",
                ordinal=1,
                kind="text",
                page_no=1,
                page_end=1,
                tokens=6,
            ),
            ChunkData(
                text="TB diagnosis procedure.",
                ordinal=2,
                kind="text",
                page_no=1,
                page_end=1,
                tokens=5,
            ),
        ]

        await ChunkRepository(session).store_chunks(
            document.id,
            "structure",
            chunks,
        )

        vectors = [
            [0.0, 1.0],
            [0.8, 0.6],
            [1.0, 0.0],
        ]

        for chunk, vector in zip(chunks, vectors, strict=True):
            sha = hashlib.sha256(chunk.text.encode("utf-8")).hexdigest()

            session.add(
                EmbeddingCache(
                    sha256=sha,
                    model="test-model",
                    dims=2,
                    vector=vector,
                )
            )

        await session.flush()

        repository = RetrievalRepository(session)

        results = await repository.search(
            [1.0, 0.0],
            model="test-model",
            dims=2,
            limit=2,
        )

        assert len(results) == 2

        assert results[0]["text"] == "TB diagnosis procedure."
        assert results[1]["text"] == "TB treatment eligibility criteria."

        assert results[0]["score"] == pytest.approx(1.0)
        assert results[1]["score"] == pytest.approx(0.8)

        assert results[0]["document_title"] == "Retrieval integration test"
        assert results[0]["page_no"] == 1
