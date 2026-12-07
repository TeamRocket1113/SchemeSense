"""Phase 5 API tests: scheme listing and detail, section anchors, readiness checklist, filter values.

CLAUDE.md rules 11-13 and scenario 6. Expected values are read from the database, never retyped.
"""

from __future__ import annotations

import random
from collections import defaultdict
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app import disclaimers
from app.api.schemes import ChecklistResponse, SchemeDetail, SchemeList, SectionDetail, StateValue, FilterValue
from app.main import app
from app.schemes.checklist import REQUIREMENT_ORDER
from app.schemes.detail import SECTION_ID_RE

S = "schemesense"
RANK = {r: i for i, r in enumerate(REQUIREMENT_ORDER)}
APPLICATION_TYPES = {"application_portal", "application_form"}


@pytest.fixture(scope="module")
def client(db_engine):
    with TestClient(app) as c:
        yield c


def q(db_engine, sql: str, **params) -> list[Any]:
    with db_engine.connect() as conn:
        return conn.execute(text(sql), params).all()


def get_detail(client, id_or_slug: str) -> dict[str, Any]:
    r = client.get(f"/api/schemes/{id_or_slug}")
    assert r.status_code == 200, r.text
    data = r.json()
    SchemeDetail.model_validate(data)
    return data


def post_checklist(client, scheme_ids: list[str]) -> dict[str, Any]:
    r = client.post("/api/checklist", json={"scheme_ids": scheme_ids})
    assert r.status_code == 200, r.text
    data = r.json()
    ChecklistResponse.model_validate(data)
    return data


# ------------------------------------------------------------------------- scenario 6: checklist
@pytest.fixture(scope="module")
def five_schemes(db_engine) -> list[str]:
    """Five individual education schemes for a Tamil Nadu student (TN + Central) that all ask for
    Aadhaar and an income certificate, plus documents of their own, so items are both shared and not."""
    rows = q(db_engine, f"""
        SELECT s.scheme_id FROM {S}.schemes s
        WHERE s.evaluate_for_individual_profile AND s.state IN ('Tamil Nadu', 'Pan India')
          AND EXISTS (SELECT 1 FROM {S}.scheme_categories c WHERE c.scheme_id = s.scheme_id
                      AND c.mapping_type = 'category' AND c.value_normalized = 'education_learning')
          AND (SELECT count(DISTINCT checklist_key) FROM {S}.documents_required d
               WHERE d.scheme_id = s.scheme_id AND d.include_in_checklist
                 AND d.checklist_key IN ('aadhaar_card', 'income_certificate')) = 2
        ORDER BY s.scheme_id LIMIT 5""")
    assert len(rows) == 5
    return [r.scheme_id for r in rows]


def expected_by_key(db_engine, scheme_ids: list[str]) -> dict[str, dict[str, set[str]]]:
    """checklist_key -> scheme_id -> requirement types, straight from documents_required."""
    out: dict[str, dict[str, set[str]]] = defaultdict(lambda: defaultdict(set))
    for r in q(db_engine, f"SELECT checklist_key, scheme_id, requirement_type FROM {S}.documents_required "
                          f"WHERE include_in_checklist AND scheme_id = ANY(:ids)", ids=scheme_ids):
        out[r.checklist_key][r.scheme_id].add(r.requirement_type)
    return out


def test_scenario6_merged_checklist_has_no_duplicates_and_keeps_every_requiring_scheme(client, db_engine,
                                                                                       five_schemes):
    data = post_checklist(client, five_schemes)
    items = data["items"]
    expected = expected_by_key(db_engine, five_schemes)

    keys = [i["checklist_key"] for i in items]
    assert len(keys) == len(set(keys)), "duplicate checklist keys"
    assert set(keys) == set(expected)

    for item in items:
        exp = expected[item["checklist_key"]]
        ids = [rb["scheme_id"] for rb in item["required_by"]]
        assert len(ids) == len(set(ids)), f"{item['checklist_key']}: a scheme is listed twice"
        assert set(ids) == set(exp), f"{item['checklist_key']}: requiring schemes differ"
        assert item["scheme_count"] == len(exp)
        for rb in item["required_by"]:
            assert set(rb["requirement_types"]) == exp[rb["scheme_id"]]
            assert rb["requirement_type"] == min(exp[rb["scheme_id"]], key=RANK.__getitem__)
            assert rb["scheme_name"] and rb["slug"]
        assert item["requirement_level"] == min((rb["requirement_type"] for rb in item["required_by"]),
                                                key=RANK.__getitem__)

    # shared items list every scheme: Aadhaar and income certificate are needed by all five
    for key in ("aadhaar_card", "income_certificate"):
        item = next(i for i in items if i["checklist_key"] == key)
        assert [rb["scheme_id"] for rb in item["required_by"]] == five_schemes  # request order kept
    assert any(i["scheme_count"] == 1 for i in items), "expected some scheme-specific items too"

    # mandatory first, then conditional, then optional
    levels = [RANK[i["requirement_level"]] for i in items]
    assert levels == sorted(levels)
    assert data["counts"]["total"] == len(items)

    # every include_in_checklist row is represented exactly once, and no other row
    doc_ids = [d for i in items for rb in i["required_by"] for d in rb["document_ids"]]
    db_ids = {r.document_id for r in q(db_engine, f"SELECT document_id FROM {S}.documents_required "
                                                  f"WHERE include_in_checklist AND scheme_id = ANY(:ids)",
                                       ids=five_schemes)}
    assert len(doc_ids) == len(set(doc_ids)) and set(doc_ids) == db_ids

    # application steps are returned for every selected scheme
    assert [s["scheme_id"] for s in data["schemes"]] == five_schemes


