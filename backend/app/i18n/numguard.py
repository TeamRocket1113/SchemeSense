"""Number guard for machine translation (CLAUDE.md rule 14, Phase 11).

Every number and ₹ amount in the English source must appear unchanged in the translation;
otherwise the translation is rejected and the official English is shown.

Before translating, figures are replaced by placeholder tokens (⟦N1⟧, ⟦N2⟧, ...) so the
translator never sees them; they are put back verbatim afterwards ("numbers are inserted after
translation"). The guard then compares the figures of the source and of the final text, so a
translator that drops, duplicates, re-digits (Devanagari or Tamil numerals) or alters a token is
caught even though it never saw the figure.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass

# A figure with an optional rupee marker: ₹2,50,000 · Rs. 5000 · INR 1200 · 12.5 · 2024 · 1/-
FIGURE = re.compile(r"(?:₹\s?|\bRs\.?\s?|\bINR\s?)?\d(?:[\d,]*\d)?(?:\.\d+)?")
# Digits of other scripts (Devanagari, Tamil, Bengali, ... and full-width): a figure written in
# them is a changed figure.
OTHER_DIGITS = re.compile(r"[०-९௦-௯০-৯੦-੯૦-૯୦-୯౦-౯೦-೯൦-൯０-９]")
TOKEN = re.compile(r"⟦\s*([NG])\s*(\d+)\s*⟧")


def figures(text: str) -> Counter[str]:
    return Counter(m.group(0).replace(" ", "") for m in FIGURE.finditer(text))


@dataclass(frozen=True, slots=True)
class GuardResult:
    ok: bool
    reason: str | None = None


def check(source: str, translated: str) -> GuardResult:
    """Accept only when the translation carries exactly the source's figures, unchanged."""
    if TOKEN.search(translated) or "⟦" in translated or "⟧" in translated:
        return GuardResult(False, "placeholder_left")
    if OTHER_DIGITS.search(translated):
        return GuardResult(False, "figure_in_other_digits")
    src, out = figures(source), figures(translated)
    if src - out:
        return GuardResult(False, "figure_missing")
    if out - src:
        return GuardResult(False, "figure_added_or_changed")
    return GuardResult(True)


def mask_figures(text: str) -> tuple[str, list[str]]:
    """Replace every figure by ⟦Nk⟧; return the masked text and the figures in order."""
    found: list[str] = []

    def sub(m: re.Match[str]) -> str:
        found.append(m.group(0))
        return f"⟦N{len(found)}⟧"

    return FIGURE.sub(sub, text), found
