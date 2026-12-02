"""Embedding providers, vector utilities and cache operations."""

import asyncio
import hashlib
import logging
import math
import re
import time
from collections.abc import Awaitable, Callable
from typing import Protocol

import httpx
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from nikshaynavigator.config import Settings
from nikshaynavigator.db.models import Chunk, EmbeddingCache
from nikshaynavigator.ingest.project_pool import EmbeddingProject

RETRYABLE = {408, 425, 429, 500, 502, 503, 504}
logger = logging.getLogger(__name__)


class EmbeddingError(Exception):
    def __init__(self, message: str, status: int | None = None):
        super().__init__(message)
        self.status = status


class Embedder(Protocol):
    model: str
    dims: int

    async def embed(
        self, texts: list[str], *, query: bool = False
    ) -> list[list[float]]: ...


def fit(vector: list[float], dims: int) -> list[float]:
    """Truncate and L2-normalize a vector."""
    if len(vector) < dims:
        raise EmbeddingError(
            f"Model returned {len(vector)} dimensions; expected at least {dims}"
        )

    result = [float(value) for value in vector[:dims]]
    norm = math.sqrt(sum(value * value for value in result))

    if norm == 0:
        raise EmbeddingError("Cannot normalize a zero vector")

    return [value / norm for value in result]


def cosine(a: list[float], b: list[float]) -> float:
    """Cosine similarity for normalized vectors."""
    if len(a) != len(b):
        raise ValueError("Vectors must have the same dimensions")

    return sum(x * y for x, y in zip(a, b, strict=True))