def test_checklist_excludes_rows_not_meant_for_the_checklist(client, db_engine):
    sid = q(db_engine, f"SELECT scheme_id FROM {S}.documents_required WHERE NOT include_in_checklist "
                       f"ORDER BY scheme_id LIMIT 1")[0].scheme_id
    excluded = {r.document_id for r in q(db_engine, f"SELECT document_id FROM {S}.documents_required "
                                                    f"WHERE scheme_id = :s AND NOT include_in_checklist", s=sid)}
    data = post_checklist(client, [sid])
    returned = {d for i in data["items"] for rb in i["required_by"] for d in rb["document_ids"]}
    assert excluded and not (excluded & returned)


def test_checklist_alternatives_and_conditions_come_from_the_data(client, db_engine):
    r = q(db_engine, f"SELECT scheme_id, checklist_key, alternative_document_types FROM {S}.documents_required "
                     f"WHERE include_in_checklist AND satisfies_with_any_one AND alternative_document_types <> '' "
                     f"ORDER BY document_id LIMIT 1")[0]
    data = post_checklist(client, [r.scheme_id])
    item = next(i for i in data["items"] if i["checklist_key"] == r.checklist_key)
    assert item["satisfies_with_any_one"] is True
    alts = {a["checklist_key"] for a in item["alternatives"]}
    assert set(r.alternative_document_types.split("|")) - {r.checklist_key} <= alts

    c = q(db_engine, f"SELECT scheme_id, checklist_key, applicable_condition FROM {S}.documents_required "
                     f"WHERE include_in_checklist AND requirement_type = 'conditional' "
                     f"AND applicable_condition <> '' ORDER BY document_id LIMIT 1")[0]
    data = post_checklist(client, [c.scheme_id])
    item = next(i for i in data["items"] if i["checklist_key"] == c.checklist_key)
    assert c.applicable_condition in item["applicable_conditions"]
    assert item["example_wording"] and item["source_section_ids"]


def test_checklist_request_validation(client, five_schemes, db_engine):
    slug = q(db_engine, f"SELECT slug FROM {S}.schemes WHERE scheme_id = :s", s=five_schemes[0])[0].slug
    by_slug = post_checklist(client, [slug, five_schemes[0]])   # slug and id of the same scheme: deduplicated
    assert [s["scheme_id"] for s in by_slug["schemes"]] == [five_schemes[0]]
    assert client.post("/api/checklist", json={"scheme_ids": []}).status_code == 422
    assert client.post("/api/checklist", json={"scheme_ids": ["nope"]}).status_code == 404
    assert client.post("/api/checklist", json={"scheme_ids": five_schemes, "profile": {}}).status_code == 422


# -------------------------------------------------------------------------- rule 11: apply links
def test_apply_url_in_data_never_comes_from_a_guidelines_source(db_engine):
    bad = q(db_engine, f"""
        SELECT s.scheme_id FROM {S}.schemes s
        LEFT JOIN {S}.scheme_sources x ON x.source_id = s.apply_source_id AND x.scheme_id = s.scheme_id
        WHERE s.apply_url IS NOT NULL
          AND (x.source_id IS NULL OR x.source_type NOT IN ('application_portal', 'application_form')
               OR NOT x.is_application_link OR x.source_url <> s.apply_url)""")
    assert bad == []


