"""Database repository for document chunks."""

import hashlib

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from nikshaynavigator.db.models import Chunk, Page
from nikshaynavigator.ingest.chunk import ChunkData
from nikshaynavigator.ingest.parse import ParsedPage


class ChunkRepository:
    """Manage document chunks and their parent-child relationships."""

    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_pages(self, document_id: int) -> list[ParsedPage]:
        """Retrieve parsed pages belonging to a document."""

        result = await self.session.scalars(
            select(Page).where(Page.document_id == document_id).order_by(Page.page_no)
        )

        return [
            ParsedPage(
                page_no=page.page_no,
                text=page.text,
                headings=page.headings or [],
            )
            for page in result.all()
        ]

    async def has_chunks(
        self,
        document_id: int,
        strategy: str,
    ) -> bool:
        """Check whether chunks already exist for a document and strategy."""

        result = await self.session.scalar(
            select(Chunk.id)
            .where(
                Chunk.document_id == document_id,
                Chunk.strategy == strategy,
            )
            .limit(1)
        )

        return result is not None

    async def store_chunks(
        self,
        document_id: int,
        strategy: str,
        chunks: list[ChunkData],
    ) -> int:
        """Store chunks and preserve parent-child relationships."""

        if strategy not in ("fixed", "structure"):
            raise ValueError(f"Unsupported chunking strategy: {strategy}")

        if not chunks:
            return 0

        await self.session.execute(
            delete(Chunk).where(
                Chunk.document_id == document_id,
                Chunk.strategy == strategy,
            )
        )

        parent_ids = {}

        parents = [
            Chunk(
                document_id=document_id,
                parent_id=None,
                strategy=strategy,
                ordinal=chunk.ordinal,
                kind=chunk.kind,
                page_no=chunk.page_no,
                page_end=chunk.page_end,
                headings=chunk.headings,
                metadata_=chunk.metadata.copy(),
                tokens=chunk.tokens,
                sha256=hashlib.sha256(chunk.text.encode("utf-8")).hexdigest(),
                text=chunk.text,
            )
            for chunk in chunks
            if chunk.parent_ordinal is None
        ]

        self.session.add_all(parents)
        await self.session.flush()

        for parent in parents:
            parent_ids[parent.ordinal] = parent.id

        children = []

        for chunk in chunks:
            if chunk.parent_ordinal is None:
                continue

            parent_id = parent_ids.get(chunk.parent_ordinal)

            if parent_id is None:
                raise ValueError(f"Parent ordinal {chunk.parent_ordinal} not found.")

            children.append(
                Chunk(
                    document_id=document_id,
                    parent_id=parent_id,
                    strategy=strategy,
                    ordinal=chunk.ordinal,
                    kind=chunk.kind,
                    page_no=chunk.page_no,
                    page_end=chunk.page_end,
                    headings=chunk.headings,
                    metadata_={},
                    tokens=chunk.tokens,
                    sha256=hashlib.sha256(chunk.text.encode("utf-8")).hexdigest(),
                    text=chunk.text,
                )
            )

        self.session.add_all(children)
        await self.session.flush()

        return len(parents) + len(children)
