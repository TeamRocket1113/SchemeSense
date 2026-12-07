"""Scheme-name retriever (app/search/names.py): fires only when a query names a scheme."""

from __future__ import annotations

from dataclasses import dataclass

from app.search.names import name_ranking


@dataclass(frozen=True)
class _M:
    scheme_name: str
    state: str


class _Catalog:
    def __init__(self, names: dict[str, tuple[str, str]]):
        self.schemes = {sid: _M(n, st) for sid, (n, st) in names.items()}


# ~600 unrelated names, so that "distinctive" (in < 2% of names) means what it does on the real catalog.
_W = ["alpha", "bravo", "charlie", "delta", "echo", "foxtrot", "golf", "hotel", "india", "juliet", "kilo",
      "lima", "mike", "november", "oscar", "papa", "quebec", "romeo", "sierra", "tango", "uniform", "victor",
      "whiskey", "xray", "yankee"]
FILLER = {f"f{i}{j}": (f"Financial Assistance Scheme {a} {b}", "Pan India")
          for i, a in enumerate(_W) for j, b in enumerate(_W)}
CAT = _Catalog({
    **FILLER,
    "saksham": ("AICTE – Saksham Scholarship Scheme For Specially-Abled Student (Degree)", "Pan India"),
    "yuva": ("Saksham Yuva Scheme", "Haryana"),
    "pragati": ("Pragati Scholarship Scheme For Girl Students (Technical Degree)", "Pan India"),
    "nfsd": ("National Fellowship for Students with Disabilities", "Pan India"),
    "braille": ("Financial Assistance To Visually Impaired Advocates", "Delhi"),
    "prematric_st": ("Pre Matric Scholarship For Scheduled Tribe ST Students", "Pan India"),
    "prematric": ("Pre-Matric Scholarship", "Kerala"),
})


def ids(q: str) -> list[str]:
    return [sid for sid, _ in name_ranking(CAT, q)]


def test_word_before_scheme_noun_names_the_scheme():
    assert ids("Can a lateral entry student apply for the Pragati scholarship?")[0] == "pragati"
    assert ids("What minimum disability percentage is required for the Saksham scholarship?")[0] == "saksham"


def test_name_sharing_more_of_the_query_ranks_first():
    r = ids("How much do hostellers get under the Pre-Matric Scholarship for ST students?")
    assert r.index("prematric_st") < r.index("prematric")


def test_spelled_out_name_qualifies_even_with_common_words():
    assert ids("What is the monthly amount under the National Fellowship for Students with Disabilities?")[0] == "nfsd"


def test_descriptive_queries_do_not_fire():
    assert ids("braille devices for visually impaired people in Delhi") == []
    assert ids("monthly scholarship for postgraduate students who qualified GATE") == []


def test_allowed_scheme_ids_filter():
    assert ids("Saksham scholarship") and name_ranking(CAT, "Saksham scholarship", ["yuva"]) == []
