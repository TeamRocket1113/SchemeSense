"""Query understanding for hybrid search: deterministic, no LLM.

1. Keyword normalisation. `search_tsv` is fixed by schema.sql (`to_tsvector('english', ...)`),
   and its default parser splits grouped numbers ("₹6,000" -> '6' '000') and stems British and
   American spellings apart ("unorganised" -> 'unorganis', "unorganized" -> 'unorgan'). The
   query side therefore expands each term into alternatives that can match the stored lexemes:
     - a number of 4+ digits (written "6000" or "6,000" or "2,50,000") also matches its Indian
       and international groupings as a phrase ('6' <-> '000', '2' <-> '50' <-> '000');
     - an -is- spelling also matches the -iz- spelling and vice versa;
     - a solid prefix compound ("postgraduate") also matches the two-word phrase ("post graduate");
     - an acronym also matches as the first part of a slash compound ("GATE" in "GATE/CEED").
   Each term becomes a group "(a | b | ...)"; the AND query joins the groups with &, the OR
   query with |. Both are `to_tsquery('simple', ...)` over already-stemmed lexemes.

2. State named in the query. When a query names exactly one state or UT (in English, or by
   its Hindi or Tamil name from the catalogs) and no state filter was given, search is scoped
   to that state plus Central schemes, and the response says so (`state_from_query`), so the
   UI can show it and the user can turn it off.
"""

from __future__ import annotations

import re
from functools import lru_cache

from sqlalchemy import text
from sqlalchemy.engine import Connection

from app.vocab import STATES

GROUPED_NUMBER = re.compile(r"\d{1,3}(?:,\d{2,3})+(?!\d)")
WORD = re.compile(r"\d{1,3}(?:,\d{2,3})+(?!\d)|\w+")
_ISE = re.compile(r"(?<=[a-z]{3})is(e|ed|es|ing|ation|ations|er|ers)$")
_IZE = re.compile(r"(?<=[a-z]{3})iz(e|ed|es|ing|ation|ations|er|ers)$")
_WEB_SYNTAX = re.compile(r"\"|(^|\s)-\w|\bor\b", re.I)


def _groupings(digits: str) -> list[list[str]]:
    """Comma groupings of a plain number as the parser would split them: Indian and international."""
    if len(digits) < 4:
        return []
    head, last3 = digits[:-3], digits[-3:]
    indian = []
    while len(head) > 2:
        indian.insert(0, head[-2:])
        head = head[:-2]
    indian = [head, *indian, last3]
    intl = [digits[max(0, i - 3):i] for i in range(len(digits), 0, -3)][::-1]
    out = [indian]
    if intl != indian:
        out.append(intl)
    return out


def _spelling_variants(w: str) -> list[str]:
    lw = w.lower()
    out = []
    for pat, rep in ((_ISE, r"iz\1"), (_IZE, r"is\1")):
        v = pat.sub(rep, lw)
        if v != lw:
            out.append(v)
    return out


def _lit(lexeme: str) -> str:
    return "'" + lexeme.replace("\\", "\\\\").replace("'", "''") + "'"


# Prefix compounds written solid in a query but spaced or hyphenated in scheme text
# ("postgraduate" vs "Post Graduate" / "post-graduate"): also match the two-word phrase.
COMPOUND_PREFIXES = ("post", "pre", "non", "self", "inter", "multi", "sub", "co")


def _compound_split(w: str) -> list[str] | None:
    lw = w.lower()
    for p in COMPOUND_PREFIXES:
        if lw.startswith(p) and len(lw) - len(p) >= 4 and lw.isalpha():
            return [p, lw[len(p):]]
    return None