def test_apply_link_only_from_schemes_apply_url(client, db_engine):
    # schemes with guidelines links but no application link: no Apply button, Official page instead
    no_apply = q(db_engine, f"""
        SELECT s.scheme_id, s.official_info_url FROM {S}.schemes s
        WHERE s.apply_url IS NULL AND EXISTS (SELECT 1 FROM {S}.scheme_sources x
                                              WHERE x.scheme_id = s.scheme_id AND x.source_type = 'guidelines')
        ORDER BY s.scheme_id LIMIT 25""")
    with_apply = q(db_engine, f"SELECT scheme_id, apply_url FROM {S}.schemes WHERE apply_url IS NOT NULL "
                              f"ORDER BY scheme_id LIMIT 25")
    assert len(no_apply) == 25 and len(with_apply) == 25

    for r in no_apply:
        d = get_detail(client, r.scheme_id)
        assert d["links"]["apply_url"] is None
        assert d["links"]["primary_action"] == {"kind": "official", "label": "Official page",
                                                "url": r.official_info_url}
        assert d["sources"]["application"] == []
        assert d["sources"]["guidelines"], "guidelines are still listed, just not as Apply"
    for r in with_apply:
        d = get_detail(client, r.scheme_id)
        assert d["links"]["primary_action"] == {"kind": "apply", "label": "Apply", "url": r.apply_url}
        assert r.apply_url in {s["source_url"] for s in d["sources"]["application"]}

    # source groups are typed: application links never sit with guidelines and vice versa
    for r in no_apply + with_apply:
        d = get_detail(client, r.scheme_id)
        assert all(s["is_application_link"] and s["source_type"] in APPLICATION_TYPES
                   for s in d["sources"]["application"])
        assert not any(s["is_application_link"] for g in ("official", "guidelines", "help", "other")
                       for s in d["sources"][g])
        for group in d["sources"].values():   # official links first within each group
            flags = [s["is_official"] for s in group]
            assert flags == sorted(flags, reverse=True)


def test_listing_links_match_the_database(client, db_engine):
    db = {r.scheme_id: (r.apply_url, r.official_info_url)
          for r in q(db_engine, f"SELECT scheme_id, apply_url, official_info_url FROM {S}.schemes")}
    data = client.get("/api/schemes", params={"page_size": 100, "page": 3}).json()
    for it in data["items"]:
        assert (it["apply_url"], it["official_info_url"]) == db[it["scheme_id"]]
        expected_kind = "apply" if it["apply_url"] else "official"
        assert it["primary_action"]["kind"] == expected_kind


# ----------------------------------------------------------------------- rule 13: deadline note
def test_deadline_note_exactly_for_schemes_mentioning_dates(client, db_engine):
    flags = {r.scheme_id: r.application_text_mentions_date
             for r in q(db_engine, f"SELECT scheme_id, application_text_mentions_date FROM {S}.schemes")}
    seen: dict[str, Any] = {}
    page = 1
    while True:
        data = client.get("/api/schemes", params={"page_size": 100, "page": page}).json()
        for it in data["items"]:
            seen[it["scheme_id"]] = it["deadline_note"]
        if page * 100 >= data["total"]:
            break
        page += 1
    assert set(seen) == set(flags)
    for sid, note in seen.items():
        if flags[sid]:
            assert note is not None and note["text"] == disclaimers.DEADLINE_NOTE
        else:
            assert note is None
    assert sum(1 for n in seen.values() if n) == sum(flags.values()) > 0

    dated = sorted(s for s, f in flags.items() if f)[:10]
    for sid in dated:
        d = get_detail(client, sid)
        url = q(db_engine, f"SELECT official_info_url FROM {S}.schemes WHERE scheme_id = :s", s=sid)[0][0]
        assert d["deadline_note"] == {"text": disclaimers.DEADLINE_NOTE, "url": url}
        assert "application_deadline" not in d
    chk = post_checklist(client, dated[:3])
    assert all(s["deadline_note"]["text"] == disclaimers.DEADLINE_NOTE for s in chk["schemes"])


# ----------------------------------------------------------------------------- section anchors
def test_every_section_id_is_a_valid_anchor(db_engine):
    ids = [r.section_id for r in q(db_engine, f"SELECT section_id FROM {S}.scheme_sections")]
    assert len(ids) == 62785
    assert all(SECTION_ID_RE.match(i) for i in ids)


def test_cited_sections_belong_to_the_same_scheme(db_engine):
    """A citation's anchor is /schemes/{slug of the row's scheme}#{section_id}, so it must resolve there."""
    for table, col in (("documents_required", "source_section_id"), ("scheme_benefits", "source_section_id"),
                       ("scheme_conditions", "source_section_id"), ("scheme_condition_groups", "source_section_id"),
                       ("scheme_application_steps", "source_section_id"), ("scheme_faqs", "section_id")):
        bad = q(db_engine, f"SELECT count(*) FROM {S}.{table} t JOIN {S}.scheme_sections s "
                           f"ON s.section_id = t.{col} WHERE s.scheme_id <> t.scheme_id")[0][0]
        assert bad == 0, table