class ApiEmbedder:
    def __init__(
        self,
        base_url: str,
        api_key: str,
        model: str,
        dims: int,
        *,
        batch: int = 16,
        timeout: float = 30.0,
        max_attempts: int = 4,
        requests_per_minute: float = 80,
        client: httpx.AsyncClient | None = None,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
        on_rate_limit: Callable[[float], None] | None = None,
        before_embed: Callable[[], Awaitable[None]] | None = None,
        on_quota_exhausted: Callable[[], Awaitable[EmbeddingProject]] | None = None,
        project_id: int | None = None,
    ):
        self.model = model
        self.dims = dims
        self.batch = max(1, batch)
        self.requests = 0
        self.max_attempts = max_attempts
        self.sleep = sleep
        self.on_rate_limit = on_rate_limit
        self.before_embed = before_embed
        self.on_quota_exhausted = on_quota_exhausted
        self.project_id = project_id

        # Request-per-minute pacing.
        self.request_interval = 60.0 / requests_per_minute
        self.next_request_time = 0.0

        self.client = client or httpx.AsyncClient(
            base_url=base_url.rstrip("/"),
            timeout=timeout,
        )

        self.client.headers["Authorization"] = f"Bearer {api_key}"

    def switch_project(self, project: EmbeddingProject) -> None:
        """Switch API credentials and rate limits to another project."""
        if not project.api_key:
            raise EmbeddingError(
                f"API key for embedding project {project.project_id} is missing"
            )

        self.client.headers["Authorization"] = f"Bearer {project.api_key}"
        self.project_id = project.project_id
        self.request_interval = 60.0 / project.rpm
        self.next_request_time = 0.0

        logger.info(
            "Switched embedding project to %s",
            project.project_id,
        )

    async def _wait_for_request_slot(self):
        """Keep API requests within the configured RPM."""
        now = time.monotonic()
        delay = max(0.0, self.next_request_time - now)

        if delay:
            await self.sleep(delay)

        self.next_request_time = (
            max(time.monotonic(), self.next_request_time) + self.request_interval
        )

    async def _post(self, texts: list[str]) -> list[list[float]]:
        payload = {
            "model": self.model,
            "input": texts,
            "dimensions": self.dims,
        }

        attempt = 0

        while True:
            attempt += 1
            await self._wait_for_request_slot()
            self.requests += 1

            retry_after = None

            try:
                response = await self.client.post(
                    "/embeddings",
                    json=payload,
                )

            except httpx.TransportError as exc:
                status = None
                problem = f"Network error: {type(exc).__name__}"
                wait = 0.0
                response_text = ""

            else:
                if response.status_code == 200:
                    data = sorted(
                        response.json()["data"],
                        key=lambda item: item.get("index", 0),
                    )
                    return [item["embedding"] for item in data]

                status = response.status_code
                response_text = response.text
                problem = f"HTTP {status}: {response_text[:200]}"

                retry_after = response.headers.get("retry-after")

                try:
                    wait = float(retry_after) if retry_after else 0.0
                except ValueError:
                    wait = 0.0

            # Detect explicit quota or billing exhaustion.
            normalized_error = response_text.lower()

            quota_exhausted = status == 429 and any(
                phrase in normalized_error
                for phrase in (
                    "exceeded your current quota",
                    "quota exceeded",
                    "billing",
                    "insufficient quota",
                    "resource_exhausted",
                )
            )

            if quota_exhausted:
                logger.error(
                    "Embedding quota exhausted for project %s",
                    self.project_id,
                )

                if self.on_quota_exhausted is None:
                    raise EmbeddingError(problem, status)

                try:
                    next_project = await self.on_quota_exhausted()
                except Exception as exc:
                    raise EmbeddingError(
                        f"All embedding projects are unavailable. Last error: {problem}"
                    ) from exc

                self.switch_project(next_project)

                # Retry the same batch using the new project's API key.
                attempt = 0
                continue

            backoff = min(60.0, 2.0**attempt)
            retry_delay = max(backoff, min(wait, 60.0))

            if status == 429 and self.on_rate_limit:
                self.on_rate_limit(retry_delay)

            if attempt >= self.max_attempts or (
                status is not None and status not in RETRYABLE
            ):
                raise EmbeddingError(problem, status)

            logger.warning(
                "Embedding request failed: project=%s "
                "status=%s attempt=%s/%s retry_in=%.2fs",
                self.project_id,
                status,
                attempt,
                self.max_attempts,
                retry_delay,
            )

            await self.sleep(retry_delay)

    async def embed(
        self,
        texts: list[str],
        *,
        query: bool = False,
    ) -> list[list[float]]:
        del query  # Gemini model uses the same input format for both.

        # Enforce project cooldown before starting a new embedding operation.
        if self.before_embed:
            await self.before_embed()

        vectors = []
        start = 0

        while start < len(texts):
            group = texts[start : start + self.batch]

            try:
                found = await self._post(group)

            except EmbeddingError as exc:
                if exc.status == 400 and self.batch > 1:
                    # Retry this and subsequent texts individually.
                    self.batch = 1
                    continue

                raise

            if len(found) != len(group):
                raise EmbeddingError(
                    f"Requested {len(group)} vectors, received {len(found)}"
                )

            vectors.extend(fit(vector, self.dims) for vector in found)

            start += len(group)

        return vectors

    async def aclose(self):
        await self.client.aclose()


class FakeEmbedder:
    """Deterministic word-hash embedder for tests."""

    def __init__(self, model: str = "fake-embed", dims: int = 64):
        self.model = model
        self.dims = dims
        self.calls = 0
        self.texts = []

    def one(self, text: str) -> list[float]:
        vector = [0.0] * self.dims

        for word in re.findall(r"[a-z0-9]+", text.lower()):
            digest = hashlib.blake2b(
                word.encode(),
                digest_size=4,
            ).digest()

            slot = int.from_bytes(digest, "big") % self.dims
            vector[slot] += 1.0

        if not any(vector):
            vector[0] = 1.0

        return fit(vector, self.dims)

    async def embed(
        self,
        texts: list[str],
        *,
        query: bool = False,
    ) -> list[list[float]]:
        del query

        self.calls += 1
        self.texts.extend(texts)

        return [self.one(text) for text in texts]


