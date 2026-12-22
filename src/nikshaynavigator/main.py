import asyncio
import logging
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI, HTTPException
from fastapi.exceptions import RequestValidationError

from nikshaynavigator.api.errors import (
    http_exception_handler,
    validation_exception_handler,
)
from nikshaynavigator.api.middleware import request_tracking_middleware
from nikshaynavigator.api.routes.chat import load_prompt
from nikshaynavigator.api.routes.chat import router as chat_router
from nikshaynavigator.api.routes.documents import router as documents_router
from nikshaynavigator.api.routes.feedback import router as feedback_router
from nikshaynavigator.api.routes.health import router as health_router
from nikshaynavigator.api.routes.ingest import router as ingest_router
from nikshaynavigator.api.routes.pool_metrics import (
    router as pool_metrics_router,
)
from nikshaynavigator.api.routes.search import router as search_router
from nikshaynavigator.config import get_settings
from nikshaynavigator.db.llm_calls import LlmCallRepository
from nikshaynavigator.db.session import make_engine, make_sessionmaker
from nikshaynavigator.ingest.embed import EmbeddingError, build_embedder
from nikshaynavigator.llm.gateway import build_gateway
from nikshaynavigator.logging_setup import setup_logging

logger = logging.getLogger("nikshaynavigator.api")


def create_app() -> FastAPI:
    settings = get_settings()
    setup_logging()

    engine = make_engine(settings)
    session_factory = make_sessionmaker(engine)

    system_prompt = load_prompt(settings.prompts_dir)

    async def record_llm_call(row: dict) -> None:
        """Persist each LLM call in PostgreSQL."""

        async with session_factory() as session:
            repository = LlmCallRepository(session)
            await repository.record(row)

    gateway = build_gateway(
        settings,
        recorder=record_llm_call,
    )

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.engine = engine
        app.state.session_factory = session_factory
        app.state.gateway = gateway
        app.state.system_prompt = system_prompt

        embedder = None
        app.state.embedder = None
        app.state.embedder_error = None

        try:
            embedder = build_embedder(settings)
            app.state.embedder = embedder
            logger.info("API embedding model initialized")
        except EmbeddingError as error:
            app.state.embedder_error = "No embedding model is configured."
            logger.warning("API search unavailable: %s", error)

        worker = None
        worker_task = None

        try:
            if settings.worker_in_api:
                from arq.worker import create_worker

                from nikshaynavigator.workers.main import WorkerSettings

                worker = create_worker(
                    WorkerSettings,
                    handle_signals=False,
                )

                worker_task = asyncio.create_task(
                    worker.async_run(),
                    name="nikshaynavigator-arq-worker",
                )

                app.state.ingest_worker = worker
                app.state.ingest_worker_task = worker_task

                logger.info("Embedded ingestion worker started")

            yield

        finally:
            if worker is not None:
                await worker.close()

            if worker_task is not None:
                with suppress(asyncio.CancelledError, Exception):
                    await worker_task

            if embedder is not None and hasattr(embedder, "aclose"):
                await embedder.aclose()

            await engine.dispose()

    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description="NTEP guideline-based question answering system",
        lifespan=lifespan,
    )

    app.add_exception_handler(
        HTTPException,
        http_exception_handler,
    )

    app.add_exception_handler(
        RequestValidationError,
        validation_exception_handler,
    )

    app.middleware("http")(request_tracking_middleware)

    app.include_router(health_router)
    app.include_router(documents_router)
    app.include_router(pool_metrics_router)
    app.include_router(chat_router, prefix="/v1")
    app.include_router(feedback_router, prefix="/v1")
    app.include_router(ingest_router, prefix="/v1")
    app.include_router(search_router, prefix="/v1")

    return app


app = create_app()
