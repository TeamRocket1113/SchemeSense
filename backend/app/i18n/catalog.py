"""String catalogs for server-rendered text in English, Hindi and Tamil (CLAUDE.md rule 14).

English is the source: it is built from the modules that already hold the English wording
(vocab, labels, disclaimers, life events) plus the templates below, so the English output is
unchanged. `locales/hi.json` and `locales/ta.json` hold the same keys; tests require the key sets
and the `{placeholders}` of every entry to match English exactly.

Templates carry placeholders only. Numbers, amounts, scheme names and source sentences are
rendered by code (Indian digit grouping kept) and substituted after the template is chosen, so
no figure ever passes through a translation. Eligibility rules are never translated: source
sentences stay in English everywhere.
"""

from __future__ import annotations

import json
import string
from functools import cache
from pathlib import Path
from typing import Any

from app.i18n.context import LANGS, current_lang

LOCALE_DIR = Path(__file__).with_name("locales")

# Scheme categories as displayed in the dataset (scheme_categories.value_display). Keys are the
# normalised values; tests check this table against the database.
CATEGORY_DISPLAY: dict[str, str] = {
    "agriculture_rural_environment": "Agriculture, Rural & Environment",
    "banking_financial_services_and_insurance": "Banking, Financial Services and Insurance",
    "business_entrepreneurship": "Business & Entrepreneurship",
    "education_learning": "Education & Learning",
    "health_wellness": "Health & Wellness",
    "housing_shelter": "Housing & Shelter",
    "it_communications": "IT & Communications",
    "public_safety_law_justice": "Public Safety, Law & Justice",
    "science": "Science",
    "skills_employment": "Skills & Employment",
    "social_welfare_empowerment": "Social welfare & Empowerment",
    "sports_culture": "Sports & Culture",
    "transport_infrastructure": "Transport & Infrastructure",
    "travel_tourism": "Travel & Tourism",
    "utility_sanitation": "Utility & Sanitation",
    "women_and_child": "Women and Child",
}

