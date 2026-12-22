"""Semantic search over indexed NTEP guideline chunks."""

import re
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from nikshaynavigator.api.deps import RetrieverDep, get_session
from nikshaynavigator.ingest.embed import EmbeddingError

router = APIRouter(prefix="/search", tags=["Search"])

SessionDep = Annotated[AsyncSession, Depends(get_session)]

FILTER_KEY = re.compile(r"^[a-z_][a-z0-9_]{0,40}$")


@router.get("")
async def search(
    request: Request,
    retriever: RetrieverDep,
    session: SessionDep,
    q: str = Query(min_length=1),
    k: int = Query(default=5, ge=1, le=50),
) -> dict[str, Any]:
    """Find the nearest indexed chunks for a question."""

    filters: dict[str, str] = {}
    reserved = {"q", "k"}

    for key, value in request.query_params.multi_items():
        if key in reserved:
            continue

        if not FILTER_KEY.fullmatch(key):
            raise HTTPException(
                status_code=400,
                detail=f"Invalid filter name: {key}",
            )

        filters[key] = value

    try:
        hits = await retriever.search(
            session,
            q,
            k=k,
            filters=filters,
        )
    except EmbeddingError as error:
        raise HTTPException(
            status_code=503,
            detail="The embedding service is temporarily unavailable.",
        ) from error

    results = [hit.public() for hit in hits]

    return {
        "query": q,
        "count": len(results),
        "results": results,
        "filters": filters,
    }
