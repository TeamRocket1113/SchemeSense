"""Run every system on every gold profile and question; save raw outputs (never overwritten).

    python -m eval.run_systems

Systems
  ours  SchemeSense: POST /api/eligibility/explain (decisions), GET /api/search (retrieval) and
        the chat pipeline exactly as /api/chat runs it (questions), with the claim checker on.
  B1    Filter-only: a scheme is ELIGIBLE when it is in the profile's state or Central and is
        meant for individuals, otherwise NOT_ELIGIBLE (portal-style filters, no condition logic;
        it never answers CANNOT_TELL).
  B2    LLM-only, temperature 0. Decisions: the scheme's eligibility sections + the profile ->
        ELIGIBLE / NOT_ELIGIBLE / CANNOT_TELL. Questions: the question (and the scheme name when
        given) with no retrieval and no checker.
  B3    The SchemeSense chat with the claim checker disabled (patched in this process only; the
        app code is unchanged). Decisions are asked in the chat ("Am I eligible for this scheme?").
B2 and B3 run only when an LLM is configured (LLM_PROVIDER + key); otherwise they are recorded as
"not run" with the reason.

Output: eval/runs/<timestamp>/ with manifest.json (versions, models, seeds, gold file hashes,
problems found in the gold files), decisions.jsonl and questions.jsonl. Then run eval.metrics.
"""

from __future__ import annotations

import argparse
import json
import random
import re
import time
from contextlib import contextmanager
from datetime import datetime
from typing import Any

from sqlalchemy import text

from eval.common import (
    DEFAULT_GOLD_DIR, ENGINE_TO_DECISION, GOLD_DIR, SEED, GoldError, environment, load_profiles, load_questions, new_run_dir,
    sha256_of,
)

ELIG_PROMPT_CHARS = 12000
B2_DECISION_SYSTEM = (
    "You decide whether an applicant is eligible for an Indian government scheme, using only the scheme's "
    "eligibility text and the applicant profile given. A field missing from the profile is unknown. "
    "Reply with exactly one label: ELIGIBLE / NOT_ELIGIBLE / CANNOT_TELL. Use CANNOT_TELL when the profile "
    "lacks information the text requires.")
B2_QA_SYSTEM = ("Answer the user's question about Indian government schemes in a few sentences. "
                "Do not include links.")
_LABEL = re.compile(r"\b(NOT_ELIGIBLE|CANNOT_TELL|ELIGIBLE)\b")


def parse_label(reply: str) -> str | None:
    m = _LABEL.search(reply or "")
    return m.group(1) if m else None


def ms_since(t0: float) -> float:
    return round((time.perf_counter() - t0) * 1000, 1)


# ------------------------------------------------------------------------------------- B3 patch
@contextmanager
def claim_checker_disabled():
    """Swap the chat pipeline's Guard for one that accepts every claim (counted, never rejected)."""
    import app.chat.pipeline as pipeline
    from app.chat.guard import Guard

    class AcceptAll(Guard):
        def check(self, claim, *, claim_text_is_quote: bool = False) -> bool:
            self.stats.claims_total += 1
            self.stats.claims_supported += 1
            return True

    original = pipeline.Guard
    pipeline.Guard = AcceptAll
    try:
        yield
    finally:
        pipeline.Guard = original


def chat(engine, catalog, question: str, language: str, scheme_id: str | None, profile: dict | None) -> dict:
    """Run the chat pipeline as /api/chat does; returns the final event plus first-token time."""
    from app.chat.llm import Message
    from app.chat.pipeline import ChatInput, run
    from app.eligibility.models import Profile
    from app.i18n.context import localized_iter

    sid = catalog.resolve(scheme_id) if scheme_id else None
    inp = ChatInput(messages=[Message("user", question)], language=language, scheme_id=sid, page=None,
                    profile=Profile.model_validate(profile) if profile else None)
    t0, first, final = time.perf_counter(), None, None
    for ev, data in localized_iter(run(inp, engine, catalog), language):
        if ev == "token" and first is None:
            first = ms_since(t0)
        elif ev in ("final", "error"):
            final = {"event": ev, **data}
    return {"final": final, "first_token_ms": first, "total_ms": ms_since(t0)}


def status_from_chat(answer: str) -> str | None:
    """Engine status named in an English chat eligibility answer (longest label first)."""
    from app.i18n.catalog import t
    from app.i18n.context import use_lang

    with use_lang("en"):
        labels = {s: t(f"status.{s}") for s in ENGINE_TO_DECISION}
    best = None
    for status, label in sorted(labels.items(), key=lambda kv: -len(kv[1])):
        i = answer.find(label)
        if i >= 0 and (best is None or i < best[0]):
            best = (i, status)
    return best[1] if best else None


