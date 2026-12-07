"""Intent router: keyword rules first (English, Hindi, Tamil), the LLM only as a fallback.

Intents: eligibility_for_me | scheme_fact | find_schemes | documents | how_to_apply | what_if |
navigation | smalltalk. Also extracts, by rules only, the scheme a message names and the
attribute/value of a what-if ("what if my family income were 2 lakh?").
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal
from functools import lru_cache
from typing import Any, Literal

from sqlalchemy import text
from sqlalchemy.engine import Engine

from app.chat.llm import LLM, LLMError, Message, complete
from app.db import SCHEMA
from app.schemes.catalog import Catalog

Intent = Literal["eligibility_for_me", "scheme_fact", "find_schemes", "documents", "how_to_apply", "what_if",
                 "navigation", "smalltalk"]
INTENTS: tuple[str, ...] = ("eligibility_for_me", "scheme_fact", "find_schemes", "documents", "how_to_apply",
                            "what_if", "navigation", "smalltalk")


def _rx(*parts: str) -> re.Pattern[str]:
    return re.compile("|".join(parts), re.IGNORECASE)


SMALLTALK = _rx(r"^\s*(hi+|hello|hey|hii+|namaste|namaskar|vanakkam|good (morning|afternoon|evening)|thanks?|"
                r"thank you|thx|ok(ay)?|bye|goodbye|help|who are you|what can you do)\W*$",
                r"^\s*(नमस्ते|नमस्कार|धन्यवाद|शुक्रिया|வணக்கம்|நன்றி)\W*$")
NAVIGATION = _rx(r"\b(open|go to|goto|take me to|show me|navigate to|view)\b.{0,20}\b(checklist|check list|"
                 r"my list|scheme page|official (page|site|website))\b",
                 r"^\s*(open|show)\s+(the\s+)?(checklist)\b",
                 r"चेकलिस्ट\s*(खोल|दिखा)", r"சரிபார்ப்பு\s*பட்டியல்")
WHAT_IF = _rx(r"\bwhat if\b", r"\bif (my|i)\b.{0,60}\b(were|was|is|had|have|become|get|got|earn)\b",
              r"\bsuppose\b", r"\bwhat would change\b", r"\bhow (can|could) i (become|be) eligible\b",
              r"\bwhat (do|would) i (need|have) to change\b",
              r"\bअगर\b.*\b(होती|होता|हो)\b", r"यदि", r"என்றால்", r"இருந்தால்")
ELIGIBILITY = _rx(r"\bam i eligible\b", r"\bam i qualified\b", r"\bdo i (qualify|fit|meet)\b",
                  r"\bcan i (get|apply|avail|receive|claim)\b", r"\b(eligible|qualify|suitable) for me\b",
                  r"\bfor me\b", r"\bmy eligibility\b", r"\bwhich schemes? (am i|can i|do i)\b",
                  r"\bwhat (schemes?|benefits?) (am i|can i|do i)\b", r"\bwhy (am i|i am|i'm) not eligible\b",
                  r"\bwhy not eligible\b",
                  r"क्या मैं", r"मेरे लिए", r"पात्र", r"योग्य हूँ",
                  r"எனக்கு", r"தகுதி(யா|யுள்ள|உள்ளதா|யானவரா)?")
DOCUMENTS = _rx(r"\bdocuments?\b", r"\bcertificates?\b", r"\bpapers?\b", r"\bproofs?\b", r"\bdocs\b",
                r"\bwhat (do i|should i) (need|carry|submit|bring)\b",
                r"दस्तावेज", r"कागज", r"प्रमाण[- ]?पत्र", r"ஆவண", r"சான்றிதழ்")
HOW_TO_APPLY = _rx(r"\bhow (to|do i|can i|should i) (apply|register|enrol|enroll|get it|avail)\b",
                   r"\b(application|apply|applying) (process|procedure|steps?|form|online|offline)\b",
                   r"\bwhere (to|do i|can i) apply\b", r"\bsteps to\b", r"\bregister\b", r"\bapply\b",
                   r"आवेदन", r"अप्लाई", r"விண்ணப்ப")
FIND = _rx(r"\b(schemes?|scholarships?|fellowships?|pensions?|subsid(y|ies)|loans?|grants?|yojanas?)\b.{0,40}"
           r"\b(for|in|to|about)\b", r"\b(find|search|list|show|suggest|recommend|looking for|any)\b",
           r"\bwhich schemes?\b", r"\bwhat schemes?\b",
           r"योजना(एं|ओं|यें)?", r"छात्रवृत्ति", r"திட்ட(ம்|ங்கள்)", r"உதவித்தொகை")
FACT = _rx(r"\bhow much\b", r"\bamount\b", r"\bbenefits?\b", r"\bwhat is\b", r"\bwhat are\b",
           r"\btell me about\b", r"\bwho (is|are|can)\b", r"\bwhen\b", r"\bage limit\b", r"\bincome limit\b",
           r"\bduration\b", r"\bhow long\b", r"\bexplain\b", r"\bdetails?\b",
           r"कितन", r"राशि", r"लाभ", r"எவ்வளவு", r"தொகை", r"நன்மை", r"பலன்")
AMOUNT = _rx(r"\bhow much\b", r"\bamount\b", r"\bmoney\b", r"\bcash\b", r"\brupees?\b", r"₹", r"\brs\.?\b",
             r"\bstipend\b", r"\bsubsidy\b", r"\bfinancial (assistance|help|aid)\b", r"\bpay(s|out)?\b",
             r"\bgrant amount\b", r"\bvalue\b", r"कितना", r"कितनी", r"राशि", r"रुपये", r"पैसे",
             r"எவ்வளவு", r"தொகை", r"ரூபாய்", r"பணம்")


@dataclass(frozen=True, slots=True)
class Routed:
    intent: Intent
    source: Literal["rules", "llm", "default"]
    asks_amount: bool


DISCOVERY = _rx(r"\b(find|search|list|suggest|recommend|similar|other|alternatives?|looking for)\b",
                r"\b(which|what|any) (schemes?|scholarships?|fellowships?)\b", r"\bare there\b",
                r"अन्य", r"समान", r"दूसरी", r"மற்ற", r"வேறு")


def route(message: str, *, scheme_known: bool, scheme_named: bool = False) -> Routed | None:
    """Rule-based routing; None when no rule fires.

    `scheme_named`: the message itself names a scheme (not just the page it was sent from). A
    question about a named scheme, or about one specific property such as tax, a last date or how
    many people received it, is a fact question, not a request to discover schemes."""
    from app.chat.aspects import implies_fact

    m = message.strip()
    amount = bool(AMOUNT.search(m))
    if SMALLTALK.search(m):
        return Routed("smalltalk", "rules", False)
    if NAVIGATION.search(m):
        return Routed("navigation", "rules", False)
    if WHAT_IF.search(m):
        return Routed("what_if", "rules", False)
    if ELIGIBILITY.search(m):
        return Routed("eligibility_for_me", "rules", False)
    if DOCUMENTS.search(m):
        return Routed("documents", "rules", False)
    if implies_fact(m):
        return Routed("scheme_fact", "rules", amount)
    if HOW_TO_APPLY.search(m):
        return Routed("how_to_apply", "rules", False)
    if scheme_known and (FACT.search(m) or amount):
        return Routed("scheme_fact", "rules", amount)
    if scheme_named and not DISCOVERY.search(m):
        return Routed("scheme_fact", "rules", amount)
    if FIND.search(m):
        return Routed("find_schemes", "rules", False)
    if FACT.search(m) or amount:
        return Routed("scheme_fact", "rules", amount)
    return None


_CLASSIFY_SYSTEM = (
    "Classify the user's message for a government-scheme assistant into exactly one label: "
    + ", ".join(INTENTS)
    + ". eligibility_for_me = whether the user qualifies; scheme_fact = a fact about a scheme; find_schemes = "
      "discover schemes; documents = required documents; how_to_apply = application steps; what_if = a "
      "hypothetical change to the user's details; navigation = open a page; smalltalk = greetings or chit-chat. "
      "Reply with the label only."
)


def route_with_llm(llm: LLM, message: str) -> Intent | None:
    """LLM fallback. The reply must be exactly one known label, otherwise it is ignored."""
    try:
        out = complete(llm, _CLASSIFY_SYSTEM, [Message("user", message[:1000])], max_tokens=10)
    except LLMError:
        return None
    label = out.strip().strip(".`'\"").lower()
    return label if label in INTENTS else None  # type: ignore[return-value]


def default_intent(message: str, *, scheme_known: bool) -> Routed:
    return Routed("scheme_fact" if scheme_known else "find_schemes", "default", bool(AMOUNT.search(message)))


# ----------------------------------------------------------------------------- scheme mentions
@dataclass(frozen=True, slots=True)
class _Names:
    full: tuple[tuple[str, str], ...]      # (normalised scheme name, scheme_id), longest first
    acronyms: dict[str, str]               # short_title (>= 4 chars, as written) -> scheme_id
    slugs: dict[str, str]                  # slug (>= 5 chars) -> scheme_id


def _norm(s: str) -> str:
    return " " + re.sub(r"[^\w]+", " ", s.lower()).strip() + " "


@lru_cache(maxsize=2)
def _names(catalog: Catalog, engine: Engine) -> _Names:
    with engine.connect() as conn:
        short = dict(conn.execute(text(f"SELECT scheme_id, short_title FROM {SCHEMA}.schemes "
                                       f"WHERE short_title IS NOT NULL")).all())
    full = sorted(((_norm(m.scheme_name), sid) for sid, m in catalog.schemes.items()
                   if len(m.scheme_name) >= 8), key=lambda t: -len(t[0]))
    acr = {t: sid for sid, t in short.items() if t and len(t) >= 4 and not t.isdigit()}
    slugs = {m.slug: sid for sid, m in catalog.schemes.items() if len(m.slug) >= 5}
    return _Names(tuple(full), acr, slugs)


def find_scheme_mention(message: str, catalog: Catalog, engine: Engine) -> str | None:
    """scheme_id named in the message: full scheme name, an acronym short title written as a
    whole word (e.g. PMKVY), or a slug. Deterministic; the longest full-name match wins."""
    names = _names(catalog, engine)
    nm = _norm(message)
    for name, sid in names.full:
        if name in nm:
            return sid
    for tok in re.findall(r"[\w-]+", message):
        if tok in names.acronyms:
            return names.acronyms[tok]
        if tok.lower() in names.slugs and "-" in tok:
            return names.slugs[tok.lower()]
    return None


# ------------------------------------------------------------------------------ what-if values
_AMOUNT = re.compile(r"(?i)(?:₹|rs\.?|inr)?\s*(\d[\d,]*(?:\.\d+)?)\s*(lakhs?|lacs?|crores?|cr\b|k\b|thousand)?")
_SCALE = {"lakh": 100000, "lakhs": 100000, "lac": 100000, "lacs": 100000, "crore": 10000000,
          "crores": 10000000, "cr": 10000000, "k": 1000, "thousand": 1000}
INCOME = _rx(r"\bincome\b", r"\bearn(ing|s)?\b", r"\bsalary\b", r"आय", r"आमदनी", r"வருமான")
FAMILY = _rx(r"\bfamily\b", r"\bhousehold\b", r"\bparents?'?\b", r"परिवार", r"குடும்ப")
MONTHLY = _rx(r"\bmonth(ly)?\b", r"\bper month\b", r"\bp\.?m\.?\b", r"महीन", r"मासिक", r"மாத")
EDU_WORDS: tuple[tuple[re.Pattern[str], str], ...] = (
    (_rx(r"\bph\.?d\b", r"\bdoctorate\b"), "phd"),
    (_rx(r"\bpost ?graduat\w*", r"\bmasters?\b", r"\bpg\b", r"\bm\.?a\b", r"\bm\.?sc\b", r"\bm\.?tech\b"),
     "postgraduate"),
    (_rx(r"\bdiploma\b", r"\biti\b"), "diploma_or_iti"),
    (_rx(r"\bgraduat\w*", r"\bdegree\b", r"\bbachelor'?s?\b", r"\bundergraduate\b", r"\bug\b"), "undergraduate"),
    (_rx(r"\b12(th)?\b", r"\bclass 12\b", r"\bhsc\b", r"\bplus two\b", r"\bintermediate\b"), "class_12"),
    (_rx(r"\b10(th)?\b", r"\bclass 10\b", r"\bsslc\b", r"\bmatric\w*"), "class_10"),
)


def _number(message: str, after: re.Match[str] | None = None) -> float | None:
    start = after.end() if after else 0
    for m in _AMOUNT.finditer(message, start):
        raw, scale = m.group(1), (m.group(2) or "").lower()
        try:
            v = Decimal(raw.replace(",", ""))
        except ArithmeticError:
            continue
        v *= _SCALE.get(scale, 1)
        return float(v)
    return None


@dataclass(frozen=True, slots=True)
class WhatIfAsk:
    candidates: tuple[tuple[str, Any], ...]   # one or more (attribute, value); >1 means ambiguous


def parse_what_if(message: str, profile: dict[str, Any]) -> WhatIfAsk | None:
    """Attribute and value of a hypothetical, by rules only. Incomes are never converted between
    annual/monthly or family/personal (rule 7): when the message does not say which income, the
    variant already in the profile is used, and if that is unclear every plausible variant is
    returned for the user to pick."""
    m = INCOME.search(message)
    if m:
        v = _number(message)
        if v is None:
            return None
        period = "monthly" if MONTHLY.search(message) else "annual"
        if FAMILY.search(message):
            attrs = [f"{period}_family_income"]
        else:
            fam, own = f"{period}_family_income", f"{period}_income"
            present = [a for a in (fam, own) if a in profile]
            attrs = present if len(present) == 1 else [fam, own]
        return WhatIfAsk(tuple((a, v) for a in attrs))
    if re.search(r"(?i)\bcgpa\b", message):
        v = _number(message)
        return WhatIfAsk((("cgpa", v),)) if v is not None and v <= 10 else None
    if re.search(r"(?i)\b(marks?|percentage|scored?)\b|%", message):
        v = _number(message)
        return WhatIfAsk((("marks_percentage", v),)) if v is not None and v <= 100 else None
    if re.search(r"(?i)\b(age|aged|years? old)\b|उम्र|आयु|வயது", message):
        v = _number(message)
        return WhatIfAsk((("age", v),)) if v is not None and v < 130 else None
    if re.search(r"(?i)\b(education|studied|study|passed|complete[ds]?|finish(ed)?|qualification|had|have)\b",
                 message):
        for rx, level in EDU_WORDS:
            if rx.search(message):
                return WhatIfAsk((("education_level", level),))
    return None
