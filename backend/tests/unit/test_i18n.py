"""Phase 11 unit tests: catalogs, templates, number guard, glossary masking, guarded translation.

Fake translators stand in for Bhashini and LLMs (none is configured here), so these tests check
the protection around a translator, not the quality of any real translation.
"""

from __future__ import annotations

import pytest

from app.eligibility.explain import condition_view, format_quantity, format_requirement
from app.eligibility.models import ConditionResult, Tri
from app.i18n import glossary, numguard
from app.i18n.catalog import english, locale, placeholders, t
from app.i18n.context import localized_iter, use_lang
from app.i18n.service import guarded_translate, unmask

# Templates whose translations may use a different subset of the documented arguments
# (English needs a verb phrase "clause"; Hindi and Tamil use the short "requirement").
ALTERNATIVE_ARGS = {
    "line.attr": {"label", "clause", "requirement", "user", "tail"},
    "line.attr_missing": {"label", "clause", "requirement", "result"},
}


# ------------------------------------------------------------------------------------ catalogs
@pytest.mark.parametrize("lang", ["hi", "ta"])
def test_catalog_has_exactly_the_english_keys(lang):
    en, tr = english(), locale(lang)
    assert set(tr) == set(en), (sorted(set(en) - set(tr))[:10], sorted(set(tr) - set(en))[:10])
    assert all(v.strip() for v in tr.values())


@pytest.mark.parametrize("lang", ["hi", "ta"])
def test_catalog_placeholders_match(lang):
    en, tr = english(), locale(lang)
    for k, s in tr.items():
        if k in ALTERNATIVE_ARGS:
            assert placeholders(s) <= ALTERNATIVE_ARGS[k], k
            assert {"label"} <= placeholders(s), k
        else:
            assert placeholders(s) == placeholders(en[k]), k


@pytest.mark.parametrize("lang", ["hi", "ta"])
def test_catalog_entries_carry_no_figures_of_their_own(lang):
    """Figures are inserted by code; a translated template may only repeat figures English has
    (e.g. "10" in "out of 10", "60" in "Turning 60")."""
    en, tr = english(), locale(lang)
    for k, s in tr.items():
        assert not numguard.OTHER_DIGITS.search(s), k
        assert numguard.figures(s) <= numguard.figures(en[k]), k


def test_english_rendering_unchanged_by_the_catalog():
    with use_lang("en"):
        r = format_requirement("annual_family_income", "less_than_or_equal", 250000, "INR")
        assert (r.text, r.clause) == ("at most ₹2,50,000", "be at most ₹2,50,000")
        assert format_quantity(1, "years") == "1 year"


def _cond(**kw) -> ConditionResult:
    base = dict(condition_id="c1", group_id="g1", attribute="annual_family_income", operator="less_than_or_equal",
                requirement=250000, unit="INR", user_value=320000, result=Tri.FAIL, note=None, is_mandatory=True,
                is_exclusion=False, evaluation_mode="profile_attribute",
                original_source_sentence="Annual family income should not exceed Rs. 2,50,000.",
                source_section_id="x-elig-01", extraction_confidence=0.9, verification_status="UNVERIFIED")
    base.update(kw)
    return ConditionResult(**base)


@pytest.mark.parametrize("lang", ["en", "hi", "ta"])
def test_explanation_numbers_are_inserted_unchanged(lang):
    with use_lang(lang):
        v = condition_view(_cond())
    assert "₹2,50,000" in v["requirement_text"] and v["user_value_text"] == "₹3,20,000"
    assert "₹2,50,000" in v["line"] and "₹3,20,000" in v["line"]
    # The rule's source sentence is never translated.
    assert v["original_source_sentence"] == "Annual family income should not exceed Rs. 2,50,000."
    # Status is never colour-only: the label keeps the icon in every language.
    assert v["result_label"].startswith("✕ ")


def test_explanation_wording_follows_the_language():
    with use_lang("hi"):
        hi = condition_view(_cond())
    with use_lang("ta"):
        ta = condition_view(_cond())
    assert hi["attribute_label"] == "परिवार की वार्षिक आय" and hi["requirement_text"] == "अधिकतम ₹2,50,000"
    assert ta["attribute_label"] == "குடும்பத்தின் ஆண்டு வருமானம்" and ta["requirement_text"] == "அதிகபட்சம் ₹2,50,000"


def test_self_declaration_question_stays_official_english():
    c = _cond(attribute="other_special_conditions", operator="equals", requirement=True, unit=None, user_value=None,
              result=Tri.UNKNOWN, evaluation_mode="self_declaration",
              original_source_sentence="The applicant should not be availing any other scholarship.")
    with use_lang("ta"):
        v = condition_view(c)
    assert v["question_text"] == "The applicant should not be availing any other scholarship."
    assert v["line"].startswith("The applicant should not be availing any other scholarship.")


def test_localized_iter_keeps_the_language_for_every_step():
    def gen():
        for _ in range(3):
            yield t("value.true")
    assert list(localized_iter(gen(), "ta")) == ["ஆம்"] * 3
    assert t("value.true") == "Yes"   # nothing leaks outside the iterator


