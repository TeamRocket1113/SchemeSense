"""Pluggable LLM client (LLM_PROVIDER = none | anthropic | gemini | openai_compatible).

The LLM never decides eligibility (rule 3). The chat uses it for three narrow jobs only:
classifying an intent the rules could not place, rephrasing engine output with numbers held in
placeholders, and drafting cited claims from retrieved passages, which the deterministic guard
then checks. Every caller has a rule-based path for when no provider is configured or a call
fails.

Plain HTTP via httpx (no vendor SDKs). Prompts and replies are never logged.
"""

from __future__ import annotations

import json
import logging
import threading
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from typing import Protocol

import httpx

from app.config import get_settings

log = logging.getLogger(__name__)

DEFAULT_MODELS = {"anthropic": "claude-sonnet-5-5"}
PROVIDERS = ("anthropic", "gemini", "openai_compatible")


@dataclass(frozen=True, slots=True)
class Message:
    role: str      # "user" | "assistant"
    content: str


class LLMError(RuntimeError):
    """Any provider failure. The message never contains prompt or reply text."""


class LLM(Protocol):
    name: str
    model: str

    def stream(self, system: str, messages: Sequence[Message], max_tokens: int = 1024) -> Iterator[str]:
        """Yield text chunks of the reply."""
        ...


def complete(llm: LLM, system: str, messages: Sequence[Message], max_tokens: int = 1024) -> str:
    return "".join(llm.stream(system, messages, max_tokens))


def _sse_data(resp: httpx.Response) -> Iterator[str]:
    for line in resp.iter_lines():
        if line.startswith("data:"):
            yield line[5:].strip()


class _HttpLLM:
    name = ""

    def __init__(self, model: str, api_key: str, base_url: str, timeout: float):
        self.model, self._key, self._base, self._timeout = model, api_key, base_url.rstrip("/"), timeout

    def _post_stream(self, url: str, headers: dict[str, str], body: dict) -> Iterator[str]:
        try:
            with httpx.stream("POST", url, headers=headers, json=body, timeout=self._timeout) as resp:
                if resp.status_code != 200:
                    raise LLMError(f"{self.name} returned HTTP {resp.status_code}")
                yield from _sse_data(resp)
        except httpx.HTTPError as exc:
            raise LLMError(f"{self.name} request failed: {type(exc).__name__}") from None


class AnthropicLLM(_HttpLLM):
    name = "anthropic"

    def stream(self, system: str, messages: Sequence[Message], max_tokens: int = 1024) -> Iterator[str]:
        url = f"{self._base or 'https://api.anthropic.com'}/v1/messages"
        headers = {"x-api-key": self._key, "anthropic-version": "2023-06-01", "content-type": "application/json"}
        body = {"model": self.model, "max_tokens": max_tokens, "system": system, "stream": True,
                "messages": [{"role": m.role, "content": m.content} for m in messages]}
        for data in self._post_stream(url, headers, body):
            try:
                ev = json.loads(data)
            except json.JSONDecodeError:
                continue
            if ev.get("type") == "content_block_delta" and ev.get("delta", {}).get("type") == "text_delta":
                yield ev["delta"].get("text", "")
            elif ev.get("type") == "error":
                raise LLMError("anthropic stream returned an error event")


class GeminiLLM(_HttpLLM):
    name = "gemini"

    def stream(self, system: str, messages: Sequence[Message], max_tokens: int = 1024) -> Iterator[str]:
        base = self._base or "https://generativelanguage.googleapis.com/v1beta"
        url = f"{base}/models/{self.model}:streamGenerateContent?alt=sse"
        headers = {"x-goog-api-key": self._key, "content-type": "application/json"}
        body = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "model" if m.role == "assistant" else "user", "parts": [{"text": m.content}]}
                         for m in messages],
            "generationConfig": {"maxOutputTokens": max_tokens, "temperature": 0},
        }
        for data in self._post_stream(url, headers, body):
            try:
                ev = json.loads(data)
            except json.JSONDecodeError:
                continue
            for cand in ev.get("candidates", [])[:1]:
                for part in cand.get("content", {}).get("parts", []):
                    yield part.get("text", "")


class OpenAICompatibleLLM(_HttpLLM):
    name = "openai_compatible"

    def stream(self, system: str, messages: Sequence[Message], max_tokens: int = 1024) -> Iterator[str]:
        url = f"{self._base}/chat/completions"
        headers = {"authorization": f"Bearer {self._key}", "content-type": "application/json"}
        body = {"model": self.model, "stream": True, "temperature": 0, "max_tokens": max_tokens,
                "messages": [{"role": "system", "content": system}]
                + [{"role": m.role, "content": m.content} for m in messages]}
        for data in self._post_stream(url, headers, body):
            if data == "[DONE]":
                return
            try:
                ev = json.loads(data)
            except json.JSONDecodeError:
                continue
            for ch in ev.get("choices", [])[:1]:
                yield (ch.get("delta") or {}).get("content") or ""


@dataclass(frozen=True, slots=True)
class LLMStatus:
    provider: str
    model: str | None
    available: bool
    reason: str | None


_lock = threading.Lock()
_override: tuple[LLM | None, LLMStatus] | None = None


def _from_settings() -> tuple[LLM | None, LLMStatus]:
    s = get_settings()
    provider = (s.llm_provider or "none").strip().lower()
    if provider in ("", "none"):
        return None, LLMStatus("none", None, False, "no LLM provider configured")
    if provider not in PROVIDERS:
        return None, LLMStatus(provider, None, False, f"unknown LLM_PROVIDER {provider!r}")
    model = s.llm_model.strip() or DEFAULT_MODELS.get(provider, "")
    if not model:
        return None, LLMStatus(provider, None, False, "LLM_MODEL is not set")
    if not s.llm_api_key and provider != "openai_compatible":
        return None, LLMStatus(provider, model, False, "LLM_API_KEY is not set")
    if provider == "openai_compatible" and not s.llm_base_url:
        return None, LLMStatus(provider, model, False, "LLM_BASE_URL is not set")
    cls = {"anthropic": AnthropicLLM, "gemini": GeminiLLM, "openai_compatible": OpenAICompatibleLLM}[provider]
    return cls(model, s.llm_api_key, s.llm_base_url, s.llm_timeout_s), LLMStatus(provider, model, True, None)


def get_llm() -> tuple[LLM | None, LLMStatus]:
    with _lock:
        if _override is not None:
            return _override
    return _from_settings()


def set_for_tests(llm: LLM | None, status: LLMStatus | None = None) -> None:
    """Install a fake provider (tests only); `set_for_tests(None)` restores the configured one."""
    global _override
    with _lock:
        if llm is None and status is None:
            _override = None
        else:
            _override = (llm, status or LLMStatus(getattr(llm, "name", "fake"), getattr(llm, "model", None),
                                                  llm is not None, None))
