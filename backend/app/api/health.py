from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import SCHEMA, get_session
from app.eligibility.service import engine_loaded
from app.models import DATA_TABLES
from app.search.embedder import status as embedder_status

router = APIRouter(prefix="/api", tags=["health"])


class EmbeddingsStatus(BaseModel):
    model: str
    rows: int | None
    query_model_state: str          # not_loaded | loading | ready | unavailable
    query_model_reason: str | None  # why search is keyword-only, when it is
    search_mode: Literal["hybrid", "keyword_only"]


class Health(BaseModel):
    db: Literal["ok", "error"]
    error: str | None = None
    counts: dict[str, int]
    engine_loaded: bool
    embeddings: EmbeddingsStatus
    llm_provider: str
    translator: str
    translation: dict[str, str | bool | None]


@router.get("/health", response_model=Health)
def health(session: Session = Depends(get_session)) -> Health:
    settings = get_settings()
    st = embedder_status()
    counts: dict[str, int] = {}
    emb_rows: int | None = None
    db_state: Literal["ok", "error"] = "ok"
    error: str | None = None
    try:
        # Table names come from a fixed tuple, never from the request.
        union = " UNION ALL ".join(
            f"SELECT '{t}' AS tbl, count(*) AS n FROM {SCHEMA}.{t}" for t in DATA_TABLES
        )
        counts = {row.tbl: int(row.n) for row in session.execute(text(union))}
        emb_rows = session.execute(
            text(f"SELECT count(*) FROM {SCHEMA}.scheme_embeddings WHERE model_name = :m"),
            {"m": settings.embedding_model},
        ).scalar_one()
    except SQLAlchemyError as exc:
        db_state = "error"
        error = type(exc).__name__
    return Health(
        db=db_state,
        error=error,
        counts=counts,
        engine_loaded=engine_loaded(),
        embeddings=EmbeddingsStatus(
            model=settings.embedding_model, rows=emb_rows, query_model_state=st.state,
            query_model_reason=st.reason,
            search_mode="hybrid" if st.state == "ready" and (emb_rows or 0) > 0 else "keyword_only"),
        llm_provider=settings.llm_provider,
        translator=settings.translator,
        translation=_translation_status(),
    )


def _translation_status() -> dict[str, str | bool | None]:
    from app.i18n import glossary
    from app.i18n.translator import get_translator
    _, st = get_translator()
    return {"engine": st.engine, "available": st.available, "reason": st.reason,
            "glossary_version": glossary.version()}
