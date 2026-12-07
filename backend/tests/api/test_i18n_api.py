"""Phase 11 API tests (CLAUDE.md rule 14).

- Decisions are language-independent: every status, condition result, rule value and source
  sentence is identical in en/hi/ta, and every figure in each explanation line is the same.
- Labels, explanations, disclaimers, life events, graph labels, scholarship warnings and the
  household follow-up follow `?lang=`; cached GET responses are cached per language.
- Section translation: cache in `translations`, number guard, rejected and unavailable paths, and
  the official English always returned.
- Chat in Hindi/Tamil: answers in the user's language, citations quoting the English source.

No real translator or LLM is configured: a fake translator exercises the protection around a
translator, not the quality of any real translation.
"""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.chat import llm as llm_mod
from app.chat.llm import LLMStatus
from app.i18n import numguard
from app.i18n import translator as tr_mod
from app.i18n.catalog import locale
from app.i18n.translator import TranslatorStatus
from app.main import app

PROFILE = {"state": "Tamil Nadu", "age": 21, "gender": "female", "student_status": True,
           "annual_family_income": 320000, "social_category": "SC", "education_level": "class_12",
           "current_course_level": "undergraduate"}
AADTSRS = "66f688f07e9b228ef8ba4845"       # benefits section states "₹28,000/- per year"
AADTSRS_BENEFITS = f"{AADTSRS}-bene-01"
MRF = "6413e7ed92a692ec44e07e04"           # no amount stated anywhere


@pytest.fixture(scope="module")
def client(db_engine):
    with TestClient(app) as c:
        yield c


class FakeTranslator:
    name, version = "fake", "test"

    def __init__(self, fn=lambda s: "[अनुवाद] " + s):
        self.fn, self.calls = fn, 0

    def translate(self, text_, target_language):
        self.calls += 1
        return self.fn(text_)


@pytest.fixture(autouse=True)
def isolated(db_engine):
    """No real LLM or translator; fake cache rows are removed before and after each test."""
    def clean():
        with db_engine.begin() as conn:
            conn.execute(text("DELETE FROM schemesense.translations WHERE translation_engine = 'fake'"))
    clean()
    llm_mod.set_for_tests(None, LLMStatus("none", None, False, "no LLM provider configured"))
    tr_mod.set_for_tests(None, TranslatorStatus("none", False, "TRANSLATOR is none"))
    yield
    tr_mod.set_for_tests(None)
    llm_mod.set_for_tests(None)
    clean()


def use_translator(fake):
    tr_mod.set_for_tests(fake, TranslatorStatus("fake", True, None))


def all_cards(body):
    return [c for g in ("likely_eligible", "possibly_eligible", "not_eligible") for c in body[g]]


# --------------------------------------------------------------------- decisions never change
RULE_FIELDS = ("condition_id", "attribute", "operator", "requirement", "unit", "user_value", "result",
               "is_mandatory", "evaluation_mode", "original_source_sentence", "source_section_id",
               "extraction_confidence", "verification_status")


def test_evaluate_is_identical_in_every_language_except_wording(client):
    bodies = {}
    for lang in ("en", "hi", "ta"):
        r = client.post(f"/api/eligibility/evaluate?lang={lang}", json={"profile": PROFILE})
        assert r.status_code == 200
        bodies[lang] = r.json()
    en = bodies["en"]
    for lang in ("hi", "ta"):
        b = bodies[lang]
        assert b["totals"] == en["totals"] and b["evaluated_count"] == en["evaluated_count"]
        ce, cl = all_cards(en), all_cards(b)
        assert [(c["scheme_id"], c["status"], c["counts"]) for c in cl] == \
               [(c["scheme_id"], c["status"], c["counts"]) for c in ce]
        for a, z in zip(ce, cl):
            assert a["apply_url"] == z["apply_url"] and a["official_info_url"] == z["official_info_url"]
            for key in ("failed_conditions", "unknown_conditions"):
                for x, y in zip(a[key], z[key]):
                    assert {f: x[f] for f in RULE_FIELDS} == {f: y[f] for f in RULE_FIELDS}
                    # Every figure in the explanation is identical (numbers inserted after translation).
                    assert numguard.figures(x["line"]) == numguard.figures(y["line"]), (x["line"], y["line"])
                    assert not numguard.OTHER_DIGITS.search(y["line"])
        assert b["disclaimers"]["results"] == locale(lang)["disclaimer.results"]
        assert any(c["display_label"] == locale(lang)["status.NOT_ELIGIBLE"] for c in cl)


