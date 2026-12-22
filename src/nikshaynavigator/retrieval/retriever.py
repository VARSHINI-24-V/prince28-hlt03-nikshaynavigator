"""Embed a question and retrieve its nearest document chunks."""

from sqlalchemy.ext.asyncio import AsyncSession

from nikshaynavigator.ingest.embed import Embedder
from nikshaynavigator.retrieval.vector import Hit, vector_search


class Retriever:
    def __init__(
        self,
        embedder: Embedder,
        strategy: str = "structure",
        ef_search: int | None = None,
    ) -> None:
        self.embedder = embedder
        self.strategy = strategy
        self.ef_search = ef_search

    async def search(
        self,
        session: AsyncSession,
        question: str,
        *,
        k: int = 5,
        filters: dict[str, str] | None = None,
    ) -> list[Hit]:
        """Embed the question and return the nearest matching chunks."""
        vectors = await self.embedder.embed([question], query=True)

        if not vectors:
            return []

        return await vector_search(
            session,
            vectors[0],
            strategy=self.strategy,
            k=k,
            filters=filters,
            ef_search=self.ef_search,
        )
