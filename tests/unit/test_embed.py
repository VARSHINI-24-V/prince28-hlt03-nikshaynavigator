import math

import httpx
import pytest

from nikshaynavigator.ingest.embed import (
    ApiEmbedder,
    EmbeddingError,
    FakeEmbedder,
    cosine,
    fit,
)


def test_fit_truncates_and_normalizes():
    result = fit([3.0, 4.0, 100.0], 2)

    assert len(result) == 2
    assert result == pytest.approx([0.6, 0.8])
    assert math.sqrt(sum(x * x for x in result)) == pytest.approx(1.0)


def test_fit_rejects_insufficient_dimensions():
    with pytest.raises(EmbeddingError):
        fit([1.0, 2.0], 3)


def test_fit_rejects_zero_vector():
    with pytest.raises(EmbeddingError):
        fit([0.0, 0.0], 2)


def test_cosine_similarity():
    assert cosine([1.0, 0.0], [1.0, 0.0]) == pytest.approx(1.0)
    assert cosine([1.0, 0.0], [0.0, 1.0]) == pytest.approx(0.0)


def test_cosine_rejects_different_dimensions():
    with pytest.raises(ValueError):
        cosine([1.0], [1.0, 2.0])


@pytest.mark.asyncio
async def test_fake_embedder_returns_normalized_vectors():
    embedder = FakeEmbedder(dims=64)

    vectors = await embedder.embed(["tuberculosis guideline"])

    assert len(vectors) == 1
    assert len(vectors[0]) == 64
    assert sum(x * x for x in vectors[0]) == pytest.approx(1.0)


@pytest.mark.asyncio
async def test_fake_embedder_counts_calls():
    embedder = FakeEmbedder()

    await embedder.embed(["TB guideline"])
    await embedder.embed(["treatment protocol"])

    assert embedder.calls == 2
    assert len(embedder.texts) == 2


@pytest.mark.asyncio
async def test_api_embedder_calls_before_embed():
    calls = []

    async def before_embed():
        calls.append("before")

    async def fake_sleep(delay):
        pass

    async def handler(request):
        return httpx.Response(
            200,
            json={"data": [{"index": 0, "embedding": [3.0, 4.0]}]},
        )

    client = httpx.AsyncClient(
        transport=httpx.MockTransport(handler),
        base_url="https://test",
    )

    embedder = ApiEmbedder(
        "https://test",
        "test-key",
        "test-model",
        2,
        client=client,
        before_embed=before_embed,
        sleep=fake_sleep,
    )

    try:
        vectors = await embedder.embed(["TB guideline"])

        assert calls == ["before"]
        assert vectors[0] == pytest.approx([0.6, 0.8])
    finally:
        await embedder.aclose()


@pytest.mark.asyncio
async def test_api_embedder_records_rate_limit_and_retries():
    rate_limits = []
    sleep_calls = []
    request_count = 0

    async def fake_sleep(delay):
        sleep_calls.append(delay)

    def on_rate_limit(delay):
        rate_limits.append(delay)

    async def handler(request):
        nonlocal request_count
        request_count += 1

        if request_count == 1:
            return httpx.Response(
                429,
                headers={"Retry-After": "5"},
                text="Rate limit exceeded",
            )

        return httpx.Response(
            200,
            json={"data": [{"index": 0, "embedding": [3.0, 4.0]}]},
        )

    client = httpx.AsyncClient(
        transport=httpx.MockTransport(handler),
        base_url="https://test",
    )

    embedder = ApiEmbedder(
        "https://test",
        "test-key",
        "test-model",
        2,
        client=client,
        max_attempts=2,
        requests_per_minute=6000,
        sleep=fake_sleep,
        on_rate_limit=on_rate_limit,
    )

    try:
        vectors = await embedder.embed(["TB guideline"])

        assert request_count == 2
        assert rate_limits == [5.0]
        assert sleep_calls[0] == pytest.approx(5.0)
        assert all(delay < 0.1 for delay in sleep_calls[1:])
        assert vectors[0] == pytest.approx([0.6, 0.8])
    finally:
        await embedder.aclose()


@pytest.mark.asyncio
async def test_api_embedder_waits_before_each_embed_call():
    calls = []

    async def before_embed():
        calls.append("waited")

    async def handler(request):
        return httpx.Response(
            200,
            json={"data": [{"index": 0, "embedding": [3.0, 4.0]}]},
        )

    client = httpx.AsyncClient(
        transport=httpx.MockTransport(handler),
        base_url="https://test",
    )

    embedder = ApiEmbedder(
        "https://test",
        "test-key",
        "test-model",
        2,
        client=client,
        before_embed=before_embed,
    )

    try:
        await embedder.embed(["First text"])
        await embedder.embed(["Second text"])

        assert calls == ["waited", "waited"]
    finally:
        await embedder.aclose()


