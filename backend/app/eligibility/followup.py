"""Smart follow-up question (CLAUDE.md rule 9).

Among schemes that are still POSSIBLY_ELIGIBLE, count in how many schemes each structured
profile attribute is a mandatory UNKNOWN condition, and ask for the attribute with the highest
count. One question at a time. Self-declarations are never asked here.

The raw count is the reference's `Engine.follow_up` counter (parity-tested). Two filters are
applied on top so the same question is never asked twice:
- attributes already present in the profile (e.g. a land area whose rule uses a local unit stays
  UNKNOWN however often it is asked), and
- attributes the user chose to skip ("Prefer not to say").
Ties go to the cheaper question to answer (yes/no and single choice before multi-select before
a typed number), then to the attribute name, so the order is deterministic.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Collection, Mapping
from typing import Any

from app.eligibility.engine import EligibilityEngine
from app.eligibility.explain import attribute_label
from app.eligibility.models import EligibilityStatus, SchemeResult
from app.eligibility.questions import input_cost, is_structured, question
from app.i18n.catalog import t

RANKING_SIZE = 5


def unknown_counts(results: Mapping[str, SchemeResult]) -> Counter[str]:
    """Reference counter: schemes in which each attribute is a mandatory UNKNOWN profile condition."""
    cnt: Counter[str] = Counter()
    for r in results.values():
        if r.status == EligibilityStatus.POSSIBLY_ELIGIBLE:
            for a in {t.attribute for t in r.unknown if t.evaluation_mode == "profile_attribute"}:
                cnt[a] += 1
    return cnt


def ranking(results: Mapping[str, SchemeResult], profile: Mapping[str, Any],
            skipped: Collection[str] = ()) -> list[tuple[str, int]]:
    cnt = unknown_counts(results)
    rows = [(a, n) for a, n in cnt.items()
            if is_structured(a) and profile.get(a) is None and a not in skipped]
    rows.sort(key=lambda an: (-an[1], input_cost(an[0]), an[0]))
    return rows


def follow_up(engine: EligibilityEngine, profile: Mapping[str, Any], skipped: Collection[str] = (),
              results: Mapping[str, SchemeResult] | None = None) -> dict[str, Any]:
    if results is None:
        results = engine.evaluate_all(profile)
    ranked = ranking(results, profile, skipped)
    possibly = sum(r.status == EligibilityStatus.POSSIBLY_ELIGIBLE for r in results.values())
    q = None
    if ranked:
        attr, n = ranked[0]
        q = {**question(attr), "resolves_count": n,
             "why_text": t(f"followup.why.{'one' if n == 1 else 'many'}", n=n)}
    return {
        "question": q,
        "ranking": [{"attribute": a, "label": attribute_label(a), "count": n} for a, n in ranked[:RANKING_SIZE]],
        "possibly_eligible_count": possibly,
        "done": q is None,
    }
