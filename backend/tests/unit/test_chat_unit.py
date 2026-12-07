"""Phase 7 unit tests without a database: guard, number handling, intent rules, what-if parsing,
excerpt splitting and action capping."""

from __future__ import annotations

import pytest

from app.chat import actions as act
from app.chat.guard import Claim, Guard, check_claim
from app.chat.intent import parse_what_if, route
from app.chat.textutil import contains_url, has_money_figure, numbers_in, passages, scaled_figures

SEC = {
    "s1": "Financial Coverage: ₹28,000/- per year, including boarding charges. Income limit is Rs. 2.5 lakh.",
    "s2": "The scheme provides free coaching for competitive examinations.",
}


def claim(text, sid="s1", quote="Financial Coverage: ₹28,000/- per year"):
    return Claim(text, sid, quote)


# ------------------------------------------------------------------------------------- guard
def test_supported_claim_passes():
    assert check_claim(claim("The scheme pays ₹28,000 per year."), SEC) is None


def test_quote_must_be_verbatim_substring():
    assert check_claim(claim("Pays ₹28,000.", quote="Financial coverage of ₹28,000 per year"), SEC) == \
        "quote_not_in_section"


def test_whitespace_only_differences_are_tolerated():
    assert check_claim(claim("Pays ₹28,000.", quote="Financial  Coverage:\n₹28,000/-  per year"), SEC) is None


def test_number_not_in_section_is_rejected():
    assert check_claim(claim("The scheme pays ₹30,000 per year."), SEC) == "number_not_in_section"


def test_indian_grouping_matches_plain_digits():
    assert numbers_in("₹2,50,000") == numbers_in("250000") == {"250000"}
    assert check_claim(claim("It pays 28000 rupees a year."), SEC) is None


def test_scaled_figure_needs_same_scale_word():
    assert scaled_figures("Rs. 2.5 lakh") == {("2.5", "lakh")}
    ok = Claim("The income limit is 2.5 lakh.", "s1", "Income limit is Rs. 2.5 lakh.")
    bad = Claim("The income limit is 2.5 crore.", "s1", "Income limit is Rs. 2.5 lakh.")
    assert check_claim(ok, SEC) is None
    assert check_claim(bad, SEC) == "scaled_number_not_in_section"


@pytest.mark.parametrize("text", [
    "Apply at https://evil.example.com/apply now.",
    "Visit www.fake-portal.in for details.",
    "Apply on scholarships.gov.in today.",
    "See [the portal](javascript:alert(1)).",
])
def test_url_in_claim_is_rejected(text):
    assert contains_url(text)
    assert check_claim(claim(text), SEC) == "url_in_claim"


def test_unknown_section_and_short_quote():
    assert check_claim(claim("x", sid="nope"), SEC) == "unknown_section"
    assert check_claim(claim("Pays.", quote="per year"), SEC) == "quote_too_short"


def test_amount_question_requires_a_money_figure():
    c = Claim("The scheme gives free coaching.", "s2", "provides free coaching for competitive")
    assert check_claim(c, SEC) is None
    assert check_claim(c, SEC, require_figure=True) == "no_amount_in_claim"


def test_guard_stats():
    g = Guard(SEC)
    assert g.check(claim("Pays ₹28,000 per year."))
    assert not g.check(claim("Pays ₹99,000 per year."))
    s = g.stats.as_dict()
    assert (s["claims_total"], s["claims_supported"], s["claims_dropped"]) == (2, 1, 1)
    assert s["citation_coverage"] == 0.5 and s["unsupported_claim_rate"] == 0.5
    assert s["rejections"] == {"number_not_in_section": 1}


def test_money_figure_detection():
    assert has_money_figure("₹1,000/- per month")
    assert has_money_figure("a subsidy of 75%")
    assert has_money_figure("Rs.500 per month")
    assert not has_money_figure("Class 10 passed in 2019")


def test_passages_are_verbatim_substrings():
    text = "- Admission: Free admission. - Financial Coverage: ₹28,000/- per year.\n1. Second line here."
    ps = passages(text)
    assert "Financial Coverage: ₹28,000/- per year." in ps
    assert all(p in text for p in ps)


# ----------------------------------------------------------------------------------- intents
@pytest.mark.parametrize("msg,known,intent", [
    ("hello", False, "smalltalk"),
    ("Thank you!", False, "smalltalk"),
    ("नमस्ते", False, "smalltalk"),
    ("open my checklist", False, "navigation"),
    ("what if my family income were 2 lakh?", False, "what_if"),
    ("अगर मेरी आय 2 लाख होती तो?", False, "what_if"),
    ("Am I eligible for this scheme?", True, "eligibility_for_me"),
    ("which schemes can I get?", False, "eligibility_for_me"),
    ("क्या मैं इस योजना के लिए पात्र हूँ?", True, "eligibility_for_me"),
    ("What documents do I need?", True, "documents"),
    ("எந்த ஆவணங்கள் தேவை?", True, "documents"),
    ("How do I apply?", True, "how_to_apply"),
    ("आवेदन कैसे करें", True, "how_to_apply"),
    ("How much money does it give?", True, "scheme_fact"),
    ("இந்த திட்டத்தில் எவ்வளவு பணம் கிடைக்கும்?", True, "scheme_fact"),
    ("scholarships for girls in Tamil Nadu", False, "find_schemes"),
])
def test_rule_router(msg, known, intent):
    r = route(msg, scheme_known=known)
    assert r is not None and r.intent == intent and r.source == "rules"


