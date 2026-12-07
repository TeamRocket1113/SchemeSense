"""Phase 9 unit tests: conflict-sentence patterns, estimate ranges and combined ranges (no database)."""

from __future__ import annotations

from types import MappingProxyType

import pytest

from app.scholarships.combination import combination, range_text
from app.scholarships.index import ScholarshipIndex, StatedBenefit, is_scholarship_row, matches_conflict_sentence
from app.schemes.catalog import Catalog, SchemeMeta


@pytest.mark.parametrize("sentence", [
    "A scholarship holder under this scheme will not hold any other scholarship/stipend.",
    "The applicant should not be in receipt of any other academic scholarship.",
    "The students selected under this scheme will not be entitled for any other scholarship.",
    "Applicant should not be receiving any fellowship or grant from any other source for the Ph.D. programme.",
    "A student can avail of only one Scholarship under any Central Government Scholarship scheme.",
    "The applicant should not hold another educational scholarship for studying in Classes I to X.",
])
def test_conflict_sentences_match(sentence):
    assert matches_conflict_sentence(sentence)


@pytest.mark.parametrize("sentence", [
    "Note 01: The girl students availing of other scholarships are also eligible to enroll in this scheme.",
    "Students whose parental income from all sources is not more than ₹3,50,000/- per annum are eligible.",
    "Note 2: Reapplication is not required for the renewal of the scholarship.",
    "Students failing to complete their curriculum within the specified duration shall not be entitled to an "
    "additional stipend.",
])
def test_non_conflict_sentences_do_not_match(sentence):
    assert not matches_conflict_sentence(sentence)


def test_scholarship_set_rule():
    assert is_scholarship_row("Some Scheme", None, {"education_learning"})
    assert is_scholarship_row("Post Matric Scholarship", None, set())
    assert is_scholarship_row("Research Support", "PhD|Fellowship", set())
    assert not is_scholarship_row("Crop Insurance", "farmer", {"agriculture_rural_environment"})


def _meta(sid: str) -> SchemeMeta:
    return SchemeMeta(sid, sid, f"Scheme {sid}", "Pan India", "Central", (), None, f"https://example.gov/{sid}", False)


def _b(sid, n, freq, amt=None, lo=None, hi=None, btype="scholarship_or_stipend", outlay=False):
    return StatedBenefit(f"{sid}-b{n}", sid, btype, freq, amt, lo, hi, outlay, f"sentence {sid}-{n}", f"{sid}-bene-01")


def _setup(benefits: dict[str, tuple[StatedBenefit, ...]]):
    ids = sorted(benefits)
    cat = Catalog(MappingProxyType({s: _meta(s) for s in ids}), MappingProxyType({}), (),
                  MappingProxyType({}), MappingProxyType({s: s for s in ids}))
    idx = ScholarshipIndex(frozenset(ids), MappingProxyType({}),
                           MappingProxyType({k: v for k, v in benefits.items() if v}))
    return idx, cat, ids


def test_missing_bounds_are_never_filled():
    idx, cat, ids = _setup({"a": (_b("a", 1, "monthly", hi=2000),), "b": (_b("b", 1, "monthly", amt=500),)})
    out = combination(idx, cat, ids)
    ra = out["estimates"][0]["ranges"][0]
    assert (ra["min"], ra["max"], ra["text"]) == (None, 2000, "up to ₹2,000 per month")
    (c,) = out["combined"]
    assert (c["min"], c["max"]) == (None, 2500)     # unknown lower bound stays unknown
    assert c["text"] == "up to ₹2,500 per month"


def test_frequencies_and_unstated_frequency_never_mix():
    idx, cat, ids = _setup({
        "a": (_b("a", 1, "monthly", amt=1000), _b("a", 2, "annual", amt=12000)),
        "b": (_b("b", 1, "annual", amt=5000), _b("b", 2, None, amt=700)),
        "c": (_b("c", 1, None, amt=300),),
    })
    out = combination(idx, cat, ids)
    assert {(c["frequency"], c["min"], c["max"]) for c in out["combined"]} == {("annual", 17000, 17000)}
    b = next(e for e in out["estimates"] if e["scheme_id"] == "b")
    assert {r["text"] for r in b["ranges"]} == {"₹5,000 per year", "₹700 (frequency not stated)"}


def test_items_within_a_scheme_form_a_range_not_a_sum():
    idx, cat, ids = _setup({"a": (_b("a", 1, "monthly", amt=500), _b("a", 2, "monthly", amt=1000))})
    (r,) = combination(idx, cat, ids)["estimates"][0]["ranges"]
    assert (r["min"], r["max"]) == (500, 1000)


def test_outlay_rows_are_excluded_from_ranges():
    idx, cat, ids = _setup({"a": (_b("a", 1, "annual", amt=5_00_00_000, outlay=True),)})
    e = combination(idx, cat, ids)["estimates"][0]
    assert e["ranges"] == [] and e["amount_note"] == "Amount not stated in the source"
    assert e["outlay_items"][0]["note"] == "Scheme outlay, not a per-person amount"


def test_range_text():
    assert range_text(250000, 250000, "annual") == "₹2,50,000 per year"
    assert range_text(100, 200, "one_time") == "₹100 to ₹200 one time"
    assert range_text(100, None, "monthly") == "at least ₹100 per month"
