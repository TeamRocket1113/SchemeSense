"""Multilingual sentence embeddings (intfloat/multilingual-e5-base) for passages and queries.

E5 models expect a role prefix: passages are embedded as "passage: <text>", queries as
"query: <text>". Vectors are L2-normalised, so cosine distance in pgvector is the ranking metric.

The model is optional at runtime. When sentence-transformers is not installed or the model
cannot be downloaded (and is not cached), `status()` says why and search runs keyword-only.
No vector is ever invented to fill the gap.
"""

from __future__ import annotations

import logging
import threading
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

from app.config import get_settings

log = logging.getLogger(__name__)

PASSAGE_PREFIX = "passage: "
QUERY_PREFIX = "query: "
MAX_SEQ_LENGTH = 512  # the model's limit; longer passages are truncated by the tokenizer

State = Literal["not_loaded", "loading", "ready", "unavailable"]


@dataclass(frozen=True)
class EmbedderStatus:
    state: State
    model_name: str
    model_version: str | None = None  # Hugging Face snapshot (commit) the weights came from
    reason: str | None = None


class Embedder:
    """Wraps a SentenceTransformer loaded from a pinned local snapshot."""

    def __init__(self, model: Any, model_name: str, model_version: str | None):
        self._model = model
        self.model_name = model_name
        self.model_version = model_version
        self.dim = int(model.get_sentence_embedding_dimension())

    def encode_passages(self, texts: list[str], batch_size: int = 32) -> Any:
        return self._model.encode([PASSAGE_PREFIX + t for t in texts], batch_size=batch_size,
                                  normalize_embeddings=True, convert_to_numpy=True, show_progress_bar=False)

    def encode_query(self, text: str) -> list[float]:
        vec = self._model.encode([QUERY_PREFIX + text], normalize_embeddings=True, convert_to_numpy=True,
                                 show_progress_bar=False)[0]
        return [float(x) for x in vec]


def load_embedder(model_name: str | None = None, *, allow_download: bool = True) -> Embedder:
    """Load the model from the Hugging Face cache (HF_HOME), downloading it if allowed.

    Raises RuntimeError with a readable reason when it cannot be loaded.
    """
    settings = get_settings()
    model_name = model_name or settings.embedding_model
    try:
        from huggingface_hub import snapshot_download
        from sentence_transformers import SentenceTransformer
    except ImportError as exc:  # optional extra "embed" not installed
        raise RuntimeError(f"sentence-transformers is not installed ({exc.name}); "
                           "install the backend with the 'embed' extra") from exc

    path: str | None = None
    errors: list[str] = []
    for local_only in ((False, True) if allow_download else (True,)):
        try:
            path = snapshot_download(model_name, local_files_only=local_only)
            break
        except Exception as exc:  # network errors, missing cache, unknown repo
            errors.append(f"{'cache' if local_only else 'download'}: {type(exc).__name__}: {str(exc)[:160]}")
    if path is None:
        raise RuntimeError(f"model {model_name} could not be downloaded and is not cached ({'; '.join(errors)})")

    model = SentenceTransformer(path, device="cpu")
    model.max_seq_length = min(model.max_seq_length or MAX_SEQ_LENGTH, MAX_SEQ_LENGTH)
    emb = Embedder(model, model_name, Path(path).name)
    if emb.dim != settings.embedding_dim:
        raise RuntimeError(f"model {model_name} has dimension {emb.dim}, but EMBEDDING_DIM={settings.embedding_dim}")
    return emb


# ------------------------------------------------------------------ process-wide query embedder
_lock = threading.Lock()
_ready = threading.Event()
_embedder: Embedder | None = None
_status = EmbedderStatus("not_loaded", get_settings().embedding_model)


def _load_into_process() -> None:
    global _embedder, _status
    name = get_settings().embedding_model
    try:
        emb = load_embedder(name)
        emb.encode_query("warm-up")  # first call allocates; keep it out of request latency
        _embedder, _status = emb, EmbedderStatus("ready", name, emb.model_version)
        log.info("query embedder ready: %s (%s)", name, emb.model_version)
    except Exception as exc:  # never crash the API: search falls back to keyword-only
        _embedder, _status = None, EmbedderStatus("unavailable", name, reason=str(exc)[:400])
        log.warning("query embedder unavailable, search is keyword-only: %s", _status.reason)
    finally:
        _ready.set()


def start_background_load() -> None:
    """Load the query model in a daemon thread so API start-up is not blocked (idempotent)."""
    global _status
    with _lock:
        if _status.state != "not_loaded":
            return
        _status = EmbedderStatus("loading", get_settings().embedding_model)
    threading.Thread(target=_load_into_process, name="embedder-load", daemon=True).start()


def wait_until_loaded(timeout: float | None = None) -> bool:
    return _ready.wait(timeout)


def status() -> EmbedderStatus:
    return _status


def get_query_embedder() -> Embedder | None:
    return _embedder


@lru_cache(maxsize=1024)
def embed_query_cached(text: str) -> tuple[float, ...] | None:
    emb = _embedder
    return tuple(emb.encode_query(text)) if emb is not None else None


def set_for_tests(embedder: Embedder | None, state: EmbedderStatus) -> None:
    """Swap the process embedder (tests only: e.g. simulate an unavailable model)."""
    global _embedder, _status
    _embedder, _status = embedder, state
    embed_query_cached.cache_clear()
    _ready.set()
