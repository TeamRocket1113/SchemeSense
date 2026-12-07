"""The display language of the current request (CLAUDE.md rule 14).

`?lang=en|hi|ta` on any API request selects the language of labels, explanation templates and
disclaimers. It never changes a decision: the engine does not read it, rules are never translated
and numbers are formatted by code after the template is chosen.

The language lives in a context variable set by `LanguageMiddleware` (pure ASGI, so it is
visible in sync endpoints run in the thread pool). Streaming responses re-enter the generator
from other contexts; `localized_iter` re-applies the language around every step.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Literal, TypeVar
from urllib.parse import parse_qs

from starlette.types import ASGIApp, Receive, Scope, Send

LANGS: tuple[str, ...] = ("en", "hi", "ta")
Lang = Literal["en", "hi", "ta"]

_LANG: ContextVar[str] = ContextVar("schemesense_lang", default="en")

T = TypeVar("T")


def current_lang() -> str:
    return _LANG.get()


@contextmanager
def use_lang(lang: str) -> Iterator[None]:
    token = _LANG.set(lang if lang in LANGS else "en")
    try:
        yield
    finally:
        _LANG.reset(token)


def localized_iter(it: Iterator[T], lang: str) -> Iterator[T]:
    """Run each step of a generator with `lang` active (for StreamingResponse bodies)."""
    while True:
        with use_lang(lang):
            try:
                item = next(it)
            except StopIteration:
                return
        yield item


def lang_from_query(query_string: bytes) -> str:
    values = parse_qs(query_string.decode("latin-1")).get("lang") or []
    return values[-1] if values and values[-1] in LANGS else "en"


class LanguageMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        with use_lang(lang_from_query(scope.get("query_string", b""))):
            await self.app(scope, receive, send)
