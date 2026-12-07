"""Small deterministic text helpers shared by the chat router, the excerpt picker and the guard."""

from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation

_WS = re.compile(r"\s+")
URL_RE = re.compile(r"(?i)\b(?:https?://|www\.)\S+|\b[a-z0-9-]+(?:\.[a-z0-9-]+)*\.(?:gov|nic|org|com|in|net|edu)"
                    r"(?:\.[a-z]{2})?(?:/\S*)?\b")
MD_LINK_RE = re.compile(r"\[[^\]]*\]\([^)]*\)")

# A figure: digits with Indian/Western grouping and an optional decimal part.
NUMBER_RE = re.compile(r"(?<![\w.])\d{1,3}(?:,\d{2,3})+(?:\.\d+)?(?![\d])|(?<![\w.,])\d+(?:\.\d+)?(?![\d])")
SCALE_RE = re.compile(r"(?i)(\d[\d,]*(?:\.\d+)?)\s*(lakhs?|lacs?|crores?|cr\b|thousand|million)")
_SCALE_NORM = {"lakh": "lakh", "lakhs": "lakh", "lac": "lakh", "lacs": "lakh", "crore": "crore",
               "crores": "crore", "cr": "crore", "thousand": "thousand", "million": "million"}

# Money or a rate attached to a figure: ₹ / Rs / INR / rupees / lakh / crore / "/-" / percent.
MONEY_RE = re.compile(
    r"(?i)(?:₹|\brs\.?|\binr\b|\brupees?\b)\s*\d|\d[\d,]*(?:\.\d+)?\s*(?:/-|lakhs?\b|lacs?\b|crores?\b|"
    r"rupees?\b|%|percent\b|per\s?cent\b)"
)

STOPWORDS = frozenset("""
a an the of for to in on at by with from and or is are was were be been am do does did can could will would
should shall may might i me my mine we our you your he she it its they them their this that these those there
what which who whom whose when where why how much many any some all about tell give gives given get gets
please kindly know want need needed scheme schemes yojana yojna under provide provides provided available
details detail information info regarding is it am i if as than then so not no yes also only just per
""".split())


def norm_ws(s: str) -> str:
    return _WS.sub(" ", s).strip()


def contains_url(s: str) -> bool:
    return bool(URL_RE.search(s) or MD_LINK_RE.search(s))


def _norm_number(raw: str) -> str | None:
    try:
        d = Decimal(raw.replace(",", ""))
    except InvalidOperation:
        return None
    d = d.normalize()
    return format(d, "f") if d == d.to_integral() else format(d, "f").rstrip("0").rstrip(".")


def numbers_in(s: str) -> set[str]:
    """Figures in a text, normalised (₹2,50,000 -> '250000'; 2.50 -> '2.5')."""
    out = set()
    for m in NUMBER_RE.finditer(s):
        n = _norm_number(m.group(0))
        if n is not None:
            out.add(n)
    return out


def scaled_figures(s: str) -> set[tuple[str, str]]:
    """(figure, scale word) pairs such as ('2.5', 'lakh')."""
    out = set()
    for m in SCALE_RE.finditer(s):
        n = _norm_number(m.group(1))
        if n is not None:
            out.add((n, _SCALE_NORM[m.group(2).lower().rstrip(".")]))
    return out


def has_money_figure(s: str) -> bool:
    return bool(MONEY_RE.search(s))


_WORD = re.compile(r"[^\W_]+", re.UNICODE)


def content_terms(s: str, extra_stop: frozenset[str] = frozenset()) -> set[str]:
    """Lower-cased content words (len >= 3, not stopwords), cut to a 6-char stem for loose matching."""
    out = set()
    for w in _WORD.findall(s.lower()):
        if len(w) < 3 or w in STOPWORDS or w in extra_stop or w.isdigit():
            continue
        out.add(w[:6])
    return out


_SENT_SPLIT = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9(₹-])|\s+-\s+(?=[A-Z0-9₹])|\n+")
_BULLET = re.compile(r"^\s*(?:[-*•]|\d{1,2}[.)]|\([a-z0-9]{1,3}\)|[a-z][.)])\s+", re.IGNORECASE)


def passages(text: str) -> list[str]:
    """Split section text into sentences / list lines. Each piece is a verbatim substring of `text`
    (only surrounding whitespace and a leading bullet marker are removed)."""
    out = []
    for piece in _SENT_SPLIT.split(text):
        p = piece.strip()
        p = _BULLET.sub("", p, count=1).strip()
        if len(p) >= 8 and p in text:
            out.append(p)
    return out
