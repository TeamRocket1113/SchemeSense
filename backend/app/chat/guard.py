"""Deterministic hallucination guard for chat answers (CLAUDE.md rule 10).

A drafted claim survives only if all of these hold:
1. it cites a section that was actually retrieved for this answer;
2. its quote is non-trivial and is a verbatim substring of that section's `cleaned_text`
   (whitespace runs are collapsed on both sides; nothing else is normalised);
3. every figure in the claim text appears in that section's text (₹, commas and spaces are
   ignored, so ₹2,50,000 matches 2,50,000 and 250000), and a figure written with lakh / crore /
   thousand appears in the section with the same scale word;
4. the claim text carries no URL or Markdown link (links come only from the database, rule 11);
5. for questions asking for an amount, the claim states a money figure or rate.

Claims that fail are dropped, never repaired. The counts feed the citation-coverage and
unsupported-claim metrics (CLAUDE.md section 9).
"""

from __future__ import annotations

import logging
from collections.abc import Mapping
from dataclasses import dataclass, field

from app.chat.textutil import contains_url, has_money_figure, norm_ws, numbers_in, scaled_figures

log = logging.getLogger("schemesense.chat.guard")

MIN_QUOTE_CHARS = 12


@dataclass(frozen=True, slots=True)
class Claim:
    text: str
    section_id: str
    quote: str


@dataclass(slots=True)
class GuardStats:
    claims_total: int = 0
    claims_supported: int = 0
    rejections: dict[str, int] = field(default_factory=dict)

    @property
    def claims_dropped(self) -> int:
        return self.claims_total - self.claims_supported

    def as_dict(self) -> dict:
        t = self.claims_total
        return {
            "claims_total": t,
            "claims_supported": self.claims_supported,
            "claims_dropped": self.claims_dropped,
            # share of drafted claims that carried a citation verified against its passage
            "citation_coverage": round(self.claims_supported / t, 4) if t else None,
            "unsupported_claim_rate": round(self.claims_dropped / t, 4) if t else None,
            "rejections": dict(sorted(self.rejections.items())),
        }


def check_claim(claim: Claim, sections: Mapping[str, str], *, require_figure: bool = False,
                claim_text_is_quote: bool = False) -> str | None:
    """None when the claim is supported; otherwise the rejection reason (a fixed code)."""
    text = sections.get(claim.section_id)
    if text is None:
        return "unknown_section"
    quote = norm_ws(claim.quote)
    if len(quote) < MIN_QUOTE_CHARS:
        return "quote_too_short"
    body = norm_ws(text)
    if quote not in body:
        return "quote_not_in_section"
    if not claim.text.strip():
        return "empty_claim"
    if not claim_text_is_quote and contains_url(claim.text):
        return "url_in_claim"
    if not numbers_in(claim.text) <= numbers_in(body):
        return "number_not_in_section"
    if not scaled_figures(claim.text) <= scaled_figures(body):
        return "scaled_number_not_in_section"
    if require_figure and not has_money_figure(claim.text):
        return "no_amount_in_claim"
    return None


class Guard:
    def __init__(self, sections: Mapping[str, str], *, require_figure: bool = False):
        self.sections = sections
        self.require_figure = require_figure
        self.stats = GuardStats()

    def check(self, claim: Claim, *, claim_text_is_quote: bool = False) -> bool:
        self.stats.claims_total += 1
        reason = check_claim(claim, self.sections, require_figure=self.require_figure,
                             claim_text_is_quote=claim_text_is_quote)
        if reason is None:
            self.stats.claims_supported += 1
            return True
        self.stats.rejections[reason] = self.stats.rejections.get(reason, 0) + 1
        return False

    def log(self, intent: str, mode: str) -> None:
        """Counts only: no question, answer or profile text is logged (privacy rule 19)."""
        s = self.stats.as_dict()
        log.info("chat.guard intent=%s mode=%s claims_total=%d claims_supported=%d claims_dropped=%d "
                 "citation_coverage=%s unsupported_claim_rate=%s rejections=%s",
                 intent, mode, s["claims_total"], s["claims_supported"], s["claims_dropped"],
                 s["citation_coverage"], s["unsupported_claim_rate"], s["rejections"])