def test_detail_page_exposes_every_section_with_its_anchor(client, db_engine):
    rng = random.Random(5)
    ids = [r.scheme_id for r in q(db_engine, f"SELECT scheme_id FROM {S}.schemes ORDER BY scheme_id")]
    for sid in rng.sample(ids, 30):
        d = get_detail(client, sid)
        db_sections = {r.section_id for r in q(db_engine, f"SELECT section_id FROM {S}.scheme_sections "
                                                          f"WHERE scheme_id = :s", s=sid)}
        anchors = {s["section_id"]: s["anchor"] for s in d["sections"]}
        assert set(anchors) == db_sections
        assert all(a == f"/schemes/{d['slug']}#{i}" for i, a in anchors.items())

        referenced = set(d["overview"]["section_ids"] + d["benefits"]["section_ids"]
                         + d["eligibility"]["section_ids"] + d["application"]["section_ids"]
                         + d["documents"]["section_ids"])
        referenced |= {b["source_section_id"] for b in d["benefits"]["items"] if b["source_section_id"]}
        referenced |= {x for i in d["documents"]["items"] for x in i["source_section_ids"]}
        referenced |= {f["section_id"] for f in d["faqs"]}
        referenced |= {s["source_section_id"] for kinds in d["application"]["by_mode"].values()
                       for steps in kinds.values() for s in steps if s["source_section_id"]}
        assert referenced <= set(anchors)


def test_section_endpoint_returns_the_anchor(client, db_engine):
    r = q(db_engine, f"SELECT x.section_id, x.cleaned_text, s.slug FROM {S}.scheme_sections x "
                     f"JOIN {S}.schemes s USING (scheme_id) WHERE x.section_type = 'faq' ORDER BY x.section_id LIMIT 1")[0]
    resp = client.get(f"/api/sections/{r.section_id}")
    assert resp.status_code == 200
    data = SectionDetail.model_validate(resp.json())
    assert data.anchor == f"/schemes/{r.slug}#{r.section_id}" and data.cleaned_text == r.cleaned_text
    assert client.get("/api/sections/nope").status_code == 404


# ------------------------------------------------------------------------------- detail content
def test_detail_by_id_and_slug_match_and_are_cached(client, db_engine):
    r = q(db_engine, f"SELECT scheme_id, slug FROM {S}.schemes ORDER BY scheme_id LIMIT 1")[0]
    a, b = client.get(f"/api/schemes/{r.scheme_id}"), client.get(f"/api/schemes/{r.slug}")
    assert a.status_code == b.status_code == 200 and a.json() == b.json()
    etag = a.headers["etag"]
    assert etag == b.headers["etag"] and "max-age" in a.headers["cache-control"]
    assert client.get(f"/api/schemes/{r.slug}", headers={"If-None-Match": etag}).status_code == 304
    assert client.get("/api/schemes/does-not-exist").status_code == 404


def test_benefit_amounts_only_where_stated(client, db_engine):
    rows = q(db_engine, f"""
        SELECT scheme_id FROM {S}.scheme_benefits GROUP BY scheme_id
        HAVING bool_or(amount IS NOT NULL) AND bool_or(amount IS NULL AND minimum_amount IS NULL
                                                         AND maximum_amount IS NULL)
        ORDER BY scheme_id LIMIT 10""")
    outlay = q(db_engine, f"SELECT scheme_id FROM {S}.scheme_benefits WHERE extraction_flags LIKE "
                          f"'%scheme_outlay_or_implausible_amount_not_a_per_beneficiary_benefit%' LIMIT 3")
    for sid in {r.scheme_id for r in rows + outlay}:
        db = {r.benefit_id: r for r in q(db_engine, f"SELECT * FROM {S}.scheme_benefits WHERE scheme_id = :s", s=sid)}
        d = get_detail(client, sid)
        assert {b["benefit_id"] for b in d["benefits"]["items"]} == set(db)
        for b in d["benefits"]["items"]:
            r = db[b["benefit_id"]]
            for k in ("amount", "minimum_amount", "maximum_amount", "percentage", "interest_rate"):
                assert b[k] == (None if getattr(r, k) is None else float(getattr(r, k)))
            assert b["benefit_text"] == r.benefit_text
            assert b["amount_stated"] == any(getattr(r, k) is not None
                                             for k in ("amount", "minimum_amount", "maximum_amount"))
            if not b["amount_stated"] or b["is_scheme_outlay"]:
                assert b["amount_text"] is None
            else:
                assert b["amount_text"].startswith(("₹", "up to ₹", "at least ₹"))


