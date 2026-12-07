"""Question aspects that a passage must state explicitly before it can answer them.

Some questions ask about one specific property of a scheme: whether the amount is taxed, the
last date, how many people received it, whether it can be transferred, whether study abroad is
covered. A passage about the scheme in general (its amount, its description, its steps) does not
answer them, even though it shares the scheme name and passes the quote and number checks.

`detect` finds such aspects in a question (English, Hindi, Tamil). `supports` says whether a
verbatim English passage states every detected aspect. Deterministic; when no passage supports
the aspect the chat replies "This information is not available in the source." (rule 10).
"""

from __future__ import annotations

import re
from dataclasses import dataclass

_MONTH = r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?"


@dataclass(frozen=True, slots=True)
class Aspect:
    name: str
    question: re.Pattern[str]
    evidence: re.Pattern[str]
    # Whether asking about this aspect means the message is a question about one scheme's facts
    # rather than a request to discover schemes (used by the intent router).
    implies_fact: bool = True


def _rx(*parts: str) -> re.Pattern[str]:
    return re.compile("|".join(parts), re.IGNORECASE)


ASPECTS: tuple[Aspect, ...] = (
    Aspect(
        "tax",
        _rx(r"\b(taxable|tax|taxed|taxes|income[- ]tax|tds)\b", r"आयकर", r"टैक्स", r"कर\s*(लगता|लगेगा|देना|मुक्त)",
            r"வருமான\s*வரி", r"வரி\s*(உண்டா|விதி|உள்ளதா|செலுத்த|கட்ட)"),
        _rx(r"\btax"),
    ),
    Aspect(
        "deadline",
        _rx(r"\b(last|closing|due|final|end) date\b", r"\bdeadlines?\b",
            r"\bwhen (is|does|do|will|can|should)\b.{0,40}\b(close|closes|end|ends|due|open|opens|start|starts)\b",
            r"\b(apply|application)s? (by|before|until)\b",
            r"अंतिम\s*(तिथि|तारीख)", r"आखिरी\s*(तिथि|तारीख)", r"समय\s*सीमा",
            r"கடைசி\s*(தேதி|நாள்)", r"இறுதி\s*(தேதி|நாள்)", r"காலக்கெடு"),
        _rx(r"\b(last|closing|due|final|end) date\b", r"\bdeadlines?\b", r"\bon or before\b",
            rf"\b\d{{1,2}}(st|nd|rd|th)?\s+{_MONTH}(?![a-z])", rf"\b{_MONTH}\s+\d{{1,2}}\b",
            r"\b\d{1,2}[./-]\d{1,2}[./-]\d{2,4}\b"),
    ),
    Aspect(
        "statistics",
        _rx(r"\bhow many (people|persons|students|beneficiar\w*|applicants|recipients|candidates|girls|boys|"
            r"women|men|farmers|families|awardees)\b",
            r"\bnumber of (beneficiar\w*|recipients|applicants|students|awardees|people)\b",
            r"\b(success|acceptance|rejection|approval|selection) rates?\b",
            r"कितने\s*(छात्र|विद्यार्थी|लोग|लाभार्थी|आवेदक)", r"सफलता\s*दर",
            r"எத்தனை\s*(மாணவ|பேர்|பயனாளி|விண்ணப்ப)", r"வெற்றி\s*விகித"),
        _rx(r"\b\d[\d,]*\s+(?:[a-z]+\s+){0,2}(beneficiaries|recipients|awardees|scholars|students|candidates|"
            r"applicants|scholarships|fellowships|awards|slots)\b",
            r"\b(success|acceptance|rejection|approval|selection) rates?\b"),
    ),
    Aspect(
        "transfer",
        _rx(r"\btransfer(red|able|rable|ring)?\b", r"हस्तांतरि", r"ट्रांसफर", r"மாற்றி\s*(கொடு|தர)", r"பரிமாற்ற"),
        _rx(r"\btransfer"),
    ),
    Aspect(
        "abroad",
        _rx(r"\b(abroad|overseas|outside india)\b", r"\bforeign (country|countries|universit\w*|institut\w*)\b",
            r"विदेश", r"வெளிநாட்டு", r"வெளிநாடு"),
        _rx(r"\b(abroad|overseas|foreign|outside india)\b"),
        # "scholarships to study abroad" is a discovery request, so this aspect does not route.
        implies_fact=False,
    ),
)


def detect(message: str) -> tuple[Aspect, ...]:
    return tuple(a for a in ASPECTS if a.question.search(message))


def supports(passage: str, aspects: tuple[Aspect, ...]) -> bool:
    """True when the passage states every detected aspect (vacuously true when there are none)."""
    return all(a.evidence.search(passage) for a in aspects)


def implies_fact(message: str) -> bool:
    return any(a.implies_fact for a in detect(message))
