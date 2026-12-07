"""Scenario 9 (CLAUDE.md section 4): a scheme with multiple applicant groups, OR clauses and
exclusions keeps its full logic tree.

Schemes are picked from the database (2+ distinct root applicant groups, an OR group and a
mandatory structured exclusion), never hard-coded, and the explanation tree returned by
POST /api/eligibility/explain is compared with the stored tree: every group under the selected
roots, its operator, role and mandatory flag, and every condition attached to it. The roots for a
different applicant type must be the other root(s), not a flattened copy.
"""

from collections import defaultdict
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.eligibility.logic import tri_and
from app.main import app

FIND_SCHEMES = text("""
WITH r AS (SELECT scheme_id, count(DISTINCT applicant_group) n_ag
             FROM schemesense.scheme_condition_groups WHERE parent_group_id IS NULL GROUP BY 1),
     o AS (SELECT DISTINCT scheme_id FROM schemesense.scheme_condition_groups WHERE logical_operator = 'OR'),
     e AS (SELECT DISTINCT scheme_id FROM schemesense.scheme_conditions
            WHERE is_exclusion AND is_mandatory AND evaluation_mode = 'profile_attribute')
SELECT s.scheme_id FROM r JOIN o USING (scheme_id) JOIN e USING (scheme_id)
  JOIN schemesense.schemes s USING (scheme_id)
 WHERE r.n_ag >= 2 AND s.evaluate_for_individual_profile
 ORDER BY s.scheme_id
""")


@pytest.fixture(scope="module")
def client(db_engine):
    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="module")
def schemes(db_engine) -> dict[str, dict[str, Any]]:
    with db_engine.connect() as conn:
        ids = [r[0] for r in conn.execute(FIND_SCHEMES)]
        assert ids, "precondition: the data has schemes with several applicant groups, OR clauses and exclusions"
        out = {}
        for sid in ids:
            groups = {r.group_id: dict(r._mapping) for r in conn.execute(text(
                "SELECT group_id, parent_group_id, logical_operator, group_role, applicant_group, is_mandatory "
                "FROM schemesense.scheme_condition_groups WHERE scheme_id = :s"), {"s": sid})}
            conds = defaultdict(set)
            excl = set()
            for r in conn.execute(text(
                    "SELECT condition_id, logical_group_id, is_exclusion FROM schemesense.scheme_conditions "
                    "WHERE scheme_id = :s"), {"s": sid}):
                conds[r.logical_group_id].add(r.condition_id)
                if r.is_exclusion:
                    excl.add(r.condition_id)
            out[sid] = {"groups": groups, "conds": conds, "exclusions": excl}
    return out


def _children(groups, gid):
    return {g for g, row in groups.items() if row["parent_group_id"] == gid}


def _walk(node, seen: dict[str, dict]) -> None:
    seen[node["group_id"]] = node
    for ch in node["children"]:
        _walk(ch, seen)


def _expected_roots(groups, applicant_type):
    roots = set()
    for gid, row in groups.items():
        if row["parent_group_id"] is not None:
            continue
        ag = row["applicant_group"].split("|")
        if applicant_type in ag or ("unspecified" in ag and applicant_type == "individual"):
            roots.add(gid)
    return roots


def _check_tree(client, sid, data, applicant_type, include_non_individual=False):
    profile = {"applicant_type": applicant_type}
    if include_non_individual:
        profile["include_non_individual"] = True
    r = client.post(f"/api/eligibility/explain/{sid}", json={"profile": profile})
    assert r.status_code == 200, r.text
    ex = r.json()
    groups = data["groups"]
    want_roots = _expected_roots(groups, applicant_type)
    if not want_roots:
        assert ex["roots"] == [] and ex["scheme"]["status"] == "NOT_APPLICABLE"
        return 0

    assert {n["group_id"] for n in ex["roots"]} == want_roots
    seen: dict[str, dict] = {}
    for root in ex["roots"]:
        _walk(root, seen)

    # Every stored descendant of the selected roots is in the tree, nothing else.
    want = set()
    stack = list(want_roots)
    while stack:
        g = stack.pop()
        want.add(g)
        stack.extend(_children(groups, g))
    assert set(seen) == want

    for gid, node in seen.items():
        row = groups[gid]
        assert node["operator"] == row["logical_operator"]
        assert node["role"] == row["group_role"]
        assert node["is_mandatory"] == row["is_mandatory"]
        assert {c["group_id"] for c in node["children"]} == _children(groups, gid)
        assert {c["condition_id"] for c in node["conditions"]} == data["conds"].get(gid, set())
        for c in node["conditions"]:
            assert c["is_exclusion"] == (c["condition_id"] in data["exclusions"])
            assert c["result"] in ("PASS", "FAIL", "UNKNOWN")
    # The roots decide the scheme (AND across roots), unless no mandatory rule exists.
    if not ex["scheme"]["no_rules_extracted"]:
        assert tri_and(n["result"] for n in ex["roots"]) == _logic(ex["scheme"]["status"])
    return len(seen)


