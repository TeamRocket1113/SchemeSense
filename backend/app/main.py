import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from sqlalchemy.exc import SQLAlchemyError
from starlette.types import ASGIApp, Receive, Scope, Send

from app.api import (
    chat, eligibility, graph, health, household, life_events, meta, scholarships, schemes, search, translate,
)
from app.config import get_settings
from app.eligibility.service import load_engine
from app.i18n.context import LanguageMiddleware
from app.logging import RequestLogMiddleware, configure_logging
from app.search.embedder import start_background_load

class GZipExceptStreams:
    """Gzip JSON responses, but never the chat event stream.

    Evaluate responses carry every condition row (~4 MB of JSON for one state); gzip cuts that ~10x.
    Starlette's GZipMiddleware would also compress /api/chat's text/event-stream, holding tokens
    back in the compressor, so that path bypasses it.

    Level 4, not Starlette's default 9: on a 4.8 MB evaluate body level 9 took ~127 ms and level 4
    ~29 ms, for 407 kB instead of 362 kB (measured in Phase 12; see eval/reports/perf.md).
    """

    STREAM_PATHS = frozenset({"/api/chat"})
    COMPRESS_LEVEL = 4

    def __init__(self, app: ASGIApp) -> None:
        self.app = app
        self.gzip = GZipMiddleware(app, minimum_size=1024, compresslevel=self.COMPRESS_LEVEL)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and scope["path"] in self.STREAM_PATHS:
            await self.app(scope, receive, send)
        else:
            await self.gzip(scope, receive, send)


settings = get_settings()
configure_logging(settings.log_level)
log = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    # Condition trees are immutable: load them once. If the DB is not seeded yet, keep serving
    # /api/health (it reports engine_loaded=false) instead of crashing.
    try:
        load_engine()
    except SQLAlchemyError as exc:
        log.error("eligibility engine not loaded: %s", type(exc).__name__)
    # The query embedding model (~1 GB) loads in the background; until it is ready, or if it
    # cannot be loaded, /api/search runs keyword-only and says so.
    start_background_load()
    yield


app = FastAPI(
    lifespan=lifespan,
    title="SchemeSense API",
    description="Explainable eligibility and application readiness for Indian government schemes.",
    version="0.1.0",
)
app.add_middleware(RequestLogMiddleware)
app.add_middleware(GZipExceptStreams)
app.add_middleware(LanguageMiddleware)   # ?lang=en|hi|ta: display language of labels and templates
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)
app.include_router(health.router)
app.include_router(eligibility.router)
app.include_router(schemes.router)
app.include_router(search.router)
app.include_router(chat.router)
app.include_router(household.router)
app.include_router(life_events.router)
app.include_router(scholarships.router)
app.include_router(graph.router)
app.include_router(meta.router)
app.include_router(translate.router)