def test_amount_flag_and_no_rule():
    assert route("How much money does it give?", scheme_known=True).asks_amount
    assert route("purple elephant", scheme_known=False) is None


# ---------------------------------------------------------------------------------- what-if
def test_what_if_income_is_never_converted():
    # Unspecified income with no income in the profile: both annual variants, for the user to pick.
    ask = parse_what_if("what if my income was 2.5 lakh", {})
    assert set(ask.candidates) == {("annual_family_income", 250000.0), ("annual_income", 250000.0)}
    # The profile already holds exactly one variant: that one.
    ask = parse_what_if("what if my income was 2 lakh", {"annual_income": 300000})
    assert ask.candidates == (("annual_income", 200000.0),)
    assert parse_what_if("if my family income were ₹1,80,000", {}).candidates == (("annual_family_income", 180000.0),)
    assert parse_what_if("what if my monthly family income was 15k", {}).candidates == \
        (("monthly_family_income", 15000.0),)


def test_what_if_other_attributes():
    assert parse_what_if("what if I had a postgraduate degree", {}).candidates == (("education_level", "postgraduate"),)
    assert parse_what_if("what if my marks were 82%", {}).candidates == (("marks_percentage", 82.0),)
    assert parse_what_if("what if my age was 17", {}).candidates == (("age", 17.0),)
    assert parse_what_if("what if things were different", {}) is None


# ---------------------------------------------------------------------------------- actions
def test_finalize_caps_and_dedupes():
    a = [{"type": "search", "query": str(i), "label": "x"} for i in range(6)]
    out = act.finalize([None, a[0], a[0], *a[1:]])
    assert len(out) == act.MAX_ACTIONS == 4 and out[0] is a[0] and len({x["query"] for x in out}) == 4


# ------------------------------------------------------------------------------ asked aspects
from app.chat import aspects  # noqa: E402


@pytest.mark.parametrize("msg,name", [
    ("Is the Saksham scholarship amount taxable?", "tax"),
    ("क्या सक्षम छात्रवृत्ति की राशि पर आयकर लगता है?", "tax"),
    ("சக்ஷம் கல்வி உதவித்தொகைக்கு வருமான வரி உண்டா?", "tax"),
    ("What is the last date to apply for the Rural Girls' Incentive Scheme this year?", "deadline"),
    ("How many students received the Top Class scholarship last year?", "statistics"),
    ("What is the success rate of applications for the Pre-Matric Scholarship?", "statistics"),
    ("Can the Pragati scholarship be transferred to a sibling?", "transfer"),
    ("Does the fellowship cover PhD programmes abroad?", "abroad"),
])
def test_aspect_detected(msg, name):
    assert name in [a.name for a in aspects.detect(msg)]


@pytest.mark.parametrize("msg", [
    "How much money does it give?", "What documents do I need?", "How do I apply?",
    "What is the income limit for the Saksham scholarship?", "Is there an age limit?",
])
def test_ordinary_questions_have_no_aspect(msg):
    assert aspects.detect(msg) == ()


def test_aspect_needs_passage_that_states_it():
    tax = aspects.detect("Is the amount taxable?")
    assert not aspects.supports("₹50,000/- per annum for every year of study.", tax)
    assert aspects.supports("The scholarship amount is exempt from income tax.", tax)
    deadline = aspects.detect("What is the last date to apply?")
    assert not aspects.supports("Apply online through the National Scholarship Portal.", deadline)
    assert aspects.supports("Applications must be submitted on or before 31st October.", deadline)
    assert aspects.supports("The portal closes on 15 Nov each year.", deadline)
    assert aspects.supports("Anything at all.", ())


def test_pick_excerpts_returns_nothing_when_aspect_unstated():
    from app.chat.pipeline import pick_excerpts
    from app.chat.retrieval import Section
    s = Section("x-bene-01", "x", "benefits", None, "₹50,000/- per annum for every year of study.")
    assert pick_excerpts([s], "Is the Saksham scholarship amount taxable?", "scheme_fact", True,
                         ("benefits",), "Saksham Scholarship") == []
    assert pick_excerpts([s], "How much does the Saksham scholarship give?", "scheme_fact", True,
                         ("benefits",), "Saksham Scholarship")


@pytest.mark.parametrize("msg,named,intent", [
    ("Can the Pragati scholarship be transferred to a sibling?", False, "scheme_fact"),
    ("How many students received the Top Class scholarship last year?", False, "scheme_fact"),
    ("What is the last date to apply for this scheme?", True, "scheme_fact"),
    ("Does the National Fellowship for Students with Disabilities cover PhD programmes abroad?", True,
     "scheme_fact"),
    ("scholarships to study abroad for SC students", False, "find_schemes"),
    ("Find other scholarships like the Pragati scholarship", True, "find_schemes"),
])
def test_specific_or_named_questions_are_fact_questions(msg, named, intent):
    r = route(msg, scheme_known=named, scheme_named=named)
    assert r is not None and r.intent == intent
