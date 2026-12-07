"""Query normalisation for keyword search and the state named in a query (app/search/query.py).

The stored `search_tsv` is fixed by schema.sql, so each test checks that a query alternative
matches what Postgres actually indexed for the scheme text.
"""

from __future__ import annotations

import pytest
from sqlalchemy import text

from app.search.query import _groupings, keyword_queries, state_in_query


def _matches(conn, doc: str, tsquery: str) -> bool:
    return conn.execute(text("SELECT to_tsvector('english', :d) @@ to_tsquery('simple', :q)"),
                        {"d": doc, "q": tsquery}).scalar_one()


def test_number_groupings():
    assert _groupings("6000") == [["6", "000"]]
    assert _groupings("250000") == [["2", "50", "000"], ["250", "000"]]
    assert _groupings("12400") == [["12", "400"]]
    assert _groupings("600") == []


@pytest.mark.parametrize("query,doc", [
    ("6000 a year", "An amount of ₹6,000/- per year is paid in 3 instalments"),
    ("income up to 2,50,000", "Annual family income should not exceed Rs. 2,50,000."),
    ("income up to 250000", "Annual family income should not exceed Rs. 2,50,000."),
    ("unorganised workers", "for unorganized worker on 10 April 2018"),
    ("organized sector", "workers in the organised sector"),
    ("postgraduate students", "students admitted to AICTE approved post-graduate programs"),
    ("postgraduate students", "awards Post Graduate Scholarship to students"),
    ("GATE qualified", "full-time GATE/CEED qualified students"),
])
def test_query_alternatives_match_the_indexed_text(db_engine, query, doc):
    with db_engine.connect() as conn:
        and_q, or_q = keyword_queries(conn, query)
        assert and_q and or_q
        assert _matches(conn, doc, and_q), and_q


def test_plain_queries_are_unchanged_in_meaning(db_engine):
    with db_engine.connect() as conn:
        and_q, _ = keyword_queries(conn, "pension for widows")
        assert _matches(conn, "Monthly pension for widows aged 18 and above", and_q)
        assert not _matches(conn, "Monthly pension for senior citizens", and_q)
        assert keyword_queries(conn, "of the and") == (None, None)   # stop words only


@pytest.mark.parametrize("q,state", [
    ("maternity assistance in Chhattisgarh", "Chhattisgarh"),
    ("तमिलनाडु में छात्रवृत्ति", "Tamil Nadu"),
    ("தமிழ்நாடு மாணவர் உதவித்தொகை", "Tamil Nadu"),
    ("தமிழ்நாட்டில் பாசன நிலத்தில் பட்டுப்புழு", "Tamil Nadu"),       # case ending glued to the name
    ("schemes in Pondicherry", "Puducherry"),
    ("uttar pradesh pension", "Uttar Pradesh"),
    ("Bihar and Delhi", None),                                       # two states: ambiguous, no scope
    ("loan for small farmers", None),
    ("Goals for students", None),                                    # "Goa" only as a whole word
])
def test_state_in_query(q, state):
    assert state_in_query(q) == state
