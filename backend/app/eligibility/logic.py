"""Three-valued AND / OR (identical to reference/engine.py).

AND: any FAIL -> FAIL; all PASS -> PASS; otherwise UNKNOWN.
OR:  any PASS -> PASS; all FAIL -> FAIL; otherwise UNKNOWN.
An empty member list is PASS for both (a group with no deciding member does not block).
"""

from collections.abc import Iterable

from app.eligibility.models import Tri

PASS, FAIL, UNKNOWN = Tri.PASS, Tri.FAIL, Tri.UNKNOWN


def tri_and(values: Iterable[Tri]) -> Tri:
    vals = list(values)
    if any(v == FAIL for v in vals):
        return FAIL
    if vals and all(v == PASS for v in vals):
        return PASS
    return UNKNOWN if vals else PASS


def tri_or(values: Iterable[Tri]) -> Tri:
    vals = list(values)
    if any(v == PASS for v in vals):
        return PASS
    if vals and all(v == FAIL for v in vals):
        return FAIL
    return UNKNOWN if vals else PASS