# Templates (English). Each must reproduce the wording the API returned before Phase 11.
TEMPLATES: dict[str, str] = {
    # ---- condition rows (app.eligibility.explain)
    "result.PASS": "Passes", "result.FAIL": "Fails", "result.UNKNOWN": "Unknown",
    "result_label.PASS": "✓ Pass", "result_label.FAIL": "✕ Fail", "result_label.UNKNOWN": "? Unknown",
    "req.at_most": "at most {v}", "req.less_than": "less than {v}",
    "req.at_least": "at least {v}", "req.more_than": "more than {v}",
    "req.between": "between {lo} and {hi}",
    "req.not": "not {v}",
    "req.one_of": "one of {list}",
    "req.any_of": "any of {list}",
    "req.includes": "includes {v}",
    "req.not_includes": "does not include {v}",
    "req.provided": "provided", "req.not_provided": "not provided",
    "clause.be": "be {v}", "clause.not_be": "not be {v}",
    "clause.include": "include {v}", "clause.not_include": "not include {v}",
    "join.or": "{head} or {last}", "join.and": "{head} and {last}", "join.sep": ", ",
    "qty.INR": "₹{n}", "qty.percent": "{n}%", "qty.points_out_of_10": "{n} out of 10",
    "qty.years.one": "{n} year", "qty.years.many": "{n} years",
    "qty.hectare.one": "{n} hectare", "qty.hectare.many": "{n} hectares",
    "qty.acre.one": "{n} acre", "qty.acre.many": "{n} acres",
    "qty.other": "{n} {unit}",
    "value.none_list": "none",
    "reason.not_answered": "not answered",
    "reason.not_provided": "not provided",
    "reason.not_on_scale": "cannot compare: the value is not on the education scale",
    "reason.unit": "cannot compare: the rule's unit ({unit}) has no fixed conversion to hectares",
    "reason.cannot_compare": "cannot compare these values",
    "tail.with_reason": "{result} ({reason})",
    "decl.requirement": "confirmed by you (self-declaration)",
    "line.attr": "{label} must {clause} — you entered {user} → {tail}",
    "line.attr_missing": "{label} must {clause} — not provided → {result}",
    "line.decl": "{question} — you answered {answer} → {result}",
    "line.decl_missing": "{question} — not answered → {result}",
    "group.all": "All of the following",
    "group.any": "Any one of the following",
    "role.conditional_scope": "Conditional rule: applies only in the case described",
    "role.conditional_scope_body": "What is required in that case (all of)",
    "role.labelled_scenarios": "Any one of these scenarios",
    "role.scenario": "Scenario (all of)",
    "role.exclusion_list": "None of these may apply",
    # ---- statuses and cards
    "status.ELIGIBLE": "Eligible",
    "status.LIKELY_ELIGIBLE_VERIFICATION_REQUIRED": "Likely eligible — verification required",
    "status.POSSIBLY_ELIGIBLE": "Possibly eligible",
    "status.NOT_ELIGIBLE": "Not eligible",
    "status.NOT_APPLICABLE": "Not applicable to this applicant type",
    "status.no_rules": "Possibly eligible — no rules could be extracted; check the official page",
    "na.non_individual": "scheme targets non-individual applicants",
    "na.no_rules_for_type": "no eligibility rules for applicant type '{type}'",
    "link.apply": "Apply", "link.official": "Official page",
    "states.pan_india": "Central (Pan India)",
    # ---- what-if and follow-up
    "whatif.cond_edu": "{label} were {value} or higher",
    "whatif.cond_at_least": "{label} were at least {value}",
    "whatif.cond_at_most": "{label} were at most {value}",
    "whatif.part_likely": "{n} likely eligible",
    "whatif.part_possibly": "{n} possibly eligible",
    "whatif.sentence.one": "If {cond}, {n} scheme would no longer fail ({parts}).",
    "whatif.sentence.many": "If {cond}, {n} schemes would no longer fail ({parts}).",
    "whatif.fixed_note": ("This is a fixed fact about a person. It is shown only to explain how the rule works, "
                          "not as something to change."),
    "followup.why.one": "This detail is needed by {n} scheme that are still possibly eligible.",
    "followup.why.many": "This detail is needed by {n} schemes that are still possibly eligible.",
    "household.who_household": "household",
    "household.why.one": "This detail ({who}) is needed in {n} member–scheme pair that are still possibly eligible.",
    "household.why.many": "This detail ({who}) is needed in {n} member–scheme pairs that are still possibly eligible.",
    "life_event.note": ("These fields are suggestions from the life event you picked. Check and edit them before "
                        "seeing results; nothing has been evaluated yet."),
    # ---- benefits and scholarship estimates
    "amount.range": "{lo} to {hi}", "amount.up_to": "up to {v}", "amount.at_least": "at least {v}",
    "amount.with_frequency": "{amount} {frequency}",
    "amount.not_stated": "Amount not stated in the source",
    "amount.outlay": "Scheme outlay, not a per-person amount",
    "amount.frequency_not_stated": "(frequency not stated)",
    "amount.combined_label": "Estimated combined range (derived)",
    "scholarship.warning": ('{scheme} says: "{clause}" You are also pursuing {others}. '
                            "Check the official page to confirm whether these can be held together."),
    # ---- chat (app.chat.pipeline, app.chat.actions)
    "chat.closest_match": "**{scheme}** (the closest match to your question)",
    "chat.need_profile": ("I need a few details about you to check this. Answer the questions in your profile and I "
                          "will check every scheme condition by condition. Your details stay in this browser "
                          "session."),
    "chat.scheme_status": "**{scheme}**: {status}.",
    "chat.failed_intro": "These mandatory conditions are not met with your details:",
    "chat.unknown_intro": "These details are still needed to decide:",
    "chat.all_met": ("Every mandatory condition extracted for this scheme is met by your details. "
                     "The rules are unverified, so confirm on the official page."),
    "chat.reason": "Reason: {reason}.",
    "chat.more_lines": "…and {n} more in the full check.",
    "chat.summary": ("With the details in your profile, **{likely}** schemes are likely eligible "
                     "(verification required), **{possibly}** are possibly eligible (some details are "
                     "unknown) and **{not_eligible}** are not eligible, out of **{checked}** checked."),
    "chat.summary_scholarship": ("With the details in your profile, **{likely}** scholarship schemes are likely "
                                 "eligible (verification required), **{possibly}** are possibly eligible (some "
                                 "details are unknown) and **{not_eligible}** are not eligible, out of "
                                 "**{checked}** checked."),
    "chat.likely_list": "Likely eligible:",
    "chat.possibly_list": "Possibly eligible (fewest unknown details first):",
    "chat.which_income": ("Which income do you mean? Annual and monthly, family and personal incomes are separate "
                          "details and are never converted into each other."),
    "chat.whatif_intro": "These changes to your details would alter the results:",
    "chat.whatif_none": "No single change to a changeable detail would move a scheme out of Not eligible.",
    "chat.whatif_cond": "{label} were {value}",
    "chat.whatif_one": "If {cond}, **{n}** scheme would no longer fail",
    "chat.whatif_many": "If {cond}, **{n}** schemes would no longer fail",
    "chat.whatif_parts": " ({parts})",
    "chat.whatif_newly": " and **{n}** would newly fail",
    "chat.whatif_end": ".",
    "chat.no_match": "I could not find schemes matching that. Try other words or browse all schemes.",
    "chat.no_multilingual": (" Searching in Hindi or Tamil needs the multilingual search model, which is not "
                             "available right now."),
    "chat.matches": "Schemes that match your question:",
    "chat.matches_state": "Schemes that match your question in {state} and central schemes:",
    "chat.match_status": " — {status} with your details",
    "chat.open_checklist": "Opening your readiness checklist.",
    "chat.official_here": "Here is the official page.",
    "chat.no_official": "No official page is listed for this scheme.",
    "chat.opening": "Opening **{scheme}**.",
    "chat.search_here": "You can search all schemes from here.",
    "chat.thanks": "You're welcome. Ask me about any scheme whenever you like.",
    "chat.hello": ("Hello! I can find government schemes, check whether your profile meets each scheme's "
                   "conditions, show what would change a result, list the documents you need and explain how to "
                   "apply. Facts about a scheme always cite the scheme text."),
    "chat.english_kept": ("Some of this answer is shown in the official English text because a checked "
                          "translation is not available."),
    "action.open_scheme": "Open {scheme}",
    "action.open_cited": "See the cited text in {scheme}",
    "action.official": "Official page: {scheme}",
    "action.guidelines": "Official guidelines: {scheme}",
    "action.apply": "Apply: {scheme}",
    "action.view_eligibility": "See the condition-by-condition check",
    "action.add_checklist": "Add {scheme} to my checklist",
    "action.open_checklist": "Open my checklist",
    "action.what_if": "Try: {label} = {value}",
    "action.follow_up": "Answer: {label}",
    "action.search": "Search all schemes",
    # ---- translation of scheme text
    "translation.rejected": "A machine translation was rejected by the automatic check, so the official English is shown.",
    "translation.unavailable": "Translation is not available right now, so the official English is shown.",
}