# ------------------------------------------------------------------------------------- systems
def eligibility_text(conn, scheme_id: str) -> tuple[str, list[str], bool]:
    rows = conn.execute(text(
        "SELECT section_id, cleaned_text FROM schemesense.scheme_sections WHERE scheme_id = :s "
        "AND section_type = 'eligibility' ORDER BY section_id"), {"s": scheme_id}).all()
    body = "\n\n".join(r.cleaned_text for r in rows)
    return body[:ELIG_PROMPT_CHARS], [r.section_id for r in rows], len(body) > ELIG_PROMPT_CHARS


def run_decisions(client, engine, catalog, conn, profiles, llm, systems) -> list[dict]:
    meta = {r.scheme_id: r for r in conn.execute(text(
        "SELECT scheme_id, scheme_name, state, evaluate_for_individual_profile FROM schemesense.schemes"))}
    out = []
    for gp in profiles:
        for exp in gp.expectations:
            sid = exp["scheme_id"]
            rec: dict[str, Any] = {"profile_id": gp.profile_id, "scheme_id": sid, "language": gp.language,
                                   "profile_type": gp.profile_type, "state": gp.state, "expected": exp["expected"],
                                   "expected_failed": exp["expected_failed"],
                                   "expected_unknown": exp["expected_unknown"], "reviewer": exp["reviewer"],
                                   "not_used_by_schemesense": gp.not_used_by_schemesense, "systems": {}}
            if sid not in meta:
                rec["error"] = "scheme_id not in the database"
                out.append(rec)
                continue
            m = meta[sid]

            t0 = time.perf_counter()
            r = client.post(f"/api/eligibility/explain/{sid}", json={"profile": gp.profile})
            if r.status_code == 200:
                card = r.json()["scheme"]
                rec["systems"]["ours"] = {
                    "status": card["status"], "decision": ENGINE_TO_DECISION[card["status"]],
                    "failed": [c["condition_id"] for c in card["failed_conditions"]],
                    "unknown": [c["condition_id"] for c in card["unknown_conditions"]],
                    "failed_attributes": sorted({c["attribute"] for c in card["failed_conditions"]}),
                    "unknown_attributes": sorted({c["attribute"] for c in card["unknown_conditions"]}),
                    "named_sentences": {c["condition_id"]: c["original_source_sentence"]
                                        for c in card["failed_conditions"] + card["unknown_conditions"]},
                    "latency_ms": ms_since(t0)}
            else:
                rec["systems"]["ours"] = {"error": f"HTTP {r.status_code}: {r.text[:200]}"}

            state = gp.profile.get("state")
            in_state = state is None or m.state in (state, "Pan India")
            rec["systems"]["B1"] = {"decision": "ELIGIBLE" if in_state and m.evaluate_for_individual_profile
                                    else "NOT_ELIGIBLE", "in_state": in_state,
                                    "for_individuals": m.evaluate_for_individual_profile}

            if systems["B2"]["run"]:
                body, sec_ids, truncated = eligibility_text(conn, sid)
                user = (f"Scheme: {m.scheme_name}\n\nEligibility text:\n"
                        f"{body or '(the source has no eligibility section)'}\n\n"
                        f"Applicant profile (JSON):\n{json.dumps(gp.profile, ensure_ascii=False)}\n\n"
                        + (f"Other facts about the applicant (JSON):\n"
                           f"{json.dumps(gp.extra_facts, ensure_ascii=False)}\n\n" if gp.extra_facts else "")
                        + "Label:")
                t0 = time.perf_counter()
                try:
                    reply = llm.complete(B2_DECISION_SYSTEM, user, max_tokens=20)
                    rec["systems"]["B2"] = {"reply": reply, "decision": parse_label(reply),
                                            "eligibility_section_ids": sec_ids, "prompt_truncated": truncated,
                                            "latency_ms": ms_since(t0)}
                except Exception as exc:  # noqa: BLE001 - recorded, run continues
                    rec["systems"]["B2"] = {"error": f"{type(exc).__name__}: {str(exc)[:200]}"}

            if systems["B3"]["run"]:
                try:
                    with claim_checker_disabled():
                        res = chat(engine, catalog, "Am I eligible for this scheme?", "en", sid, gp.profile)
                    answer = (res["final"] or {}).get("answer_markdown") or ""
                    st = status_from_chat(answer)
                    rec["systems"]["B3"] = {"answer": answer, "status": st,
                                            "decision": ENGINE_TO_DECISION.get(st) if st else None,
                                            "intent": (res["final"] or {}).get("intent"),
                                            "latency_ms": res["total_ms"]}
                except Exception as exc:  # noqa: BLE001
                    rec["systems"]["B3"] = {"error": f"{type(exc).__name__}: {str(exc)[:200]}"}
            out.append(rec)
    return out