def test_explain_tree_is_identical_and_labels_follow_language(client):
    sid = AADTSRS
    out = {lang: client.post(f"/api/eligibility/explain/{sid}?lang={lang}", json={"profile": PROFILE}).json()
           for lang in ("en", "ta")}

    def shape(g):
        return (g["group_id"], g["operator"], g["result"], g["original_source_text"],
                [(c["condition_id"], c["result"], c["requirement"]) for c in g["conditions"]],
                [shape(ch) for ch in g["children"]])

    assert [shape(g) for g in out["en"]["roots"]] == [shape(g) for g in out["ta"]["roots"]]
    assert out["ta"]["roots"][0]["label_text"] in {locale("ta")["group.all"], locale("ta")["group.any"]} | {
        v for k, v in locale("ta").items() if k.startswith("role.")}


def test_what_if_and_follow_up_counts_do_not_depend_on_language(client):
    w = {lang: client.post(f"/api/eligibility/what-if/suggestions?lang={lang}", json={"profile": PROFILE}).json()
         for lang in ("en", "hi")}
    strip = lambda s: [(x["attribute"], x["value"], x["schemes_no_longer_failing"], x["to_likely"]) for x in s]  # noqa: E731
    assert strip(w["en"]["changeable"]) == strip(w["hi"]["changeable"])
    for a, b in zip(w["en"]["changeable"], w["hi"]["changeable"]):
        assert numguard.figures(a["sentence"]) == numguard.figures(b["sentence"])
    assert w["hi"]["disclaimer"] == locale("hi")["disclaimer.what_if"]
    f = {lang: client.post(f"/api/eligibility/follow-up?lang={lang}", json={"profile": {"state": "Tamil Nadu"}}).json()
         for lang in ("en", "ta")}
    assert f["en"]["question"]["attribute"] == f["ta"]["question"]["attribute"]
    assert f["en"]["question"]["resolves_count"] == f["ta"]["question"]["resolves_count"]
    attr = f["ta"]["question"]["attribute"]
    assert f["ta"]["question"]["question_text"] == locale("ta")[f"question.{attr}"]


# ---------------------------------------------------------------------- every screen's labels
def test_profile_schema_and_life_events_are_localized(client):
    fields = {f["attribute"]: f for f in client.get("/api/meta/profile-schema?lang=hi").json()}
    assert fields["annual_family_income"]["label"] == "परिवार की वार्षिक आय"
    states = {v["value"]: v["label"] for v in fields["state"]["allowed_values"]}
    assert states["Tamil Nadu"] == "तमिलनाडु"          # value stays the official English name
    events = {e["id"]: e for e in client.get("/api/life-events?lang=ta").json()}
    assert events["farming"]["title"] == locale("ta")["event.farming.title"]
    assert events["farming"]["prefill"] == client.get("/api/life-events").json()[3]["prefill"]
    applied = client.post("/api/life-events/farming/apply?lang=ta", json={"profile": {}}).json()
    assert applied["note"] == locale("ta")["life_event.note"]
    assert applied["proposed_profile"] == client.post("/api/life-events/farming/apply",
                                                      json={"profile": {}}).json()["proposed_profile"]


def test_scheme_detail_is_cached_per_language(client):
    en1 = client.get(f"/api/schemes/{AADTSRS}").json()
    hi = client.get(f"/api/schemes/{AADTSRS}?lang=hi").json()
    en2 = client.get(f"/api/schemes/{AADTSRS}?lang=en").json()
    assert en1 == en2
    assert hi["verification_badge"]["label"] == locale("hi")["verification.UNVERIFIED.label"]
    assert hi["scheme_name"] == en1["scheme_name"]                       # names are never translated
    assert [s["cleaned_text"] for s in hi["sections"]] == [s["cleaned_text"] for s in en1["sections"]]
    assert [b["amount_text"] and numguard.figures(b["amount_text"]) for b in hi["benefits"]["items"]] == \
           [b["amount_text"] and numguard.figures(b["amount_text"]) for b in en1["benefits"]["items"]]
    cats = client.get("/api/categories?lang=ta").json()
    assert {c["value"] for c in cats} == {c["value"] for c in client.get("/api/categories").json()}
    assert all(c["display"] == locale("ta")[f"category.{c['value']}"] for c in cats)