def _humanise(s: str) -> str:
    """The English fallback of app.eligibility.explain.format_value: snake_case -> Sentence case,
    anything else (SC, OBC, proper names) as stored."""
    import re
    return s.replace("_", " ").capitalize() if re.fullmatch(r"[a-z0-9_]+", s) else s


@cache
def english() -> dict[str, str]:
    """Every English string keyed for translation. Built lazily (avoids import cycles)."""
    from app import disclaimers
    from app.eligibility.questions import allowed_values
    from app.life_events import LIFE_EVENTS
    from app.schemes.detail import FREQUENCY_LABELS
    from app.schemes.labels import DOCUMENT_LABELS, SOURCE_TYPE_LABELS, VERIFICATION_BADGES
    from app.vocab import ATTRIBUTE_LABELS, PROFILE_FIELDS, STATES, VALUE_LABELS

    d: dict[str, str] = {}
    for a, label in ATTRIBUTE_LABELS.items():
        d[f"attr.{a}"] = label
    for a, (input_type, _unit, q) in PROFILE_FIELDS.items():
        d[f"question.{a}"] = q
    values: dict[str, str] = dict(VALUE_LABELS)
    for a, (input_type, _unit, _q) in PROFILE_FIELDS.items():
        if input_type in ("enum", "enum_list") and a not in ("state", "domicile"):
            for v in allowed_values(a):
                values.setdefault(v, _humanise(v))
    for v in allowed_values("applicant_type"):
        values.setdefault(v, _humanise(v))
    for v, label in values.items():
        d[f"value.{v}"] = label
    d["value.true"], d["value.false"] = "Yes", "No"
    for s in STATES:
        d[f"state.{s}"] = s
    d["state.Pan India"] = "Pan India"
    for k, label in DOCUMENT_LABELS.items():
        d[f"doc.{k}"] = label
    for k, label in SOURCE_TYPE_LABELS.items():
        d[f"source_type.{k}"] = label
    for k, (label, note) in VERIFICATION_BADGES.items():
        d[f"verification.{k}.label"], d[f"verification.{k}.note"] = label, note
    for k, label in FREQUENCY_LABELS.items():
        d[f"frequency.{k}"] = label
    for k, label in CATEGORY_DISPLAY.items():
        d[f"category.{k}"] = label
    for name in ("RESULTS", "DATA", "WHAT_IF", "PRIVACY", "HOUSEHOLD", "BENEFIT_ESTIMATE", "SCHOLARSHIP_COMBINATION",
                 "CHAT", "NOT_IN_SOURCE", "DEADLINE_NOTE"):
        d[f"disclaimer.{name.lower()}"] = getattr(disclaimers, name)
    for e in LIFE_EVENTS:
        d[f"event.{e.id}.title"], d[f"event.{e.id}.description"] = e.title, e.description
    d.update(TEMPLATES)
    return d


@cache
def locale(lang: str) -> dict[str, str]:
    if lang == "en":
        return english()
    path = LOCALE_DIR / f"{lang}.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    return {k: v for k, v in data.items() if not k.startswith("_")}


def placeholders(s: str) -> set[str]:
    return {f for _, f, _, _ in string.Formatter().parse(s) if f}


def t(key: str, lang: str | None = None, **kw: Any) -> str:
    """The string for `key` in `lang` (default: the request's language), with values filled in.

    A key missing from a translation falls back to English (tests keep the catalogs complete).
    """
    lang = lang or current_lang()
    en = english()
    s = locale(lang).get(key) if lang in LANGS else None
    if s is None:
        s = en[key]
    return s.format(**kw) if kw else s


def t_opt(key: str, default: str, lang: str | None = None) -> str:
    """Like `t` for keys built from data (an enum value, a document type): `default` when unknown."""
    lang = lang or current_lang()
    s = locale(lang).get(key) if lang in LANGS else None
    if s is None:
        s = english().get(key)
    return default if s is None else s
