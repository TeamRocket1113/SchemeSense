"""Pluggable machine translator (CLAUDE.md section 6: Bhashini if configured, else the LLM).

TRANSLATOR = auto | bhashini | llm | none
  auto      Bhashini when its three settings are present, else the configured LLM, else none.
  bhashini  ULCA pipeline API (BHASHINI_USER_ID, BHASHINI_API_KEY, BHASHINI_PIPELINE_ID).
  llm       the provider in LLM_PROVIDER (app.chat.llm).
  none      no machine translation: the official English text is shown.

A translator only ever receives scheme text (or verified chat claims built from scheme text)
with figures and official terms already replaced by placeholders. Profile values are never sent.
Requests and replies are never logged.
"""

from __future__ import annotations

import logging
import threading
from dataclasses import dataclass
from typing import Protocol

import httpx

from app.chat.llm import LLMError, Message, complete, get_llm
from app.config import get_settings

log = logging.getLogger(__name__)

LANGUAGE_NAMES = {"hi": "Hindi", "ta": "Tamil"}


class TranslatorError(RuntimeError):
    """Any translator failure. The message never contains source or translated text."""


class Translator(Protocol):
    name: str          # stored as translations.translation_engine, e.g. "bhashini", "llm:anthropic"
    version: str       # stored as translations.engine_version

    def translate(self, text: str, target_language: str) -> str: ...


@dataclass(frozen=True, slots=True)
class TranslatorStatus:
    engine: str            # bhashini | llm | none
    available: bool
    reason: str | None


# ----------------------------------------------------------------------------------- Bhashini
class BhashiniTranslator:
    """Bhashini ULCA inference: one config call per target language (cached), then compute calls."""

    name = "bhashini"
    CONFIG_URL = "https://meity-auth.ulcacontrib.org/ulca/apis/v0/model/getModelsPipeline"

    def __init__(self, user_id: str, api_key: str, pipeline_id: str, timeout: float):
        self._user, self._key, self._pipeline, self._timeout = user_id, api_key, pipeline_id, timeout
        self._endpoints: dict[str, tuple[str, str, str, str]] = {}
        self._lock = threading.Lock()
        self.version = f"pipeline:{pipeline_id}"

    def _config(self, lang: str) -> tuple[str, str, str, str]:
        with self._lock:
            if lang in self._endpoints:
                return self._endpoints[lang]
        body = {"pipelineTasks": [{"taskType": "translation",
                                   "config": {"language": {"sourceLanguage": "en", "targetLanguage": lang}}}],
                "pipelineRequestConfig": {"pipelineId": self._pipeline}}
        try:
            r = httpx.post(self.CONFIG_URL, json=body, timeout=self._timeout,
                           headers={"userID": self._user, "ulcaApiKey": self._key})
        except httpx.HTTPError as exc:
            raise TranslatorError(f"bhashini config failed: {type(exc).__name__}") from None
        if r.status_code != 200:
            raise TranslatorError(f"bhashini config returned HTTP {r.status_code}")
        try:
            d = r.json()
            ep = d["pipelineInferenceAPIEndPoint"]
            service_id = d["pipelineResponseConfig"][0]["config"][0]["serviceId"]
            got = (ep["callbackUrl"], ep["inferenceApiKey"]["name"], ep["inferenceApiKey"]["value"], service_id)
        except (KeyError, IndexError, TypeError, ValueError):
            raise TranslatorError("bhashini config response not understood") from None
        with self._lock:
            self._endpoints[lang] = got
        return got

    def translate(self, text: str, target_language: str) -> str:
        url, header, key, service_id = self._config(target_language)
        body = {"pipelineTasks": [{"taskType": "translation", "config": {
                    "language": {"sourceLanguage": "en", "targetLanguage": target_language},
                    "serviceId": service_id}}],
                "inputData": {"input": [{"source": text}]}}
        try:
            r = httpx.post(url, json=body, headers={header: key}, timeout=self._timeout)
        except httpx.HTTPError as exc:
            raise TranslatorError(f"bhashini compute failed: {type(exc).__name__}") from None
        if r.status_code != 200:
            raise TranslatorError(f"bhashini compute returned HTTP {r.status_code}")
        try:
            return r.json()["pipelineResponse"][0]["output"][0]["target"]
        except (KeyError, IndexError, TypeError, ValueError):
            raise TranslatorError("bhashini compute response not understood") from None


# ---------------------------------------------------------------------------------------- LLM
_SYSTEM = (
    "You translate official Indian government scheme text from English into {language}.\n"
    "Rules:\n"
    "- Output only the translation, with no notes, quotes or explanations.\n"
    "- Tokens like ⟦N1⟧ or ⟦G2⟧ stand for figures and official terms. Copy every token exactly once, "
    "unchanged, at the matching place. Never translate, renumber, drop or add a token.\n"
    "- Do not add, remove or change any fact, condition, number, date or link. Do not summarise.\n"
    "- Keep line breaks and list markers.\n"
    "- Use plain, formal {language} that an applicant can understand."
)


class LLMTranslator:
    def __init__(self) -> None:
        llm, status = get_llm()
        if llm is None:
            raise TranslatorError(status.reason or "no LLM configured")
        self._llm = llm
        self.name = f"llm:{llm.name}"
        self.version = llm.model

    def translate(self, text: str, target_language: str) -> str:
        system = _SYSTEM.format(language=LANGUAGE_NAMES[target_language])
        try:
            return complete(self._llm, system, [Message("user", text)],
                            max_tokens=min(4000, 200 + 3 * len(text))).strip()
        except LLMError as exc:
            raise TranslatorError(str(exc)) from None


# ------------------------------------------------------------------------------------ factory
_override: tuple[Translator | None, TranslatorStatus] | None = None
_lock = threading.Lock()


def _bhashini_settings() -> tuple[str, str, str] | None:
    s = get_settings()
    vals = (s.bhashini_user_id.strip(), s.bhashini_api_key.strip(), s.bhashini_pipeline_id.strip())
    return vals if all(vals) else None


def _from_settings() -> tuple[Translator | None, TranslatorStatus]:
    s = get_settings()
    choice = (s.translator or "auto").strip().lower()
    if choice == "none":
        return None, TranslatorStatus("none", False, "TRANSLATOR is none")
    if choice in ("auto", "bhashini"):
        b = _bhashini_settings()
        if b is not None:
            return BhashiniTranslator(*b, timeout=s.llm_timeout_s), TranslatorStatus("bhashini", True, None)
        if choice == "bhashini":
            return None, TranslatorStatus("bhashini", False, "BHASHINI_USER_ID, BHASHINI_API_KEY and "
                                                             "BHASHINI_PIPELINE_ID must all be set")
    if choice in ("auto", "llm"):
        try:
            return LLMTranslator(), TranslatorStatus("llm", True, None)
        except TranslatorError as exc:
            return None, TranslatorStatus("llm" if choice == "llm" else "none", False, str(exc))
    return None, TranslatorStatus(choice, False, f"unknown TRANSLATOR {choice!r}")


def get_translator() -> tuple[Translator | None, TranslatorStatus]:
    with _lock:
        if _override is not None:
            return _override
    return _from_settings()


def set_for_tests(tr: Translator | None, status: TranslatorStatus | None = None) -> None:
    """Install a fake translator (tests only); `set_for_tests(None)` restores the configured one."""
    global _override
    with _lock:
        if tr is None and status is None:
            _override = None
        else:
            _override = (tr, status or TranslatorStatus(getattr(tr, "name", "fake"), tr is not None, None))
