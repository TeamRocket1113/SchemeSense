"""Three-valued AND / OR truth tables over every PASS/FAIL/UNKNOWN combination."""

import itertools

import pytest

from app.eligibility.logic import FAIL, PASS, UNKNOWN, tri_and, tri_or

P, F, U = PASS, FAIL, UNKNOWN

# Explicit two-input tables (Kleene strong three-valued logic).
AND_TABLE = {
    (P, P): P, (P, F): F, (P, U): U,
    (F, P): F, (F, F): F, (F, U): F,
    (U, P): U, (U, F): F, (U, U): U,
}
OR_TABLE = {
    (P, P): P, (P, F): P, (P, U): P,
    (F, P): P, (F, F): F, (F, U): U,
    (U, P): P, (U, F): U, (U, U): U,
}


@pytest.mark.parametrize(("a", "b"), list(AND_TABLE))
def test_and_two_inputs(a, b):
    assert tri_and([a, b]) == AND_TABLE[(a, b)]


@pytest.mark.parametrize(("a", "b"), list(OR_TABLE))
def test_or_two_inputs(a, b):
    assert tri_or([a, b]) == OR_TABLE[(a, b)]


@pytest.mark.parametrize("v", [P, F, U])
def test_single_member_is_identity(v):
    assert tri_and([v]) == v
    assert tri_or([v]) == v


def test_empty_group_is_pass():
    # A group with no deciding (mandatory) member never blocks (reference semantics).
    assert tri_and([]) == PASS
    assert tri_or([]) == PASS


def _expected_and(vals):
    if FAIL in vals:
        return FAIL
    return PASS if all(v == PASS for v in vals) else UNKNOWN


def _expected_or(vals):
    if PASS in vals:
        return PASS
    return FAIL if all(v == FAIL for v in vals) else UNKNOWN


@pytest.mark.parametrize("n", [1, 2, 3, 4])
def test_every_combination_up_to_four_members(n):
    for combo in itertools.product([P, F, U], repeat=n):
        assert tri_and(combo) == _expected_and(combo), combo
        assert tri_or(combo) == _expected_or(combo), combo
        # order never matters
        for perm in itertools.permutations(combo):
            assert tri_and(perm) == tri_and(combo)
            assert tri_or(perm) == tri_or(combo)


def test_unknown_never_becomes_pass():
    for n in range(1, 5):
        for combo in itertools.product([P, U], repeat=n):
            if U in combo:
                assert tri_and(combo) == UNKNOWN


def test_accepts_plain_strings_like_the_reference():
    assert tri_and(["PASS", "UNKNOWN"]) == "UNKNOWN"
    assert tri_or(["FAIL", "PASS"]) == "PASS"
