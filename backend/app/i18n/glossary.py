"""Official-term glossary (Phase 11): terms that must not be translated loosely.

Each term found in the English source is replaced by a placeholder (⟦G1⟧, ...) before machine
translation and restored afterwards as the glossary's approved rendering for the target language
(or the official English term when no rendering is approved). Scheme names passed by the caller
are always restored in English.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Sequence
from dataclasses import dataclass
from functools import cache
from pathlib import Path

GLOSSARY_PATH = Path(__file__).with_name("glossary.json")


@dataclass(frozen=True, slots=True)
class Term:
    term: str
    renderings: dict[str, str | None]

    def rendering(self, lang: str) -> str:
        return self.renderings.get(lang) or self.term


@cache
def _raw() -> bytes:
    return GLOSSARY_PATH.read_bytes()


@cache
def terms() -> tuple[Term, ...]:
    data = json.loads(_raw().decode("utf-8"))
    out = [Term(e["term"], {k: e.get(k) for k in ("hi", "ta")}) for e in data["terms"]]
    return tuple(sorted(out, key=lambda x: -len(x.term)))   # longest first: "Aadhaar card" before "Aadhaar"


@cache
def version() -> str:
    return "glossary-" + hashlib.sha256(_raw()).hexdigest()[:12]


def _pattern(term: str) -> re.Pattern[str]:
    flags = 0 if term.isupper() else re.IGNORECASE   # acronyms match case-sensitively (SC, ST, PAN)
    return re.compile(rf"(?<![\w-]){re.escape(term)}(?![\w-])", flags)


@cache
def _compiled(term: str) -> re.Pattern[str]:
    return _pattern(term)


@dataclass(frozen=True, slots=True)
class Masked:
    text: str
    restore: tuple[str, ...]       # ⟦Gk⟧ -> restore[k-1]
    found: tuple[str, ...]         # glossary terms (and scheme names) present in the source


def mask_terms(text: str, lang: str, keep_english: Sequence[str] = ()) -> Masked:
    """Replace official terms and the given names by ⟦Gk⟧ placeholders."""
    restore: list[str] = []
    found: list[str] = []
    entries = [(n, n) for n in sorted({k for k in keep_english if k and len(k) >= 3}, key=len, reverse=True)]
    entries += [(term.term, term.rendering(lang)) for term in terms()]

    for name, rendering in entries:
        pat = _compiled(name)

        def sub(m: re.Match[str], rendering: str = rendering) -> str:
            restore.append(rendering)
            return f"⟦G{len(restore)}⟧"

        new = pat.sub(sub, text)
        if new != text:
            found.append(name)
            text = new
    return Masked(text, tuple(restore), tuple(found))
