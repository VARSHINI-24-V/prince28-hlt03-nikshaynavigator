"""Semantic retrieval of guideline chunks using cached embeddings."""

import math

from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from nikshaynavigator.db.models import Chunk, Document, EmbeddingCache


def cosine_similarity(a: list[float], b: list[float]) -> float:
    """Calculate cosine similarity between two vectors."""
    if len(a) != len(b):
        raise ValueError("Vectors must have the same dimensions")

    dot = sum(x * y for x, y in zip(a, b, strict=True))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(y * y for y in b))

    if norm_a == 0 or norm_b == 0:
        raise ValueError("Cannot compare zero vectors")

    return dot / (norm_a * norm_b)


class RetrievalRepository:
    """Retrieve the most relevant document chunks."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def search(
        self,
        query_vector: list[float],
        *,
        model: str,
        dims: int,
        limit: int = 5,
    ) -> list[dict]:
        """Return the top-K chunks ranked by cosine similarity."""

        if len(query_vector) != dims:
            raise ValueError("Query vector dimensions do not match")

        if limit < 1:
            raise ValueError("Limit must be at least 1")

        stmt = (
            select(Chunk, Document, EmbeddingCache.vector)
            .join(Document, Chunk.document_id == Document.id)
            .join(
                EmbeddingCache,
                and_(
                    Chunk.sha256 == EmbeddingCache.sha256,
                    EmbeddingCache.model == model,
                    EmbeddingCache.dims == dims,
                ),
            )
            .where(
                Chunk.strategy == "structure",
                Chunk.kind != "parent",
            )
        )

        rows = (await self.session.execute(stmt)).all()

        results = []

        for chunk, document, stored_vector in rows:
            score = cosine_similarity(query_vector, stored_vector)

            results.append(
                {
                    "chunk_id": chunk.id,
                    "document_id": document.id,
                    "external_id": document.external_id,
                    "document_title": document.title,
                    "guideline_year": document.metadata_.get("year"),
                    "page_no": chunk.page_no,
                    "page_end": chunk.page_end,
                    "text": chunk.text,
                    "score": score,
                }
            )

        results.sort(key=lambda item: item["score"], reverse=True)

        return results[:limit]