def keyword_queries(conn: Connection, q: str) -> tuple[str | None, str | None]:
    """(AND tsquery, OR tsquery) over the query's English lexemes with alternatives; None if none."""
    words = WORD.findall(q)
    if not words:
        return None, None
    # Per word: alternatives, each a phrase (list of words) whose lexemes must be adjacent.
    alts: list[list[list[str]]] = []
    for w in words:
        digits = w.replace(",", "") if GROUPED_NUMBER.fullmatch(w) else w
        a = [[digits], *([v] for v in _spelling_variants(w))]
        if digits.isdigit():
            a += _groupings(digits)
        if (parts := _compound_split(w)) is not None:
            a.append(parts)
        alts.append(a)
    vocab = sorted({x for a in alts for phrase in a for x in phrase})
    rows = conn.execute(text(
        "SELECT w.v, array_agg(x.lexeme) FROM unnest(CAST(:vs AS text[])) AS w(v), "
        "LATERAL unnest(to_tsvector('english', w.v)) AS x GROUP BY w.v"
    ), {"vs": vocab}).all()
    lex = {v: ls for v, ls in rows}
    seen: list[str] = []
    for w, a in zip(words, alts):
        opts: list[str] = []
        for i, phrase in enumerate(a):
            ls = [lex.get(x) for x in phrase]
            if not all(ls) or (len(phrase) > 1 and any(len(x) != 1 for x in ls)):
                continue                 # stop word, or a phrase word that is not one lexeme
            opt = (" | ".join(_lit(x) for x in sorted(ls[0])) if len(phrase) == 1
                   else " <-> ".join(_lit(x[0]) for x in ls))
            if opt not in opts:
                opts.append(opt)
        if not opts:
            continue                     # stop word
        if w.isalpha() and w.isascii() and w.isupper() and len(w) >= 2:
            # Acronyms are joined by slashes in scheme text ("GATE/CEED", "SC/ST/OBC"), which the
            # parser keeps as one token ('gate/ceed'): an acronym may open a slash compound.
            opts.append(_lit(w.lower() + "/") + ":*")
        g = opts[0] if len(opts) == 1 else "(" + " | ".join(opts) + ")"
        if g not in seen:                # repeated terms add nothing to either query
            seen.append(g)
    if not seen:
        return None, None
    return " & ".join(seen), " | ".join(seen)


def uses_web_syntax(q: str) -> bool:
    """Quoted phrases, -exclusions or OR: keep websearch_to_tsquery's meaning for the AND query."""
    return bool(_WEB_SYNTAX.search(q))


# ------------------------------------------------------------------------------ state in query
ALIASES = {"Puducherry": ("Pondicherry",), "Odisha": ("Orissa",), "Jammu and Kashmir": ("J&K", "Jammu & Kashmir"),
           "Andaman and Nicobar Islands": ("Andaman & Nicobar",),
           "Dadra & Nagar Haveli and Daman & Diu": ("Dadra and Nagar Haveli", "Daman and Diu")}


@lru_cache(maxsize=1)
def _state_patterns() -> tuple[tuple[str, re.Pattern[str]], ...]:
    from app.i18n.catalog import locale

    out = []
    for st in STATES:
        names = [st, *ALIASES.get(st, ())]
        for lang in ("hi", "ta"):
            n = locale(lang).get(f"state.{st}")
            if n:
                names.append(n)
        alts = []
        for n in names:
            if n.isascii():
                alts.append(rf"(?<![\w&]){_spaced(n)}(?![\w&])")
            elif TAMIL.search(n):
                # Tamil glues case endings to the name (தமிழ்நாடு -> தமிழ்நாட்டில்): match the
                # name without its final consonant and vowel sign, at the start of a word.
                stem = n[:-2] if len(n) >= 6 else n
                alts.append(rf"(?<!\S){_spaced(stem)}")
            else:
                # Hindi postpositions are separate words: whole-name match. (\w misses Devanagari
                # vowel signs, so word boundaries are whitespace/punctuation.)
                alts.append(rf"(?<!\S){_spaced(n)}(?![^\s{_PUNCT}])")
        out.append((st, re.compile("|".join(alts), re.I)))
    return tuple(out)


TAMIL = re.compile(r"[஀-௿]")
_PUNCT = re.escape(",.;:!?।()'\"")


def _spaced(name: str) -> str:
    return r"\s+".join(re.escape(p) for p in name.split())


def state_in_query(q: str) -> str | None:
    """The one state/UT the query names, or None (no state, or several: ambiguous)."""
    found = {st for st, pat in _state_patterns() if pat.search(q)}
    return found.pop() if len(found) == 1 else None