def test_application_steps_grouped_by_mode_and_kind(client, db_engine):
    sid = q(db_engine, f"SELECT scheme_id FROM {S}.scheme_application_steps GROUP BY scheme_id "
                       f"HAVING count(DISTINCT application_mode) > 1 AND count(DISTINCT entry_kind) > 1 "
                       f"ORDER BY scheme_id LIMIT 1")[0].scheme_id
    db = {r.step_id: (r.application_mode, r.entry_kind) for r in
          q(db_engine, f"SELECT step_id, application_mode, entry_kind FROM {S}.scheme_application_steps "
                       f"WHERE scheme_id = :s", s=sid)}
    d = get_detail(client, sid)
    got = {s["step_id"]: (mode, kind) for mode, kinds in d["application"]["by_mode"].items()
           for kind, steps in kinds.items() for s in steps}
    assert got == db
    for kinds in d["application"]["by_mode"].values():
        for steps in kinds.values():
            nums = [s["step_number"] for s in steps]
            assert nums == sorted(nums)


def test_verification_badge_reflects_the_data(client, db_engine):
    r = q(db_engine, f"SELECT scheme_id, verification_status::text AS v FROM {S}.schemes ORDER BY scheme_id LIMIT 1")[0]
    badge = get_detail(client, r.scheme_id)["verification_badge"]
    assert badge["status"] == r.v and badge["label"]


# ------------------------------------------------------------------------- listing and filters
def test_listing_filters_match_direct_counts(client, db_engine):
    def total(**params) -> int:
        resp = client.get("/api/schemes", params={"page_size": 1, **params})
        assert resp.status_code == 200, resp.text
        SchemeList.model_validate(resp.json())
        return resp.json()["total"]

    def count(where: str, **p) -> int:
        return q(db_engine, f"SELECT count(*) FROM {S}.schemes s WHERE {where}", **p)[0][0]

    assert total() == 3534
    assert total(state="Tamil Nadu") == count("state = 'Tamil Nadu'")
    assert total(state="Tamil Nadu", include_central=True) == count("state IN ('Tamil Nadu', 'Pan India')")
    assert total(level="Central") == count("level = 'Central'") == 488
    assert total(applicant_class="business") == count("'business' = ANY(string_to_array(applicant_classes, '|'))")
    edu = count(f"EXISTS (SELECT 1 FROM {S}.scheme_categories c WHERE c.scheme_id = s.scheme_id "
                f"AND c.mapping_type = 'category' AND c.value_normalized = 'education_learning')")
    assert total(category="education_learning") == total(category="Education & Learning") == edu
    assert total(q="scholarship") == count("scheme_name ILIKE '%scholarship%' OR short_title ILIKE '%scholarship%' "
                                           "OR tags ILIKE '%scholarship%' OR brief_description ILIKE '%scholarship%'")
    assert total(q="100%_") == count(r"scheme_name ILIKE '%100\%\_%' OR short_title ILIKE '%100\%\_%' "
                                     r"OR tags ILIKE '%100\%\_%' OR brief_description ILIKE '%100\%\_%'")
    assert client.get("/api/schemes", params={"category": "no-such-category"}).status_code == 422
    assert client.get("/api/schemes", params={"state": "Atlantis"}).status_code == 422


def test_listing_pages_do_not_overlap(client):
    a = client.get("/api/schemes", params={"page": 1, "page_size": 50}).json()["items"]
    b = client.get("/api/schemes", params={"page": 2, "page_size": 50}).json()["items"]
    assert len(a) == len(b) == 50
    assert not ({i["scheme_id"] for i in a} & {i["scheme_id"] for i in b})


def test_categories_and_states(client, db_engine):
    cats = [FilterValue.model_validate(c) for c in client.get("/api/categories").json()]
    db = {r.value_normalized: r.n for r in q(db_engine, f"SELECT value_normalized, count(DISTINCT scheme_id) n "
                                                        f"FROM {S}.scheme_categories WHERE mapping_type = 'category' "
                                                        f"GROUP BY 1")}
    assert {c.value: c.count for c in cats} == db

    states = [StateValue.model_validate(s) for s in client.get("/api/states").json()]
    assert states[0].value == "Pan India"
    assert sum(s.count for s in states) == 3534
    assert len({s.value for s in states}) == len(states) == 37   # Pan India + 36 states and UTs