def test_checklist_document_names_are_localized(client):
    en = client.post("/api/checklist", json={"scheme_ids": [AADTSRS]}).json()
    hi = client.post("/api/checklist?lang=hi", json={"scheme_ids": [AADTSRS]}).json()
    assert [i["checklist_key"] for i in en["items"]] == [i["checklist_key"] for i in hi["items"]]
    for a, b in zip(en["items"], hi["items"]):
        if not a["checklist_key"].startswith("specific:"):
            assert b["display_name"] == locale("hi")[f"doc.{a['checklist_key']}"]
        # the scheme's own wording stays as written
        assert [r["document_names"] for r in a["required_by"]] == [r["document_names"] for r in b["required_by"]]


def test_graph_labels_follow_language_but_order_does_not(client, db_engine):
    ids = [AADTSRS, MRF]
    en = client.post("/api/graph/unlocks", json={"scheme_ids": ids}).json()
    ta = client.post("/api/graph/unlocks?lang=ta", json={"scheme_ids": ids}).json()
    assert [i["checklist_key"] for i in en["items"]] == [i["checklist_key"] for i in ta["items"]]
    assert [i["unlocks_count"] for i in en["items"]] == [i["unlocks_count"] for i in ta["items"]]
    sub = client.post("/api/graph/subgraph?lang=hi", json={"scheme_ids": ids}).json()
    attrs = [n for n in sub["nodes"] if n["type"] == "attribute"]
    assert attrs and all(n["label"] == locale("hi")[f"attr.{n['key']}"] for n in attrs)


def test_scholarship_warning_keeps_clause_and_names_in_english(client, db_engine):
    with db_engine.connect() as conn:
        pair = conn.execute(text(
            "SELECT c.scheme_id FROM schemesense.scheme_conditions c WHERE c.attribute = 'existing_benefits' "
            "AND c.operator = 'not_in' AND c.comparison_value::text LIKE '%other_scholarship%' LIMIT 1")).scalar_one()
    other = AADTSRS if pair != AADTSRS else MRF
    en = client.post("/api/scholarships/combination", json={"scheme_ids": [pair, other]}).json()
    hi = client.post("/api/scholarships/combination?lang=hi", json={"scheme_ids": [pair, other]}).json()
    assert len(en["warnings"]) == len(hi["warnings"]) >= 1
    for a, b in zip(en["warnings"], hi["warnings"]):
        assert a["clause_text"] == b["clause_text"] and a["clause_text"] in b["message"]
        assert a["scheme_with_clause"]["scheme_name"] in b["message"]
        assert "में लिखा है" in b["message"]
    assert hi["disclaimers"]["combination"] == locale("hi")["disclaimer.scholarship_combination"]


def test_household_follow_up_and_disclaimer_are_localized(client):
    body = {"household": {"shared": {"state": "Tamil Nadu"},
                          "members": [{"member_id": "m1", "label": "Asha", "relation": "self", "age": 21}]},
            "filters": {"state": "Tamil Nadu"}}
    en = client.post("/api/household/evaluate", json=body).json()
    ta = client.post("/api/household/evaluate?lang=ta", json=body).json()
    assert en["follow_up"]["question"]["attribute"] == ta["follow_up"]["question"]["attribute"]
    assert en["follow_up"]["question"]["resolves_count"] == ta["follow_up"]["question"]["resolves_count"]
    assert ta["disclaimers"]["household"] == locale("ta")["disclaimer.household"]


