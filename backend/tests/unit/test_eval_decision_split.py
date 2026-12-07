"""Decision accuracy split (eval/metrics.py section 2b): subsets come from the gold files only."""

from __future__ import annotations

from eval.metrics import decision_split, rule_verdicts


def label(cid: str, sid: str, ok: str = "", missing: str = "") -> dict:
    return {"condition_id": cid, "scheme_id": sid, "gold_is_correct_yes_no": ok, "missing_condition_text": missing}


CONDS = {"A": {"A-c1", "A-c2"}, "B": {"B-c1"}, "C": {"C-c1", "C-c2"}, "D": {"D-c1"}}
LABELS = [
    label("A-c1", "A", "yes"), label("A-c2", "A", "yes"),     # A: all correct
    label("B-c1", "B", "no"),                                  # B: labelled error
    label("C-c1", "C", "yes"),                                 # C: one condition unlabelled
    label("D-c1", "D", "yes"), label("", "D", missing="income limit not captured"),  # D: missed requirement
]


def test_rule_verdicts():
    assert rule_verdicts(LABELS, CONDS) == {"A": "correct", "B": "errors", "C": "unlabelled", "D": "errors"}


def test_scheme_missing_from_sheet_is_unlabelled():
    assert rule_verdicts([], {"X": {"X-c1"}}) == {"X": "unlabelled"}


def row(sid: str, expected: str, got: str, extra: list[str] | None = None) -> dict:
    return {"scheme_id": sid, "expected": expected, "not_used_by_schemesense": extra or [],
            "systems": {"ours": {"decision": got}}}


def test_split_subsets_and_engine_accuracy():
    decs = [
        row("A", "ELIGIBLE", "ELIGIBLE"),
        row("A", "NOT_ELIGIBLE", "NOT_ELIGIBLE"),
        row("A", "ELIGIBLE", "CANNOT_TELL", ["year_of_study (not a SchemeSense profile attribute)"]),
        row("B", "ELIGIBLE", "NOT_ELIGIBLE"),
        row("C", "ELIGIBLE", "ELIGIBLE"),
    ]
    sp = decision_split(decs, LABELS, CONDS)
    assert sp["end_to_end"]["correct"] == 3 and sp["end_to_end"]["n"] == 5
    assert (sp["profile_expressible"]["correct"], sp["profile_expressible"]["n"]) == (3, 4)
    assert (sp["profile_has_extra_facts"]["correct"], sp["profile_has_extra_facts"]["n"]) == (0, 1)
    assert (sp["rules_verified_correct"]["correct"], sp["rules_verified_correct"]["n"]) == (2, 3)
    assert (sp["rules_with_labelled_error"]["correct"], sp["rules_with_labelled_error"]["n"]) == (0, 1)
    assert (sp["rules_not_labelled"]["correct"], sp["rules_not_labelled"]["n"]) == (1, 1)
    # Engine accuracy: verified rules AND expressible profile -> only the two A rows without extra facts.
    assert (sp["engine_accuracy"]["correct"], sp["engine_accuracy"]["n"]) == (2, 2)
    assert sp["value"] == 1.0
    assert sp["schemes_not_labelled"] == ["C"]


def test_wrong_decisions_are_never_dropped_from_a_subset():
    decs = [row("A", "ELIGIBLE", "NOT_ELIGIBLE"), row("A", "ELIGIBLE", "ELIGIBLE")]
    sp = decision_split(decs, LABELS, CONDS)
    assert sp["engine_accuracy"]["n"] == 2 and sp["value"] == 0.5


def test_null_with_reason_when_nothing_is_labelled():
    sp = decision_split([row("X", "ELIGIBLE", "ELIGIBLE")], [], {"X": {"X-c1"}})
    assert sp["value"] is None
    assert sp["engine_accuracy"]["value"] is None and "prefill_gold --add-profile-schemes" in sp["engine_accuracy"]["reason"]
    assert sp["end_to_end"]["value"] == 1.0


def test_rows_with_errors_are_excluded_and_empty_run_is_null():
    errored = {"scheme_id": "A", "expected": "ELIGIBLE", "systems": {"ours": {"error": "boom"}}}
    assert decision_split([errored], LABELS, CONDS)["value"] is None
