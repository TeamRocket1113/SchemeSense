"""Guard for the one code-path difference from reference/engine.py.

The reference converts group is_mandatory to bool on a *copy* of the group rows
(engine.py lines 44-52), so `if self.groups[ch]["is_mandatory"]` (line 112) tests the string
"true"/"false" and always includes a child group in its parent's decision. The port follows
CLAUDE.md rule 1 and excludes non-mandatory child groups. Decision recorded with the authors
in Phase 2.

That difference cannot change any result as long as every non-mandatory child group
  (a) has no mandatory member (condition or child group), so it always evaluates to
      AND([]) / OR([]) = PASS, and
  (b) sits under an AND parent, where an extra PASS member never changes the outcome.
If a data refresh breaks this invariant, this test fails: re-check parity semantics with the
authors before changing anything.
"""

from app.eligibility.engine import EligibilityEngine


def test_reference_really_has_the_quirk(reference_engine):
    # Documents the observation; if the reference is ever fixed this tells us to drop the guard.
    non_mandatory = [g for g in reference_engine.groups.values() if g["parent_group_id"]
                     and g["is_mandatory"] == "false"]
    assert non_mandatory, "reference now stores booleans: revisit test_reference_quirk.py"
    assert all(isinstance(g["is_mandatory"], str) for g in non_mandatory)


def test_non_mandatory_child_groups_cannot_change_outcomes(port_engine: EligibilityEngine):
    rb = port_engine.rb
    offending = []
    count = 0
    for g in rb.groups.values():
        if g.parent_group_id is None or g.is_mandatory:
            continue
        count += 1
        mandatory_members = sum(c.is_mandatory for c in g.conditions) + sum(
            rb.groups[ch].is_mandatory for ch in g.children)
        parent_op = rb.groups[g.parent_group_id].logical_operator
        if mandatory_members or parent_op != "AND":
            offending.append((g.group_id, mandatory_members, parent_op))
    assert count == 54  # as shipped: 54 groups in 43 schemes
    assert not offending, f"non-mandatory child groups that could change outcomes: {offending[:10]}"


def test_root_groups_are_all_mandatory(port_engine: EligibilityEngine):
    # Both engines AND every applicable root regardless of the flag; holds because all roots are mandatory.
    roots = [g for g in port_engine.rb.groups.values() if g.parent_group_id is None]
    assert roots and all(g.is_mandatory for g in roots)