# ------------------------------------------------------------------------- section translation
def test_section_translation_is_cached_guarded_and_keeps_english(client, db_engine):
    fake = FakeTranslator()
    use_translator(fake)
    r = client.post("/api/translate/sections", json={"section_ids": [AADTSRS_BENEFITS], "target_language": "hi"})
    assert r.status_code == 200
    (row,) = r.json()
    english = row["english_text"]
    assert row["status"] == "translated" and row["quality_status"] == "machine_unreviewed"
    assert row["translated_text"].startswith("[अनुवाद]")
    assert numguard.figures(row["translated_text"]) == numguard.figures(english)
    assert "₹28,000" in english and "₹28,000" in row["translated_text"]
    with db_engine.connect() as conn:
        rec = conn.execute(text(
            "SELECT source_table, source_field, target_language, source_text_hash, glossary_version, quality_status "
            "FROM schemesense.translations WHERE translation_engine = 'fake' AND source_record_id = :s"),
            {"s": AADTSRS_BENEFITS}).one()
    assert rec.source_table == "scheme_sections" and rec.source_field == "cleaned_text"
    assert rec.target_language == "hi" and len(rec.source_text_hash) == 64
    assert rec.glossary_version.startswith("glossary-") and rec.quality_status == "machine_unreviewed"
    again = client.post("/api/translate/sections", json={"section_ids": [AADTSRS_BENEFITS],
                                                         "target_language": "hi"}).json()[0]
    assert again["status"] == "cached" and again["translated_text"] == row["translated_text"] and fake.calls == 1


def test_translation_that_changes_a_figure_is_rejected_and_english_shown(client, db_engine):
    use_translator(FakeTranslator(lambda s: s.replace("⟦N1⟧", "२८,०००")))
    (row,) = client.post("/api/translate/sections?lang=ta",
                         json={"section_ids": [AADTSRS_BENEFITS], "target_language": "ta"}).json()
    assert row["status"] == "rejected" and row["translated_text"] is None
    assert row["english_text"] and row["note"] == locale("ta")["translation.rejected"]
    with db_engine.connect() as conn:
        assert conn.execute(text("SELECT quality_status FROM schemesense.translations WHERE translation_engine='fake'")
                            ).scalar_one() == "rejected"
    again = client.post("/api/translate/sections",
                        json={"section_ids": [AADTSRS_BENEFITS], "target_language": "ta"}).json()[0]
    assert again["status"] == "rejected" and again["translated_text"] is None


def test_no_translator_means_english_and_nothing_cached(client, db_engine):
    (row,) = client.post("/api/translate/sections", json={"section_ids": [AADTSRS_BENEFITS],
                                                          "target_language": "hi"}).json()
    assert row["status"] == "unavailable" and row["translated_text"] is None and row["english_text"]
    with db_engine.connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM schemesense.translations WHERE source_record_id = :s "
                                 "AND quality_status = 'machine_unreviewed' AND translation_engine = 'fake'"),
                            {"s": AADTSRS_BENEFITS}).scalar_one() == 0
    assert client.post("/api/translate/sections", json={"section_ids": ["nope"], "target_language": "hi"}
                       ).status_code == 404
    assert client.post("/api/translate/sections", json={"section_ids": [AADTSRS_BENEFITS], "target_language": "fr"}
                       ).status_code == 422


# ------------------------------------------------------------------------------------- chat
def chat(client, message, language, **kw):
    r = client.post("/api/chat", json={"messages": [{"role": "user", "content": message}], "language": language, **kw})
    assert r.status_code == 200, r.text
    events = []
    for block in r.text.strip().split("\n\n"):
        lines = dict(line.split(": ", 1) for line in block.split("\n"))
        events.append((lines["event"], json.loads(lines["data"])))
    final = events[-1][1]
    assert "".join(d["text"] for e, d in events if e == "token").strip() == final["answer_markdown"]
    return final


def test_chat_answers_fixed_replies_in_the_users_language(client):
    hi = chat(client, "नमस्ते", "hi")
    assert hi["answer_markdown"] == locale("hi")["chat.hello"] and hi["answer_language"] == "hi"
    ta = chat(client, "நன்றி", "ta")
    assert ta["answer_markdown"] == locale("ta")["chat.thanks"]


