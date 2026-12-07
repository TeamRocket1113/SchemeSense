"""Scheme-name retriever: ranks schemes that the query names.

Questions often name the scheme they are about ("the Pragati scholarship", "the Saksham
scholarship", "the GATE/GPAT PG scholarship"), and the scheme's own sections may say little more
than the generic words around that name, so neither full-text nor vector search ranks it first.

A query is taken to name a scheme only on one of two cues, so that descriptive queries ("braille
devices for visually impaired people") are left to the other retrievers:
- it spells out (almost) the whole name, or
- it uses the name's own "<word> <scheme noun>" pair, e.g. "Saksham scholarship" or
  "Pre-Matric Scholarship", where <word> is distinctive among scheme names. Descriptive
  queries put the noun first ("scholarship for postgraduate students") and do not match.

Qualifying schemes are ranked by how much of the query the name explains, weighting words by
how rare they are among all scheme names (IDF), damped by how much of the name the query spells
out. Deterministic and in memory; fused with the keyword and vector rankings (hybrid.py).
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from functools import lru_cache

from app.schemes.catalog import Catalog

MAX_NAME_HITS = 30
# A word counts as distinctive when it appears in fewer than this share of scheme names.
DISTINCTIVE_SHARE = 0.02
# A name counts as spelled out when the query holds this share of its IDF mass (3+ words).
FULL_NAME_COVERAGE = 0.9
# Ranking key: matched IDF mass x coverage ** COV_EXP.
COV_EXP = 0.5

# Words that end a scheme's name ("... scholarship", "... yojana").
NOUNS = frozenset({"schola", "scheme", "yojana", "yojna", "fellow", "pensio", "progra", "missio", "abhiya",
                   "award", "stipen", "freesh", "incent"})
_STOP = frozenset("""
a an the of for to in on at by with from and or is are was were be am do does did can could will would should
i me my we our you your it its this that these those what which who whom when where why how much many any some
all about tell give get please under
""".split())
_TOKEN = re.compile(r"[a-z0-9]+")
_PHRASES = ((re.compile(r"\bpost[\s-]+graduat"), "postgraduat"), (re.compile(r"\bunder[\s-]+graduat"), "undergraduat"),
            (re.compile(r"\bpre[\s-]+matric"), "prematric"), (re.compile(r"\bpost[\s-]+matric"), "postmatric"),
            (re.compile(r"\bph\.?\s?d\b"), "phd"), (re.compile(r"\bdivyang\w*"), "disabilities"),
            (re.compile(r"\bschemes\b"), "scheme"))
_ALIASES = {"pg": "postgr", "ug": "underg", "disabled": "disabi", "handicapped": "disabi", "yojna": "yojana"}


def sequence(s: str) -> tuple[str, ...]:
    """Content words in order, as 6-character stems (stop words, digits and 1-letter words removed)."""
    s = s.lower().replace("&", " and ")
    for rx, rep in _PHRASES:
        s = rx.sub(rep, s)
    out = []
    for w in _TOKEN.findall(s):
        if w in _STOP or len(w) < 2 or w.isdigit():
            continue
        out.append(_ALIASES.get(w, w)[:6])
    return tuple(out)


def tokens(s: str) -> frozenset[str]:
    """Words that identify a name: the content words other than the scheme nouns."""
    return frozenset(sequence(s)) - NOUNS


def _pairs(seq: tuple[str, ...]) -> frozenset[tuple[str, str]]:
    """("<word>", "<scheme noun>") pairs: a word directly before a scheme noun."""
    return frozenset((a, b) for a, b in zip(seq, seq[1:]) if b in NOUNS and a not in NOUNS)


@dataclass(frozen=True, slots=True)
class _Name:
    scheme_id: str
    words: frozenset[str]
    pairs: frozenset[tuple[str, str]]


@dataclass(frozen=True, slots=True)
class _Index:
    names: tuple[_Name, ...]
    idf: dict[str, float]
    distinctive: float


@lru_cache(maxsize=2)
def _index(catalog: Catalog) -> _Index:
    # State and UT names are common in titles and are handled by the state filter, not here.
    state_words = frozenset(w for m in catalog.schemes.values() for w in sequence(m.state or ""))
    names = []
    df: dict[str, int] = {}
    for sid, m in catalog.schemes.items():
        seq = tuple(w for w in sequence(m.scheme_name) if w not in state_words)
        words = frozenset(seq) - NOUNS
        if not words:
            continue
        names.append(_Name(sid, words, _pairs(seq)))
        for w in words:
            df[w] = df.get(w, 0) + 1
    n = len(names)
    idf = {w: math.log((n + 1) / (c + 0.5)) for w, c in df.items()}
    return _Index(tuple(names), idf, math.log((n + 1) / (n * DISTINCTIVE_SHARE + 0.5)))


def name_ranking(catalog: Catalog, q: str, scheme_ids: list[str] | None = None) -> list[tuple[str, float]]:
    """[(scheme_id, coverage)] for schemes the query names (see module docstring), best first.

    coverage = IDF mass of the name's words present in the query / IDF mass of the whole name."""
    seq = sequence(q)
    if not seq:
        return []
    ix = _index(catalog)
    words = frozenset(seq) - NOUNS
    named_pairs = {p for p in _pairs(seq) if ix.idf.get(p[0], 0.0) >= ix.distinctive}
    allowed = set(scheme_ids) if scheme_ids is not None else None
    scored = []
    for nm in ix.names:
        if allowed is not None and nm.scheme_id not in allowed:
            continue
        matched = nm.words & words
        if not matched:
            continue
        got = sum(ix.idf[w] for w in matched)
        cov = got / sum(ix.idf[w] for w in nm.words)
        spelled_out = cov >= FULL_NAME_COVERAGE and len(matched) >= 3
        if spelled_out or (nm.pairs & named_pairs):
            scored.append((-round(got * cov ** COV_EXP, 6), -cov, nm.scheme_id, cov))
    scored.sort()
    return [(sid, cov) for _g, _c, sid, cov in scored[:MAX_NAME_HITS]]
