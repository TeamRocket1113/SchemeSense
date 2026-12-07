"""Baseline LLM calls for the evaluation (B2), at temperature 0, non-streaming.

The app's own client (app/chat/llm.py) is not changed; this small client exists because the
baselines need temperature 0 on every provider. Settings come from the same .env variables:
LLM_PROVIDER, LLM_MODEL, LLM_API_KEY, LLM_BASE_URL, LLM_TIMEOUT_S.

`FakeLLM` is for harness tests only. run_systems.py refuses to use it with the real eval/gold folder.
"""

from __future__ import annotations

import time
from dataclasses import dataclass

import httpx

DEFAULT_MODELS = {"anthropic": "claude-sonnet-5-5"}


@dataclass(frozen=True)
class LLMInfo:
    provider: str
    model: str
    reason_unavailable: str | None = None


def configured() -> tuple["BaselineLLM | None", LLMInfo]:
    from app.config import get_settings

    s = get_settings()
    provider = (s.llm_provider or "none").strip().lower()
    model = s.llm_model.strip() or DEFAULT_MODELS.get(provider, "")
    if provider in ("", "none"):
        return None, LLMInfo("none", "", "LLM_PROVIDER is none (no key configured)")
    if provider not in ("anthropic", "gemini", "openai_compatible"):
        return None, LLMInfo(provider, model, f"unknown LLM_PROVIDER {provider!r}")
    if not model:
        return None, LLMInfo(provider, "", "LLM_MODEL is not set")
    if provider != "openai_compatible" and not s.llm_api_key:
        return None, LLMInfo(provider, model, "LLM_API_KEY is not set")
    if provider == "openai_compatible" and not s.llm_base_url:
        return None, LLMInfo(provider, model, "LLM_BASE_URL is not set")
    return BaselineLLM(provider, model, s.llm_api_key, s.llm_base_url, s.llm_timeout_s), LLMInfo(provider, model)


class BaselineLLM:
    def __init__(self, provider: str, model: str, key: str, base_url: str, timeout: float):
        self.provider, self.model, self._key, self._base, self._timeout = (
            provider, model, key, base_url.rstrip("/"), timeout)

    RETRIES = 3          # on 429 / 5xx only; every attempt is counted in `attempts`

    def complete(self, system: str, user: str, max_tokens: int = 800) -> str:
        delay = 2.0
        for attempt in range(1, self.RETRIES + 1):
            try:
                return self._complete_once(system, user, max_tokens)
            except httpx.HTTPStatusError as exc:
                code = exc.response.status_code
                if attempt == self.RETRIES or not (code == 429 or code >= 500):
                    raise
            except httpx.TransportError:
                if attempt == self.RETRIES:
                    raise
            time.sleep(delay)
            delay *= 2
        raise RuntimeError("unreachable")

    def _complete_once(self, system: str, user: str, max_tokens: int) -> str:
        if self.provider == "anthropic":
            r = httpx.post(f"{self._base or 'https://api.anthropic.com'}/v1/messages", timeout=self._timeout,
                           headers={"x-api-key": self._key, "anthropic-version": "2023-06-01"},
                           json={"model": self.model, "max_tokens": max_tokens, "temperature": 0, "system": system,
                                 "messages": [{"role": "user", "content": user}]})
            r.raise_for_status()
            return "".join(b.get("text", "") for b in r.json().get("content", []) if b.get("type") == "text")
        if self.provider == "gemini":
            base = self._base or "https://generativelanguage.googleapis.com/v1beta"
            r = httpx.post(f"{base}/models/{self.model}:generateContent", timeout=self._timeout,
                           headers={"x-goog-api-key": self._key},
                           json={"systemInstruction": {"parts": [{"text": system}]},
                                 "contents": [{"role": "user", "parts": [{"text": user}]}],
                                 "generationConfig": {"temperature": 0, "maxOutputTokens": max_tokens}})
            r.raise_for_status()
            cands = r.json().get("candidates", [])
            return "".join(p.get("text", "") for p in (cands[0].get("content", {}).get("parts", []) if cands else []))
        r = httpx.post(f"{self._base}/chat/completions", timeout=self._timeout,
                       headers={"authorization": f"Bearer {self._key}"},
                       json={"model": self.model, "temperature": 0, "max_tokens": max_tokens,
                             "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]})
        r.raise_for_status()
        return r.json()["choices"][0]["message"]["content"] or ""


class FakeLLM:
    """Deterministic stand-in for harness tests. Its outputs are labelled FAKE in every record."""

    provider = "fake"
    model = "fake-test-llm"

    def complete(self, system: str, user: str, max_tokens: int = 800) -> str:
        if "ELIGIBLE / NOT_ELIGIBLE / CANNOT_TELL" in system:
            return "CANNOT_TELL"
        return "This is a fake answer for harness testing. It states nothing about the scheme."

    # The app's chat pipeline streams; this lets the same object stand in for it (B3 tests).
    name = "fake"

    def stream(self, system, messages, max_tokens: int = 1024):
        yield '{"not_in_source": true}'
