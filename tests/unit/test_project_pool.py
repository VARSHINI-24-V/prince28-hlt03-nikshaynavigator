from types import SimpleNamespace

import pytest

from nikshaynavigator.ingest.project_pool import EmbeddingProjectPool


@pytest.fixture
def settings():
    return SimpleNamespace(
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


def test_pool_loads_three_projects(settings):
    pool = EmbeddingProjectPool(settings)

    assert len(pool.projects) == 3
    assert pool.get_active_project().project_id == 1


def test_project_has_independent_configuration(settings):
    pool = EmbeddingProjectPool(settings)

    assert pool.projects[1].rpm == 30
    assert pool.projects[2].rpm == 40
    assert pool.projects[3].rpm == 50


def test_missing_api_key_raises_error(settings):
    settings.embed_api_key_1 = ""
    pool = EmbeddingProjectPool(settings)

    with pytest.raises(ValueError, match="API key"):
        pool.get_active_project()


def test_rate_limit_records_project_cooldown(settings):
    pool = EmbeddingProjectPool(settings)

    pool.record_rate_limit(1, 30)

    assert not pool.is_available(1)
    assert pool.is_available(2)
    assert pool.is_available(3)


def test_cooldown_does_not_shorten(settings):
    pool = EmbeddingProjectPool(settings)

    pool.record_rate_limit(1, 30)
    previous = pool.states[1].cooldown_until

    pool.record_rate_limit(1, 5)

    assert pool.states[1].cooldown_until >= previous


def test_status_does_not_expose_api_keys(settings):
    pool = EmbeddingProjectPool(settings)

    status = pool.status()

    assert len(status) == 3
    assert "api_key" not in str(status).lower()
    assert status[1]["available"] is True


@pytest.mark.asyncio
async def test_wait_until_available_waits_for_cooldown(settings):
    current_time = 100.0
    waited = []

    def clock():
        return current_time

    async def fake_sleep(delay):
        nonlocal current_time
        waited.append(delay)
        current_time += delay

    pool = EmbeddingProjectPool(
        settings,
        clock=clock,
        sleep=fake_sleep,
    )

    pool.record_rate_limit(1, 5)

    await pool.wait_until_available(1)

    assert waited == [5]
    assert pool.is_available(1)


@pytest.mark.asyncio
async def test_wait_does_not_affect_other_projects(settings):
    current_time = 100.0

    def clock():
        return current_time

    async def fake_sleep(delay):
        nonlocal current_time
        current_time += delay

    pool = EmbeddingProjectPool(
        settings,
        clock=clock,
        sleep=fake_sleep,
    )

    pool.record_rate_limit(1, 10)

    assert not pool.is_available(1)
    assert pool.is_available(2)

    await pool.wait_until_available(1)

    assert pool.is_available(1)
    assert pool.is_available(2)


@pytest.mark.asyncio
async def test_wait_returns_immediately_when_available(settings):
    waited = []

    async def fake_sleep(delay):
        waited.append(delay)

    pool = EmbeddingProjectPool(
        settings,
        sleep=fake_sleep,
    )

    await pool.wait_until_available(1)

    assert waited == []