def _chat_record(res: dict) -> dict:
    f = res["final"] or {}
    return {"answer": f.get("answer_markdown"), "citations": f.get("citations", []),
            "not_in_source": f.get("not_in_source"), "intent": f.get("intent"), "guard": f.get("guard"),
            "answer_language": f.get("answer_language"), "llm": f.get("llm"), "event": f.get("event"),
            "first_token_ms": res["first_token_ms"], "latency_ms": res["total_ms"]}


def run_questions(client, engine, catalog, conn, questions, llm, systems) -> list[dict]:
    names = dict(conn.execute(text("SELECT scheme_id, scheme_name FROM schemesense.schemes")).all())
    sec_scheme = {}
    gold_ids = [q["gold_section_id"] for q in questions if q["gold_section_id"]]
    if gold_ids:
        sec_scheme = dict(conn.execute(text("SELECT section_id, scheme_id FROM schemesense.scheme_sections "
                                            "WHERE section_id = ANY(:i)"), {"i": gold_ids}).all())
    out = []
    for q in questions:
        rec: dict[str, Any] = {k: q[k] for k in ("question_id", "language", "question", "scheme_id",
                                                  "gold_section_id", "answerable", "reviewer")}
        rec["gold_section_scheme_id"] = sec_scheme.get(q["gold_section_id"])
        if q["gold_section_id"] and q["gold_section_id"] not in sec_scheme:
            rec["warning"] = "gold_section_id not in the database"
        rec["systems"] = {}

        t0 = time.perf_counter()
        r = client.get("/api/search", params={"q": q["question"], "lang": q["language"], "k": 10})
        if r.status_code == 200:
            b = r.json()
            rec["systems"]["ours_search"] = {
                "mode": b["mode"], "latency_ms": ms_since(t0),
                "items": [{"scheme_id": it["scheme_id"], "section_ids": [s["section_id"] for s in it["sections"]]}
                          for it in b["items"]]}
        else:
            rec["systems"]["ours_search"] = {"error": f"HTTP {r.status_code}"}

        try:
            rec["systems"]["ours"] = _chat_record(chat(engine, catalog, q["question"], q["language"],
                                                       q["scheme_id"] or None, None))
        except Exception as exc:  # noqa: BLE001
            rec["systems"]["ours"] = {"error": f"{type(exc).__name__}: {str(exc)[:200]}"}

        if systems["B2"]["run"]:
            user = q["question"] + (f"\n\n(The question is about the scheme: {names[q['scheme_id']]}.)"
                                    if q["scheme_id"] in names else "")
            t0 = time.perf_counter()
            try:
                rec["systems"]["B2"] = {"answer": llm.complete(B2_QA_SYSTEM, user), "citations": [],
                                        "latency_ms": ms_since(t0)}
            except Exception as exc:  # noqa: BLE001
                rec["systems"]["B2"] = {"error": f"{type(exc).__name__}: {str(exc)[:200]}"}

        if systems["B3"]["run"]:
            try:
                with claim_checker_disabled():
                    rec["systems"]["B3"] = _chat_record(chat(engine, catalog, q["question"], q["language"],
                                                             q["scheme_id"] or None, None))
            except Exception as exc:  # noqa: BLE001
                rec["systems"]["B3"] = {"error": f"{type(exc).__name__}: {str(exc)[:200]}"}
        out.append(rec)
    return out