# --------------------------------------------------------------------------------- number guard
@pytest.mark.parametrize("src,out,reason", [
    ("Rs. 2,50,000 per year for 2 years.", "प्रति वर्ष Rs. 2,50,000, 2 वर्षों तक।", None),
    ("₹28,000 per year.", "प्रति वर्ष ₹28,000।", None),
    ("₹28,000 per year.", "प्रति वर्ष ₹28000।", "figure_missing"),         # regrouped: changed
    ("₹28,000 per year.", "प्रति वर्ष ₹२८,०००।", "figure_in_other_digits"),
    ("₹28,000 per year.", "ஆண்டுக்கு ₹28,000, 2 முறை.", "figure_added_or_changed"),
    ("Age 18 to 40.", "आयु 18 से।", "figure_missing"),
    ("Age 18 to 40.", "आयु ⟦N1⟧ से 40।", "placeholder_left"),
])
def test_number_guard(src, out, reason):
    g = numguard.check(src, out)
    assert g.ok == (reason is None) and g.reason == reason


def test_mask_and_unmask_round_trip():
    masked, figs = numguard.mask_figures("Up to ₹ 50,000 and Rs.1200 for 3 years")
    assert figs == ["₹ 50,000", "Rs.1200", "3"] and "50,000" not in masked
    out, reason = unmask(masked, figs, [])
    assert reason is None and out == "Up to ₹ 50,000 and Rs.1200 for 3 years"
    _, reason = unmask(masked.replace("⟦N2⟧", ""), figs, [])
    assert reason == "placeholder_mismatch"


# ------------------------------------------------------------------------------------- glossary
def test_glossary_terms_are_restored_as_approved_renderings():
    m = glossary.mask_terms("Submit your Aadhaar card and community certificate for the Post-Matric scholarship.",
                            "hi")
    assert "Aadhaar" not in m.text and "Post-Matric" not in m.text
    assert "आधार कार्ड" in m.restore and "पोस्ट-मैट्रिक (Post-Matric)" in m.restore
    # longest term first: "Aadhaar card" is one token, not "Aadhaar" + " card"
    assert m.found.index("Aadhaar card") >= 0 and "Aadhaar" not in m.found


def test_glossary_acronyms_match_case_sensitively_and_names_stay_english():
    m = glossary.mask_terms("SC/ST students. The scholarship is first come, first served.", "ta",
                            keep_english=["Chief Minister's Scholarship"])
    assert m.text.count("⟦G") == 2   # SC and ST only; "first"/"served" untouched
    m2 = glossary.mask_terms("Apply for the Chief Minister's Scholarship today.", "ta",
                             keep_english=["Chief Minister's Scholarship"])
    assert m2.restore == ("Chief Minister's Scholarship",)


def test_glossary_version_is_stable():
    assert glossary.version() == glossary.version() and glossary.version().startswith("glossary-")


# ---------------------------------------------------------------------------- guarded translate
class FakeTranslator:
    name, version = "fake", "1"

    def __init__(self, fn):
        self.fn = fn
        self.seen: list[str] = []

    def translate(self, text, target_language):
        self.seen.append(text)
        return self.fn(text)


SOURCE = "Students get Rs. 12,000 per year for 2 years. Submit your Aadhaar card and income certificate."


def test_translator_never_sees_figures_or_official_terms():
    tr = FakeTranslator(lambda s: "[hi] " + s)
    out, reason = guarded_translate(tr, SOURCE, "hi")
    assert reason is None
    sent = tr.seen[0]
    assert not any(ch.isdigit() for ch in numguard.TOKEN.sub("", sent))
    assert "12,000" not in sent and "Aadhaar" not in sent and "income certificate" not in sent
    assert "Rs. 12,000" in out and "आधार कार्ड" in out and "आय प्रमाणपत्र (income certificate)" in out


@pytest.mark.parametrize("corrupt,reason", [
    (lambda s: s.replace("⟦N1⟧", ""), "placeholder_mismatch"),
    (lambda s: s.replace("⟦N1⟧", "१२,०००"), "placeholder_mismatch"),
    (lambda s: s + " ⟦N1⟧", "placeholder_mismatch"),
    (lambda s: s.replace("⟦G1⟧", "Aadhar"), "term_missing"),
    (lambda s: s + " 5", "figure_added_or_changed"),
    (lambda s: "", "term_missing"),
])
def test_corrupted_translations_are_rejected(corrupt, reason):
    out, got = guarded_translate(FakeTranslator(corrupt), SOURCE, "hi")
    assert got == reason


def test_empty_translation_is_rejected():
    _, reason = guarded_translate(FakeTranslator(lambda s: "  "), "Apply online through the portal.", "ta")
    assert reason == "empty"


# ------------------------------------------------------- disclaimers agree between UI and API
@pytest.mark.parametrize("lang", ["hi", "ta"])
def test_disclaimers_match_the_frontend_locale(lang):
    import json
    from eval.translation_validation import ui_locales_dir
    d = ui_locales_dir()
    if d is None:
        pytest.fail("Frontend locale files not found: set UI_LOCALES_DIR (docker compose mounts them at /ui_locales).")
    ui = json.loads((d / f"{lang}.json").read_text(encoding="utf-8"))["disclaimers"]
    api = locale(lang)
    for name in ("results", "data", "what_if", "privacy", "household", "benefit_estimate", "scholarship_combination",
                 "chat"):
        assert api[f"disclaimer.{name}"] == ui[name], name