def _logic(status: str) -> str:
    return {"NOT_ELIGIBLE": "FAIL", "POSSIBLY_ELIGIBLE": "UNKNOWN",
            "LIKELY_ELIGIBLE_VERIFICATION_REQUIRED": "PASS", "ELIGIBLE": "PASS"}[status]


def test_scenario_9_full_logic_tree_is_kept(client, schemes):
    checked_or = checked_excl = 0
    for sid, data in schemes.items():
        n = _check_tree(client, sid, data, "individual")
        assert n > 0, f"{sid}: no tree for an individual"
        indiv = _expected_roots(data["groups"], "individual")
        sub = set()
        stack = list(indiv)
        while stack:
            g = stack.pop()
            sub.add(g)
            stack.extend(_children(data["groups"], g))
        checked_or += any(data["groups"][g]["logical_operator"] == "OR" for g in sub)
        checked_excl += any(c in data["exclusions"] for g in sub for c in data["conds"].get(g, ()))

        # The other applicant group(s) get their own root(s), never the individual tree.
        others = {a for g, row in data["groups"].items() if row["parent_group_id"] is None
                  for a in row["applicant_group"].split("|")} - {"individual", "unspecified"}
        for atype in sorted(others):
            _check_tree(client, sid, data, atype)
            assert _expected_roots(data["groups"], atype) != indiv
    # The individual trees really contain the structures the scenario is about.
    assert checked_or > 0 and checked_excl > 0


LIST_ATTRIBUTES = {"occupation", "registration_status", "existing_benefits", "employment_status"}


def _violating_value(attribute: str, operator: str, value: Any) -> Any:
    """A profile value that the exclusion rule rejects (built from the stored rule, not retyped)."""
    if operator == "equals" and isinstance(value, bool):
        return not value
    if operator == "not_equals":
        return [value] if attribute in LIST_ATTRIBUTES else value
    if operator == "not_in":
        return [value[0]] if attribute in LIST_ATTRIBUTES else value[0]
    return None


def test_scenario_9_exclusions_are_evaluated_inside_the_tree(client, schemes, db_engine):
    """Every structured mandatory exclusion in these schemes, given a value it rejects, shows FAIL in
    the tree with its own source sentence; with the value missing it is UNKNOWN, never PASS."""
    with db_engine.connect() as conn:
        rows = conn.execute(text(
            "SELECT scheme_id, condition_id, logical_group_id, attribute, operator, comparison_value, "
            "original_source_sentence "
            "FROM schemesense.scheme_conditions WHERE scheme_id = ANY(:ids) AND is_exclusion AND is_mandatory "
            "AND evaluation_mode = 'profile_attribute' ORDER BY condition_id"), {"ids": list(schemes)}).all()
    checked = 0
    for c in rows:
        bad = _violating_value(c.attribute, c.operator, c.comparison_value)
        if bad is None:
            continue
        # Evaluate under the applicant type of the root this exclusion belongs to.
        groups = schemes[c.scheme_id]["groups"]
        root = c.logical_group_id
        while groups[root]["parent_group_id"] is not None:
            root = groups[root]["parent_group_id"]
        types = groups[root]["applicant_group"].split("|")
        atype = "individual" if ("individual" in types or "unspecified" in types) else types[0]
        base = {"applicant_type": atype}
        for profile, expected in (({**base, c.attribute: bad}, "FAIL"), (base, "UNKNOWN")):
            ex = client.post(f"/api/eligibility/explain/{c.scheme_id}", json={"profile": profile}).json()
            found = []

            def collect(n):
                found.extend(x for x in n["conditions"] if x["condition_id"] == c.condition_id)
                for ch in n["children"]:
                    collect(ch)
            for root in ex["roots"]:
                collect(root)
            assert len(found) == 1, f"{c.condition_id} not in the tree exactly once"
            row = found[0]
            assert row["result"] == expected, (c.condition_id, profile, row["result"])
            assert row["is_exclusion"] is True
            assert row["original_source_sentence"] == c.original_source_sentence
        checked += 1
    assert checked > 0