from types import SimpleNamespace

from nikshaynavigator.ingest.project_pool import EmbeddingProjectPool


@pytest.mark.asyncio
async def test_project_pool_and_api_embedder_cooldown_integration():
    current_time = 100.0
    request_count = 0
    waited = []

    def clock():
        return current_time

    async def fake_sleep(delay):
        nonlocal current_time
        waited.append(delay)
        current_time += delay

    settings = SimpleNamespace(
        embed_api_key_1="key-1",  # pragma: allowlist secret
        embed_api_key_2="key-2",  # pragma: allowlist secret
        embed_api_key_3="key-3",  # pragma: allowlist secret
        embed_active_key=1,
        embed_project_1_rpm=30,
        embed_project_2_rpm=30,
        embed_project_3_rpm=30,
        embed_project_1_tpm=25000,
        embed_project_2_tpm=25000,
        embed_project_3_tpm=25000,
    )

    pool = EmbeddingProjectPool(
        settings,
        clock=clock,
        sleep=fake_sleep,
    )

    project = pool.get_active_project()

    async def handler(request):
        nonlocal request_count
        request_count += 1

        if request_count == 1:
            return httpx.Response(
                429,
                headers={"Retry-After": "5"},
                text="Rate limit exceeded",
            )

        return httpx.Response(
            200,
            json={"data": [{"index": 0, "embedding": [3.0, 4.0]}]},
        )

    client = httpx.AsyncClient(
        transport=httpx.MockTransport(handler),
        base_url="https://test",
    )

    embedder = ApiEmbedder(
        "https://test",
        project.api_key,
        "test-model",
        2,
        client=client,
        max_attempts=1,
        on_rate_limit=lambda delay: pool.record_rate_limit(
            project.project_id,
            delay,
        ),
        before_embed=lambda: pool.wait_until_available(
            project.project_id,
        ),
        sleep=fake_sleep,
    )

    try:
        with pytest.raises(EmbeddingError):
            await embedder.embed(["First request"])

        assert not pool.is_available(1)
        assert pool.is_available(2)

        vectors = await embedder.embed(["Second request"])

        assert pool.is_available(1)
        assert request_count == 2
        assert any(delay >= 5 for delay in waited)
        assert vectors[0] == pytest.approx([0.6, 0.8])

    finally:
        await embedder.aclose()


@pytest.mark.asyncio
async def test_quota_exhaustion_switches_project_and_retries_same_batch():
    settings = SimpleNamespace(
        embed_api_key_1="key-1",  # pragma: allowlist secret
        embed_api_key_2="key-2",  # pragma: allowlist secret
        embed_api_key_3="key-3",  # pragma: allowlist secret
        embed_active_key=1,
        embed_project_1_rpm=30,
        embed_project_2_rpm=40,
        embed_project_3_rpm=50,
        embed_project_1_tpm=25000,
        embed_project_2_tpm=30000,
        embed_project_3_tpm=35000,
    )

    pool = EmbeddingProjectPool(settings)
    initial_project = pool.get_active_project()

    requests = []

    async def handler(request):
        requests.append(
            {
                "authorization": request.headers["Authorization"],
                "payload": request.read(),
            }
        )

        if request.headers["Authorization"] == "Bearer key-1":
            return httpx.Response(
                429,
                text=(
                    "You exceeded your current quota, "
                    "please check your plan and billing details."
                ),
            )

        return httpx.Response(
            200,
            json={"data": [{"index": 0, "embedding": [3.0, 4.0]}]},
        )

    client = httpx.AsyncClient(
        transport=httpx.MockTransport(handler),
        base_url="https://test",
    )

    async def switch_to_next_project():
        pool.mark_quota_exhausted(1)
        return pool.get_next_available_project()

    embedder = ApiEmbedder(
        "https://test",
        initial_project.api_key,
        "test-model",
        2,
        client=client,
        requests_per_minute=6000,
        on_quota_exhausted=switch_to_next_project,
    )

    try:
        vectors = await embedder.embed(["TB guideline"])

        assert len(requests) == 2
        assert requests[0]["authorization"] == "Bearer key-1"
        assert requests[1]["authorization"] == "Bearer key-2"

        assert requests[0]["payload"] == requests[1]["payload"]

        assert pool.states[1].quota_exhausted is True
        assert embedder.project_id == 2

        assert vectors[0] == pytest.approx([0.6, 0.8])

    finally:
        await embedder.aclose()