# ----------------------------------------------------------------------------------------- main
def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--fake-llm", action="store_true",
                    help="harness tests only: deterministic fake LLM (refused with the real eval/gold folder)")
    args = ap.parse_args(argv)
    random.seed(SEED)

    if args.fake_llm and GOLD_DIR.resolve() == DEFAULT_GOLD_DIR.resolve():
        print("--fake-llm is for harness tests with EVAL_GOLD_DIR pointing at a temporary folder; refused.")
        return 2

    try:
        profiles, p_problems = load_profiles()
        questions, q_problems = load_questions()
    except GoldError as exc:
        print(f"gold file problem: {exc}")
        return 2
    for p in p_problems + q_problems:
        print(f"gold: {p}")
    if not profiles:
        print("No gold profiles: decision systems (ours, B1, B2, B3) not run. Fill eval/gold/gold_profiles.csv.")
    if not questions:
        print("No gold questions: retrieval and chat systems not run. Fill eval/gold/gold_questions.csv.")

    from fastapi.testclient import TestClient

    from app.chat import llm as app_llm
    from app.db import get_engine
    from app.eligibility.service import get_catalog, get_eligibility_engine
    from app.main import app
    from app.search import embedder as emb_mod
    from eval.llm_baseline import FakeLLM, configured

    if args.fake_llm:
        llm, info = FakeLLM(), {"provider": "fake", "model": "fake-test-llm", "reason_unavailable": None}
        app_llm.set_for_tests(FakeLLM())
    else:
        llm, i = configured()
        info = {"provider": i.provider, "model": i.model or None, "reason_unavailable": i.reason_unavailable}
    llm_ok = llm is not None
    systems = {
        "ours": {"run": bool(profiles or questions)},
        "B1": {"run": bool(profiles)},
        "B2": {"run": llm_ok and bool(profiles or questions),
               "reason": None if llm_ok else f"not run: {info['reason_unavailable']}"},
        "B3": {"run": llm_ok and bool(profiles or questions),
               "reason": None if llm_ok else f"not run: {info['reason_unavailable']} (without an LLM the chat "
                                             "shows only verbatim excerpts, so disabling the checker changes nothing)"},
    }
    for name in ("B2", "B3"):
        if not systems[name]["run"] and systems[name].get("reason"):
            print(f"{name}: {systems[name]['reason']}")

    run_dir = new_run_dir()
    manifest: dict[str, Any] = {
        "created": datetime.now().isoformat(timespec="seconds"), "run_dir": run_dir.name,
        "gold_dir": str(GOLD_DIR), "fake_llm": args.fake_llm,
        "gold_files": {n: sha256_of(GOLD_DIR / n) for n in ("gold_condition_labels.csv", "gold_profiles.csv",
                                                             "gold_questions.csv", "gold_checklists.csv")},
        "gold_counts": {"profiles": len(profiles), "profile_scheme_rows": sum(len(p.expectations) for p in profiles),
                        "questions": len(questions)},
        "gold_problems": p_problems + q_problems,
        "environment": environment(), "baseline_llm": info, "systems": systems,
        "definitions": {
            "B1": "ELIGIBLE iff scheme is in the profile's state or Central and is for individuals",
            "inputs": "ours, B1 and B3 receive the structured profile attributes only; B2 also receives the gold "
                      "row's other facts (keys that are not profile attributes, and values outside the data "
                      "vocabulary) as free text",
            "B2_decision_system_prompt": B2_DECISION_SYSTEM, "B2_qa_system_prompt": B2_QA_SYSTEM,
            "B2_temperature": 0, "B3": "chat pipeline with app.chat.guard.Guard replaced by an accept-all checker",
            "ours_decision_mapping": ENGINE_TO_DECISION,
        },
    }
    decisions: list[dict] = []
    qrecs: list[dict] = []
    with TestClient(app) as client:
        emb_mod.wait_until_loaded(600)
        st = emb_mod.status()
        _, app_status = app_llm.get_llm()
        manifest["environment"].update({
            "query_embedding": {"state": st.state, "model": st.model_name, "model_version": st.model_version},
            "app_llm": {"provider": app_status.provider, "model": app_status.model, "available": app_status.available},
        })
        engine, catalog = get_eligibility_engine(), get_catalog()
        with get_engine().connect() as conn:
            if profiles:
                print(f"decisions: {sum(len(p.expectations) for p in profiles)} profile-scheme rows ...")
                decisions = run_decisions(client, engine, catalog, conn, profiles, llm, systems)
            if questions:
                print(f"questions: {len(questions)} ...")
                qrecs = run_questions(client, engine, catalog, conn, questions, llm, systems)
    if args.fake_llm:
        app_llm.set_for_tests(None)

    def dump(name: str, rows: list[dict]) -> None:
        with (run_dir / name).open("w", encoding="utf-8") as f:
            for r in rows:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")

    dump("decisions.jsonl", decisions)
    dump("questions.jsonl", qrecs)
    (run_dir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nRaw outputs: {run_dir}")
    print(f"Next: python -m eval.metrics --run {run_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
