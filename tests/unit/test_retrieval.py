from types import SimpleNamespace

import pytest

from nikshaynavigator.db.retrieval import (
    RetrievalRepository,
    cosine_similarity,
)


def test_cosine_similarity_identical_vectors():
    assert cosine_similarity(
        [1.0, 0.0],
        [1.0, 0.0],
    ) == pytest.approx(1.0)


def test_cosine_similarity_orthogonal_vectors():
    assert cosine_similarity(
        [1.0, 0.0],
        [0.0, 1.0],
    ) == pytest.approx(0.0)


def test_cosine_similarity_opposite_vectors():
    assert cosine_similarity(
        [1.0, 0.0],
        [-1.0, 0.0],
    ) == pytest.approx(-1.0)


def test_cosine_similarity_rejects_dimension_mismatch():
    with pytest.raises(ValueError):
        cosine_similarity([1.0], [1.0, 2.0])


def test_cosine_similarity_rejects_zero_vector():
    with pytest.raises(ValueError):
        cosine_similarity([0.0, 0.0], [1.0, 0.0])


class FakeResult:
    def __init__(self, rows):
        self.rows = rows

    def all(self):
        return self.rows


class FakeSession:
    def __init__(self, rows):
        self.rows = rows

    async def execute(self, statement):
        return FakeResult(self.rows)


@pytest.mark.asyncio
async def test_search_returns_chunks_in_similarity_order():
    rows = []

    vectors = [
        [0.0, 1.0],
        [0.8, 0.6],
        [1.0, 0.0],
    ]

    for index, vector in enumerate(vectors, start=1):
        chunk = SimpleNamespace(
            id=index,
            page_no=index,
            page_end=index,
            text=f"Guideline chunk {index}",
        )

        document = SimpleNamespace(
            id=index,
            external_id=f"document-{index}",
            title=f"Guideline {index}",
            metadata_={"year": 2025},
        )

        rows.append((chunk, document, vector))

    session = FakeSession(rows)
    repository = RetrievalRepository(session)

    results = await repository.search(
        [1.0, 0.0],
        model="gemini-embedding-001",
        dims=2,
        limit=2,
    )

    assert len(results) == 2
    assert results[0]["chunk_id"] == 3
    assert results[1]["chunk_id"] == 2

    assert results[0]["score"] == pytest.approx(1.0)
    assert results[1]["score"] == pytest.approx(0.8)


@pytest.mark.asyncio
async def test_search_rejects_query_dimension_mismatch():
    repository = RetrievalRepository(FakeSession([]))

    with pytest.raises(ValueError):
        await repository.search(
            [1.0, 0.0],
            model="gemini-embedding-001",
            dims=768,
        )


@pytest.mark.asyncio
async def test_search_rejects_invalid_limit():
    repository = RetrievalRepository(FakeSession([]))

    with pytest.raises(ValueError):
        await repository.search(
            [1.0, 0.0],
            model="gemini-embedding-001",
            dims=2,
            limit=0,
        )