def test_chat_not_in_source_is_said_in_the_users_language(client):
    final = chat(client, "इस योजना में कितनी राशि मिलती है?", "hi", context={"scheme_id": MRF})
    assert final["not_in_source"] is True
    assert final["answer_markdown"] == locale("hi")["disclaimer.not_in_source"]


def test_chat_claims_kept_in_english_when_no_translator(client, db_engine):
    final = chat(client, "How much money does this scheme give?", "ta", context={"scheme_id": "aadtsrs"})
    assert not final["not_in_source"] and "₹28,000" in final["answer_markdown"]
    assert final["translation"]["claims_in_english"] >= 1 and final["translation"]["claims_translated"] == 0
    assert locale("ta")["chat.english_kept"] in final["answer_markdown"]
    for c in final["citations"]:          # citations always quote the English source
        with db_engine.connect() as conn:
            t_ = conn.execute(text("SELECT cleaned_text FROM schemesense.scheme_sections WHERE section_id=:s"),
                              {"s": c["section_id"]}).scalar_one()
        assert " ".join(c["quote"].split()) in " ".join(t_.split())


def test_chat_claims_translated_with_figures_protected(client):
    use_translator(FakeTranslator())
    final = chat(client, "How much money does this scheme give?", "hi", context={"scheme_id": "aadtsrs"})
    assert final["translation"]["claims_translated"] >= 1 and final["translation"]["claims_in_english"] == 0
    assert "[अनुवाद]" in final["answer_markdown"] and "₹28,000" in final["answer_markdown"]
    assert any("₹28,000" in c["quote"] for c in final["citations"])


def test_chat_eligibility_lines_use_templates_not_translation(client):
    fake = FakeTranslator()
    use_translator(fake)
    en = chat(client, "Am I eligible for this scheme?", "en", profile=PROFILE, context={"scheme_id": "aadtsrs"})
    ta = chat(client, "Am I eligible for this scheme?", "ta", profile=PROFILE, context={"scheme_id": "aadtsrs"})
    assert fake.calls == 0      # engine output is never sent to a translator
    assert numguard.figures(en["answer_markdown"]) == numguard.figures(ta["answer_markdown"])
    assert any(locale("ta")[f"status.{s}"] in ta["answer_markdown"]
               for s in ("LIKELY_ELIGIBLE_VERIFICATION_REQUIRED", "POSSIBLY_ELIGIBLE", "NOT_ELIGIBLE"))


# ------------------------------------------------------------------- validation sheets (eval)
def test_validation_sheets_export_sample_and_import_decisions(client, db_engine, tmp_path):
    import csv
    from eval import translation_validation as tv

    use_translator(FakeTranslator())
    tv.export(["hi"], sample=4, do_translate=True, seed=3, out_dir=tmp_path)
    path = tmp_path / "translation_validation_hi.csv"
    rows = list(csv.DictReader(path.open(encoding="utf-8-sig")))
    kinds = {r["kind"] for r in rows}
    assert {"ui_string", "backend_string", "translation"} <= kinds
    fake_rows = [r for r in rows if r["kind"] == "translation" and r["engine"] == "fake"]
    assert len(fake_rows) == 4 and all(r["auto_figures_check"] == "pass" for r in fake_rows)
    assert all(r[c] == "" for r in rows for c in tv.RATING_COLUMNS)      # nothing pre-rated
    assert (tmp_path / "README.md").is_file()

    fake_rows[0]["accept_YN"], fake_rows[0]["numbers_ok_YN"] = "Y", "Y"
    fake_rows[1]["accept_YN"], fake_rows[1]["numbers_ok_YN"] = "Y", "N"
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=tv.COLUMNS)
        w.writeheader()
        w.writerows(fake_rows)
    tv.import_sheet(path, reviewer="test-reviewer")
    with db_engine.connect() as conn:
        got = dict(conn.execute(text(
            "SELECT translation_id, quality_status FROM schemesense.translations WHERE translation_engine = 'fake'")).all())
    assert got[int(fake_rows[0]["item_id"][3:])] == "human_reviewed"
    assert got[int(fake_rows[1]["item_id"][3:])] == "rejected"
    assert sorted(got.values()).count("machine_unreviewed") == 2
