"""On-demand translation with a cache in `translations` (CLAUDE.md rule 14, DATA_DICTIONARY.md).

Cache key: (source_table, source_record_id, source_field, target_language, source_text_hash),
where the hash is the sha256 of the English text, so a changed source never reuses a stale
translation. Every new row is `machine_unreviewed`; a translation the automatic guard rejects is
stored as `rejected` (so it is not requested again) and the official English is shown instead.
Human review (eval/translation_validation.py) is the only way a row becomes `human_reviewed`.

Pipeline: mask figures (⟦Nk⟧) -> mask official terms and scheme names (⟦Gk⟧) -> translate ->
restore figures verbatim and terms as approved renderings -> number guard on the final text.
"""

from __future__ import annotations

import hashlib
import logging
import re
from collections.abc import Sequence
from dataclasses import asdict, dataclass

from sqlalchemy import text
from sqlalchemy.engine import Connection, Engine

from app.db import SCHEMA
from app.i18n import glossary, numguard
from app.i18n.translator import TranslatorError, get_translator

log = logging.getLogger(__name__)

TARGETS = ("hi", "ta")
SOURCE_TABLES = ("scheme_sections", "documents_required", "ui_strings", "explanation_cache")


def source_hash(english: str) -> str:
    return hashlib.sha256(english.encode("utf-8")).hexdigest()


@dataclass(frozen=True, slots=True)
class Translation:
    status: str                    # translated | cached | rejected | unavailable
    translated_text: str | None    # None unless the guard accepted it
    engine: str | None
    quality_status: str | None     # machine_unreviewed | human_reviewed | rejected (None if not stored)
    rejected_reason: str | None = None

    def as_dict(self) -> dict:
        return asdict(self)


_TOKEN = re.compile(r"⟦\s*([NG])\s*(\d+)\s*⟧")


def unmask(translated: str, figures: Sequence[str], terms: Sequence[str]) -> tuple[str, str | None]:
    """Put figures and terms back. Every token must appear exactly once."""
    seen: dict[tuple[str, int], int] = {}

    def sub(m: re.Match[str]) -> str:
        kind, k = m.group(1), int(m.group(2))
        seen[(kind, k)] = seen.get((kind, k), 0) + 1
        pool = figures if kind == "N" else terms
        return pool[k - 1] if 1 <= k <= len(pool) else m.group(0)

    out = _TOKEN.sub(sub, translated)
    expected = {("N", i + 1) for i in range(len(figures))} | {("G", i + 1) for i in range(len(terms))}
    if set(seen) != expected or any(n != 1 for n in seen.values()):
        missing_terms = any(("G", i + 1) not in seen for i in range(len(terms)))
        return out, "term_missing" if missing_terms else "placeholder_mismatch"
    return out, None


def guarded_translate(translator, english: str, lang: str, keep_english: Sequence[str] = ()) -> tuple[str, str | None]:
    """Translate with figures and terms protected. Returns (text, rejected_reason or None)."""
    masked, figs = numguard.mask_figures(english)
    m = glossary.mask_terms(masked, lang, keep_english)
    raw = translator.translate(m.text, lang)
    out, reason = unmask(raw, figs, m.restore)
    if reason is None:
        g = numguard.check(english, out)
        reason = None if g.ok else g.reason
    if reason is None and not out.strip():
        reason = "empty"
    return out, reason


def _lookup(conn: Connection, table: str, record_id: str, field: str, lang: str, h: str):
    return conn.execute(text(
        f"SELECT translated_text, translation_engine, quality_status FROM {SCHEMA}.translations "
        f"WHERE source_table = :t AND source_record_id = :r AND source_field = :f AND target_language = :l "
        f"AND source_text_hash = :h"), {"t": table, "r": record_id, "f": field, "l": lang, "h": h}).one_or_none()


def translate_record(db: Engine, *, source_table: str, record_id: str, field: str, english: str, lang: str,
                     keep_english: Sequence[str] = ()) -> Translation:
    """The cached translation of one English text, translating (and caching) it on first use."""
    if source_table not in SOURCE_TABLES:
        raise ValueError(f"unknown source_table {source_table!r}")
    if lang not in TARGETS:
        raise ValueError(f"unsupported target language {lang!r}")
    h = source_hash(english)
    with db.connect() as conn:
        row = _lookup(conn, source_table, record_id, field, lang, h)
    if row is not None:
        if row.quality_status == "rejected":
            g = numguard.check(english, row.translated_text)
            return Translation("rejected", None, row.translation_engine, "rejected",
                               g.reason or "rejected_by_reviewer")
        return Translation("cached", row.translated_text, row.translation_engine, row.quality_status)

    translator, status = get_translator()
    if translator is None:
        return Translation("unavailable", None, None, None, status.reason)
    try:
        out, reason = guarded_translate(translator, english, lang, keep_english)
    except TranslatorError as exc:
        log.warning("translation failed: %s", exc)   # no source or translated text in logs
        return Translation("unavailable", None, translator.name, None, "translator_error")

    quality = "rejected" if reason else "machine_unreviewed"
    with db.begin() as conn:
        conn.execute(text(
            f"INSERT INTO {SCHEMA}.translations (source_table, source_record_id, source_field, source_text_hash, "
            f"target_language, translated_text, translation_engine, engine_version, glossary_version, quality_status) "
            f"VALUES (:t, :r, :f, :h, :l, :x, :e, :v, :g, :q) "
            f"ON CONFLICT (source_table, source_record_id, source_field, target_language, source_text_hash) DO NOTHING"),
            {"t": source_table, "r": record_id, "f": field, "h": h, "l": lang, "x": out or "-",
             "e": translator.name, "v": translator.version, "g": glossary.version(), "q": quality})
    log.info("translation %s table=%s lang=%s", quality, source_table, lang)
    if reason:
        return Translation("rejected", None, translator.name, "rejected", reason)
    return Translation("translated", out, translator.name, "machine_unreviewed")
