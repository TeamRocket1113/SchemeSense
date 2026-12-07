"""POST /api/chat: a Server-Sent Events stream (CLAUDE.md rules 3, 10, 11).

Events, in order:
  event: meta   data: {intent, intent_source, scheme_id}
  event: token  data: {text}            (zero or more; verified answer text only)
  event: final  data: {answer_markdown, citations, actions, not_in_source, intent, ...}
  event: error  data: {message}         (instead of final, if the request fails mid-stream)

The profile travels only in this POST body; it is not stored and not logged (rule 19).
"""

from __future__ import annotations

import json
import logging
from collections.abc import Iterator
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.i18n.context import localized_iter
from app.chat.llm import Message
from app.chat.pipeline import ChatInput, run
from app.eligibility.engine import EligibilityEngine
from app.eligibility.models import Profile
from app.eligibility.service import get_catalog, get_eligibility_engine
from app.schemes.catalog import Catalog

router = APIRouter(prefix="/api", tags=["chat"])
log = logging.getLogger(__name__)


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ChatMessage(_Strict):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=2000)


class ChatContext(_Strict):
    scheme_id: str | None = Field(None, description="scheme id or slug the user is looking at")
    page: str | None = Field(None, max_length=200)


class ChatRequest(_Strict):
    messages: list[ChatMessage] = Field(min_length=1, max_length=20)
    profile: Profile | None = None
    language: Literal["en", "hi", "ta"] = "en"
    context: ChatContext | None = None

    @field_validator("messages")
    @classmethod
    def _ends_with_user(cls, v: list[ChatMessage]) -> list[ChatMessage]:
        if v[-1].role != "user":
            raise ValueError("the last message must come from the user")
        return v


# Documented shape of the `final` event (OpenAPI only; the stream is text/event-stream).
class Citation(BaseModel):
    n: int
    section_id: str
    scheme_id: str
    scheme_name: str
    section_type: str
    quote: str
    href: str


class ChatAction(BaseModel):
    type: Literal["open_scheme", "open_official", "apply", "view_eligibility", "add_to_checklist",
                  "open_checklist", "run_what_if", "answer_follow_up", "search"]
    label: str
    scheme_id: str | None = None
    slug: str | None = None
    section_id: str | None = None
    url: str | None = None
    href: str | None = None
    attribute: str | None = None
    value: Any = None
    query: str | None = None
    filters: dict[str, Any] | None = None


class ChatFinal(BaseModel):
    answer_markdown: str
    citations: list[Citation]
    actions: list[ChatAction] = Field(max_length=4)
    not_in_source: bool
    intent: Literal["eligibility_for_me", "scheme_fact", "find_schemes", "documents", "how_to_apply", "what_if",
                    "navigation", "smalltalk"]
    intent_source: Literal["rules", "llm", "default"]
    context: dict[str, str | None]
    language: Literal["en", "hi", "ta"]
    answer_language: Literal["en", "hi", "ta"]
    translation: dict[str, Any] | None   # hi/ta only: claims translated vs kept in English
    guard: dict[str, Any] | None
    retrieval: dict[str, Any] | None
    llm: dict[str, Any]
    disclaimers: dict[str, str]


def _sse(event: str, data: dict[str, Any]) -> bytes:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False, default=str)}\n\n".encode("utf-8")


@router.post("/chat", response_class=StreamingResponse,
             responses={200: {"description": "text/event-stream; the `final` event matches ChatFinal",
                              "content": {"text/event-stream": {}}}})
def chat(req: ChatRequest, engine: EligibilityEngine = Depends(get_eligibility_engine),
         catalog: Catalog = Depends(get_catalog)) -> StreamingResponse:
    scheme_id = None
    if req.context and req.context.scheme_id:
        scheme_id = catalog.resolve(req.context.scheme_id)
        if scheme_id is None:
            raise HTTPException(status_code=422, detail="Unknown scheme in context.")
    inp = ChatInput(messages=[Message(m.role, m.content) for m in req.messages], profile=req.profile,
                    language=req.language, scheme_id=scheme_id, page=req.context.page if req.context else None)

    def stream() -> Iterator[bytes]:
        try:
            # The answer language is the request's `language`; every step runs with it active.
            for event, data in localized_iter(run(inp, engine, catalog), req.language):
                yield _sse(event, data)
        except Exception as exc:  # noqa: BLE001 - report, never leak details or request content
            log.error("chat failed: %s", type(exc).__name__)
            yield _sse("error", {"message": "Something went wrong while answering. Please try again."})

    return StreamingResponse(stream(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
