"""Follow-up efficiency (CLAUDE.md section 9): questions to a stable shortlist vs a full questionnaire.

Simulation: start from a Tamil Nadu student profile with nothing else filled in. Repeatedly ask
the smart follow-up question and answer it from a fixed "true" profile (attributes the true
profile has no value for are answered "Prefer not to say", i.e. skipped). Stop when the
follow-up has nothing left to ask.

Recorded and printed:
- questions asked until the follow-up is done;
- questions after which the shortlist (schemes not NOT_ELIGIBLE / NOT_APPLICABLE) stops changing,
  both as a set of schemes and as scheme -> status;
- the size of a full questionnaire (every structured attribute not pre-filled), and the number
  of those attributes that any Tamil Nadu / Pan India rule actually uses.

The final shortlist must equal the one obtained by entering the whole true profile at once:
the follow-up may skip questions, but it must not lose any scheme.
"""

from typing import Any

import pytest

from app.eligibility import EligibilityEngine, EligibilityStatus, Profile, load_rulebook
from app.eligibility.followup import follow_up
from app.vocab import PROFILE_FIELDS

START = Profile(state="Tamil Nadu", student_status=True)

# The "true" applicant: scenario-1 student with every other structured attribute answered.
TRUTH = Profile(
    state="Tamil Nadu", domicile="Tamil Nadu", citizenship="indian", age=21, gender="female",
    social_category="OBC", religion="HINDU", minority_community=False, marital_status="unmarried",
    rural_or_urban="rural", annual_family_income=180000, monthly_family_income=15000, annual_income=0,
    monthly_income=0, bpl_status=False, student_status=True, education_level="class_12",
    current_course_level="undergraduate", institution_type="government", marks_percentage=82, cgpa=8.2,
    disability=False, disability_percentage=0, family_member_disability=False, orphan_status=False,
    pregnant_or_lactating=False, senior_citizen=False, government_employee=False,
    family_member_government_employee=False, income_tax_payer=False, family_income_tax_payer=False,
    receives_pension=False, owns_agricultural_land=False, land_holding_area=0, residence_duration_years=21,
    family_member_age=48, occupation=[], registration_status=[], existing_benefits=[], employment_status=[],
)   # farmer_category deliberately absent: a student has no answer, so it is skipped

OPEN = (EligibilityStatus.ELIGIBLE, EligibilityStatus.LIKELY_ELIGIBLE_VERIFICATION_REQUIRED,
        EligibilityStatus.POSSIBLY_ELIGIBLE)


@pytest.fixture(scope="module")
def engine(db_engine) -> EligibilityEngine:
    return EligibilityEngine(load_rulebook(db_engine))


def shortlist(engine, profile) -> dict[str, str]:
    return {k: r.status.value for k, r in engine.evaluate_all(profile).items() if r.status in OPEN}


def last_change(history: list[Any]) -> int:
    """Number of questions after which the value no longer changed."""
    n = 0
    for i in range(1, len(history)):
        if history[i] != history[i - 1]:
            n = i
    return n


def test_follow_up_efficiency_tamil_nadu_student(engine, capsys):
    truth = TRUTH.to_engine_dict()
    profile = START.to_engine_dict()
    skipped: set[str] = set()
    asked: list[tuple[str, int, str]] = []
    statuses = [shortlist(engine, profile)]

    for _ in range(len(PROFILE_FIELDS) + 1):       # cannot need more than one question per attribute
        fu = follow_up(engine, profile, skipped=skipped)
        if fu["done"]:
            break
        attr, n = fu["question"]["attribute"], fu["question"]["resolves_count"]
        assert attr not in profile and attr not in skipped, f"{attr} asked twice"
        if attr in truth:
            profile[attr] = truth[attr]
            asked.append((attr, n, "answered"))
        else:
            skipped.add(attr)
            asked.append((attr, n, "skipped"))
        statuses.append(shortlist(engine, profile))
    else:
        pytest.fail("follow-up never finished")

    final = statuses[-1]
    full = shortlist(engine, truth)
    assert final == full, "follow-up lost or mis-classified schemes compared with the full profile"

    sets = [frozenset(s) for s in statuses]
    q_done = len(asked)
    q_stable_set = last_change(sets)
    q_stable_status = last_change(statuses)

    prefilled = set(START.to_engine_dict()) & set(PROFILE_FIELDS)
    questionnaire = [a for a in PROFILE_FIELDS if a not in prefilled]
    used = {c.attribute for sid in engine.rb.ids_for_state("Tamil Nadu")
            for gid in engine.rb.schemes[sid].roots for c in _conditions(engine, gid)}
    relevant = [a for a in questionnaire if a in used]

    assert q_stable_set <= q_stable_status <= q_done <= len(questionnaire)

    with capsys.disabled():
        print("\n=== Follow-up efficiency (CLAUDE.md section 9) — Tamil Nadu student ===")
        print(f"start profile: {sorted(prefilled)}; schemes evaluated: {len(engine.evaluate_all(profile))}")
        print(f"{'#':>3}  {'attribute':<28} {'resolves':>8}  {'answer':<8} {'shortlist':>9}  "
              f"{'likely':>6} {'possibly':>8}")
        print(f"{0:>3}  {'(start)':<28} {'':>8}  {'':<8} {len(statuses[0]):>9}  "
              f"{_n(statuses[0], 'LIKELY'):>6} {_n(statuses[0], 'POSSIBLY'):>8}")
        for i, (a, n, how) in enumerate(asked, 1):
            s = statuses[i]
            print(f"{i:>3}  {a:<28} {n:>8}  {how:<8} {len(s):>9}  {_n(s, 'LIKELY'):>6} {_n(s, 'POSSIBLY'):>8}")
        print(f"questions until the follow-up is done:            {q_done}")
        print(f"questions until the shortlist (set) stops changing:    {q_stable_set}")
        print(f"questions until shortlist statuses stop changing:      {q_stable_status}")
        print(f"full questionnaire (structured attributes not pre-filled): {len(questionnaire)}")
        print(f"  of which used by any Tamil Nadu / Pan India rule:        {len(relevant)}")
        print(f"final shortlist: {len(final)} schemes ({_n(final, 'LIKELY')} likely, "
              f"{_n(final, 'POSSIBLY')} possibly) — identical to entering the full profile")


def _n(s: dict[str, str], kind: str) -> int:
    return sum(kind in v for v in s.values())


def _conditions(engine, gid):
    g = engine.rb.groups[gid]
    yield from g.conditions
    for ch in g.children:
        yield from _conditions(engine, ch)
