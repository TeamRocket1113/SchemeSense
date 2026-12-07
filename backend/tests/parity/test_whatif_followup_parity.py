"""Phase 4 parity: what-if and follow-up counts against reference/engine.py.

- what_if: for a single change, the set of (scheme, before, after) status changes must equal the
  reference's `Engine.what_if`.
- smallest_changes: for every suggestion the reference makes, re-running the port's what-if with
  the same (attribute, value) must move exactly the same number of schemes out of NOT_ELIGIBLE.
- follow_up: the port's raw counter must reproduce the reference's top-5 counts.

Profiles with a `state` only: the reference raises KeyError when a what-if changes the scheme
set, and the UI always has a state. `state` itself is never changed here for the same reason.
"""

import random

import pytest

from app.eligibility import followup, whatif
from tests.parity.profiles import ProfileGenerator
from tests.scenario_profiles import SCENARIO_PROFILES

SEED = 4404
N_WHAT_IF_PROFILES = 30
CHANGES_PER_PROFILE = 3
N_SMALLEST_PROFILES = 10


def _profiles(port_engine, n):
    gen = ProfileGenerator(port_engine.rb, seed=SEED)
    out = [(f"scenario:{k}", p.to_engine_dict()) for k, p in SCENARIO_PROFILES.items()]
    out += [(f"random#{i}", p) for i, p in enumerate(gen.profiles(n * 3))]
    return [(lbl, p) for lbl, p in out if p.get("state") and p.get("applicant_type", "individual") == "individual"]


def _ref_changes(ref_result):
    return {(c["scheme_id"], c["before"], c["after"]) for c in ref_result["changes"]}


def _port_changes(base, new):
    return {(b.scheme_id, b.status.value, a.status.value) for b, a in whatif.status_changes(base, new)}


def test_what_if_single_change_matches_reference(reference_engine, port_engine):
    profiles = _profiles(port_engine, N_WHAT_IF_PROFILES)[:N_WHAT_IF_PROFILES]
    donor = ProfileGenerator(port_engine.rb, seed=SEED + 1)
    rnd = random.Random(SEED)
    checked = moved = 0
    failures = []
    for label, p in profiles:
        ref_base = reference_engine.evaluate_all(p)
        port_base = port_engine.evaluate_all(p)
        # changes drawn from another random profile's values (any structured attribute but state)
        other = {k: v for k, v in donor.profile().items()
                 if k not in ("state", "declarations", "applicant_type", "include_non_individual")}
        for attr in rnd.sample(sorted(other), min(CHANGES_PER_PROFILE, len(other))):
            value = other[attr]
            ref = reference_engine.what_if(p, attr, value, ref_base)
            _, new = whatif.run_what_if(port_engine, p, {attr: value}, port_base)
            a, b = _ref_changes(ref), _port_changes(port_base, new)
            checked += 1
            moved += len(a)
            if a != b:
                failures.append(f"[{label}] {attr}={value!r}: only reference {sorted(a - b)[:3]}, "
                                f"only port {sorted(b - a)[:3]}")
            assert ref["is_fixed_attribute"] == (attr in whatif.FIXED_ATTRIBUTES)
            assert ref["disclaimer"] == whatif.disclaimers.WHAT_IF
    print(f"\nwhat-if parity: {checked} single changes on {len(profiles)} profiles, {moved} status changes")
    assert moved > 0, "no what-if moved any scheme; the comparison proves nothing"
    assert not failures, "\n".join(failures[:20])


def test_smallest_changes_counts_match_reference(reference_engine, port_engine):
    profiles = _profiles(port_engine, N_SMALLEST_PROFILES)[:N_SMALLEST_PROFILES]
    compared = 0
    failures = []
    for label, p in profiles:
        ref_base = reference_engine.evaluate_all(p)
        port_base = port_engine.evaluate_all(p)
        for s in reference_engine.smallest_changes(p, ref_base)["suggestions"]:
            _, new = whatif.run_what_if(port_engine, p, {s["attribute"]: s["value"]}, port_base)
            n = whatif.summarise(whatif.status_changes(port_base, new))["no_longer_failing"]
            compared += 1
            if n != s["schemes_no_longer_failing"]:
                failures.append(f"[{label}] {s['attribute']}={s['value']}: reference "
                                f"{s['schemes_no_longer_failing']}, port {n}")
    print(f"\nsmallest_changes parity: {compared} reference suggestions re-run on {len(profiles)} profiles")
    assert compared > 0
    assert not failures, "\n".join(failures[:20])


def test_port_suggestions_agree_with_reference_where_both_propose(reference_engine, port_engine):
    """Where the port lists the same (attribute, value) as the reference, the counts agree."""
    overlap = 0
    for label, p in _profiles(port_engine, N_SMALLEST_PROFILES)[:N_SMALLEST_PROFILES]:
        ref = {(s["attribute"], s["value"]): s["schemes_no_longer_failing"]
               for s in reference_engine.smallest_changes(p)["suggestions"]}
        port = whatif.suggestions(port_engine, p)
        for s in port["changeable"] + port["fixed"]:
            if (s["attribute"], s["value"]) in ref:
                overlap += 1
                assert s["schemes_no_longer_failing"] == ref[(s["attribute"], s["value"])], label
    assert overlap > 0


@pytest.mark.parametrize("n_profiles", [60])
def test_follow_up_counts_match_reference(reference_engine, port_engine, n_profiles):
    gen = ProfileGenerator(port_engine.rb, seed=SEED + 2)
    cases = [(k, p.to_engine_dict()) for k, p in SCENARIO_PROFILES.items()]
    cases += [(f"random#{i}", p) for i, p in enumerate(gen.profiles(n_profiles))]
    nonempty = 0
    for label, p in cases:
        ref = reference_engine.follow_up(p)
        ours = followup.unknown_counts(port_engine.evaluate_all(p))
        assert [n for _, n in ref] == [n for _, n in ours.most_common(5)], label
        for a, n in ref:
            assert ours[a] == n, (label, a)
        nonempty += bool(ref)
    assert nonempty > 0