def build_embedder(
    settings: Settings,
    model: str | None = None,
    dims: int | None = None,
    *,
    project: EmbeddingProject | None = None,
    on_rate_limit: Callable[[float], None] | None = None,
    before_embed: Callable[[], Awaitable[None]] | None = None,
    on_quota_exhausted: Callable[[], Awaitable[EmbeddingProject]] | None = None,
) -> Embedder | None:
    name = model or settings.embed_model

    if project is None:
        keys = {
            1: settings.embed_api_key_1,
            2: settings.embed_api_key_2,
            3: settings.embed_api_key_3,
        }

        rpms = {
            1: settings.embed_project_1_rpm,
            2: settings.embed_project_2_rpm,
            3: settings.embed_project_3_rpm,
        }

        project_id = settings.embed_active_key
        key = keys[project_id]
        rpm = rpms[project_id]

    else:
        project_id = project.project_id
        key = project.api_key
        rpm = project.rpm

    if not key:
        raise EmbeddingError(f"API key for project {project_id} is missing")

    return ApiEmbedder(
        settings.embed_base_url,
        key,
        name,
        dims or settings.embed_dims,
        batch=settings.embed_batch,
        requests_per_minute=rpm,
        on_rate_limit=on_rate_limit,
        before_embed=before_embed,
        on_quota_exhausted=on_quota_exhausted,
        project_id=project_id,
    )


class TokenPace:
    """Control token throughput per minute."""

    def __init__(
        self,
        per_minute: float,
        clock=time.monotonic,
        sleep=asyncio.sleep,
    ):
        if per_minute <= 0:
            raise ValueError("per_minute must be greater than zero")

        self.per_second = per_minute / 60
        self.clock = clock
        self.sleep = sleep
        self.next_time = 0.0

    def set_limit(self, per_minute: float) -> None:
        """Update the token-per-minute limit after a project switch."""
        if per_minute <= 0:
            raise ValueError("per_minute must be greater than zero")

        self.per_second = per_minute / 60

    async def wait(self, tokens: int):
        now = self.clock()
        delay = max(0.0, self.next_time - now)

        self.next_time = max(now, self.next_time) + tokens / self.per_second

        if delay:
            await self.sleep(delay)


async def missing(
    session: AsyncSession,
    embedder: Embedder,
    strategy: str,
    document_id: int | None = None,
) -> list[tuple[str, str]]:
    cached = select(EmbeddingCache.sha256).where(
        EmbeddingCache.model == embedder.model,
        EmbeddingCache.dims == embedder.dims,
    )

    stmt = (
        select(Chunk.sha256, func.min(Chunk.text))
        .where(
            Chunk.strategy == strategy,
            Chunk.kind != "parent",
            Chunk.sha256.not_in(cached),
        )
        .group_by(Chunk.sha256)
        .order_by(func.min(Chunk.id))
    )

    if document_id is not None:
        stmt = stmt.where(Chunk.document_id == document_id)

    return [(sha, text) for sha, text in await session.execute(stmt)]


async def embed_chunks(
    session: AsyncSession,
    embedder: Embedder,
    strategy: str,
    *,
    batch: int = 16,
    pace: TokenPace | None = None,
    limit: int = 0,
    document_id: int | None = None,
    progress: Callable[[int, int], None] | None = None,
) -> dict[str, int]:
    todo = await missing(
        session,
        embedder,
        strategy,
        document_id,
    )

    if limit:
        todo = todo[:limit]

    counts = {
        "embedded": 0,
        "tokens": 0,
        "batches": 0,
    }

    for start in range(0, len(todo), batch):
        group = todo[start : start + batch]

        tokens = sum(max(1, len(text) // 4) for _, text in group)

        if pace:
            await pace.wait(tokens)

        vectors = await embedder.embed([text for _, text in group])

        rows = [
            {
                "sha256": sha,
                "model": embedder.model,
                "dims": embedder.dims,
                "vector": vector,
            }
            for (sha, _), vector in zip(
                group,
                vectors,
                strict=True,
            )
        ]

        await session.execute(
            insert(EmbeddingCache).values(rows).on_conflict_do_nothing()
        )

        await session.commit()

        counts["embedded"] += len(group)
        counts["tokens"] += tokens
        counts["batches"] += 1

        if progress:
            progress(
                counts["embedded"],
                len(todo),
            )

    return counts


async def cache_counts(
    session: AsyncSession,
    embedder: Embedder,
    strategy: str,
) -> dict[str, int]:
    total = await session.scalar(
        select(func.count(func.distinct(Chunk.sha256))).where(
            Chunk.strategy == strategy,
            Chunk.kind != "parent",
        )
    )

    remaining = len(await missing(session, embedder, strategy))

    return {
        "texts": total or 0,
        "cached": (total or 0) - remaining,
        "missing": remaining,
    }
