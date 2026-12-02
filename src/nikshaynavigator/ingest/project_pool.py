"""Manage embedding project configuration and quota cooldown state."""

import asyncio
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from nikshaynavigator.config import Settings


@dataclass(frozen=True)
class EmbeddingProject:
    project_id: int
    api_key: str
    rpm: float
    tpm: int


@dataclass
class ProjectState:
    cooldown_until: float = 0.0
    rate_limit_events: int = 0
    quota_exhausted: bool = False


class EmbeddingProjectPool:
    """Track configured projects and their independent cooldown states."""

    def __init__(
        self,
        settings: Settings,
        *,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ):
        self.clock = clock
        self.sleep = sleep

        self.projects = {
            1: EmbeddingProject(
                1,
                settings.embed_api_key_1,
                settings.embed_project_1_rpm,
                settings.embed_project_1_tpm,
            ),
            2: EmbeddingProject(
                2,
                settings.embed_api_key_2,
                settings.embed_project_2_rpm,
                settings.embed_project_2_tpm,
            ),
            3: EmbeddingProject(
                3,
                settings.embed_api_key_3,
                settings.embed_project_3_rpm,
                settings.embed_project_3_tpm,
            ),
        }

        self.active_project_id = settings.embed_active_key
        self.states = {key: ProjectState() for key in self.projects}

        if self.active_project_id not in self.projects:
            raise ValueError("Invalid active embedding project ID")

        for project in self.projects.values():
            if project.rpm <= 0 or project.tpm <= 0:
                raise ValueError("Project RPM and TPM limits must be positive")

    def get_active_project(self) -> EmbeddingProject:
        project = self.projects[self.active_project_id]

        if not project.api_key:
            raise ValueError(
                f"API key for embedding project {self.active_project_id} is missing"
            )

        return project

    def mark_quota_exhausted(self, project_id: int) -> None:
        """Mark a project as exhausted for the current process."""
        self.states[project_id].quota_exhausted = True

    def get_next_available_project(self) -> EmbeddingProject:
        """Select the next configured project that is not exhausted or cooling down."""
        project_ids = [
            *range(self.active_project_id, len(self.projects) + 1),
            *range(1, self.active_project_id),
        ]

        for project_id in project_ids:
            project = self.projects[project_id]
            state = self.states[project_id]

            if not project.api_key or state.quota_exhausted:
                continue

            if self.is_available(project_id):
                self.active_project_id = project_id
                return project

        raise RuntimeError("All embedding projects are unavailable or exhausted")

    def record_rate_limit(
        self,
        project_id: int,
        retry_after: float,
    ) -> None:
        """Record a 429 cooldown for the affected project."""
        retry_after = max(retry_after, 0)

        state = self.states[project_id]
        state.rate_limit_events += 1
        state.cooldown_until = max(
            state.cooldown_until,
            self.clock() + retry_after,
        )

    def cooldown_remaining(self, project_id: int) -> float:
        """Return remaining cooldown seconds."""
        return max(
            0.0,
            self.states[project_id].cooldown_until - self.clock(),
        )

    def is_available(self, project_id: int) -> bool:
        """Check whether a project is available."""
        state = self.states[project_id]

        return (
            not state.quota_exhausted
            and bool(self.projects[project_id].api_key)
            and self.cooldown_remaining(project_id) == 0
        )

    async def wait_until_available(self, project_id: int) -> None:
        """Wait until the selected project cooldown expires."""
        while True:
            if self.states[project_id].quota_exhausted:
                raise RuntimeError(f"Embedding project {project_id} quota is exhausted")

            remaining = self.cooldown_remaining(project_id)

            if remaining <= 0:
                return

            await self.sleep(remaining)

    def status(self) -> dict[int, dict[str, float | int | bool]]:
        """Return a safe status snapshot without exposing API keys."""
        return {
            project_id: {
                "available": self.is_available(project_id),
                "cooldown_seconds": round(self.cooldown_remaining(project_id), 2),
                "rate_limit_events": state.rate_limit_events,
                "quota_exhausted": state.quota_exhausted,
            }
            for project_id, state in self.states.items()
        }
