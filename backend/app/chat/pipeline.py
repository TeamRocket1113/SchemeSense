"""Chat pipeline: route -> engine or retrieval -> guard -> actions, as a stream of events.

Events: ("meta", {...}) once, ("token", {"text"}) for each verified piece of the answer, then
("final", payload). The answer text streams only after it has passed the guard, so an
unsupported claim is never shown, even briefly.

- eligibility_for_me / what_if: the deterministic engine decides; every number and condition
  line is rendered from database values. A configured LLM may rephrase the short summary
  sentence only, with numbers and scheme names held in placeholders that must survive unchanged.
- scheme_fact / documents / how_to_apply: hybrid retrieval, then cited claims (LLM-drafted when a
  provider is configured, otherwise verbatim excerpts), each checked by the guard. Nothing
  supported -> exactly "This information is not available in the source." plus the official link.
- find_schemes: hybrid search; navigation and smalltalk: fixed text and actions.
Actions are built by code from database rows only.

Language (Phase 11): fixed replies, engine summaries and condition lines come from the templates of
the requested language, with figures inserted by code. Verified claims (or verbatim excerpts) are
written in English first, checked by the guard, then machine-translated with figures and official
terms protected and the number guard applied; a claim whose translation is unavailable or rejected
stays in English and the answer says so. Citations always quote the official English text.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Any

from pydantic import ValidationError
from sqlalchemy.engine import Connection

from app import disclaimers
from app.chat import actions as act
from app.chat import aspects
from app.chat.guard import Claim, Guard
from app.chat.intent import (
    AMOUNT, Routed, default_intent, find_scheme_mention, parse_what_if, route, route_with_llm,
)
from app.chat.llm import LLM, LLMError, LLMStatus, Message, complete, get_llm
from app.chat.retrieval import Retrieved, Section, _query_vector, preferred_types, retrieve
from app.chat.textutil import content_terms, contains_url, has_money_figure, norm_ws, passages
from app.db import get_engine
from app.eligibility import followup, whatif
from app.eligibility.engine import EligibilityEngine
from app.eligibility.explain import attribute_label, condition_view, format_quantity, format_value
from app.eligibility.models import EligibilityStatus, Profile, SchemeResult
from app.eligibility.questions import is_structured
from app.i18n.catalog import t
from app.i18n.context import current_lang
from app.i18n.service import translate_record
from app.schemes.catalog import Catalog
from app.search.hybrid import search as hybrid_search
from app.vocab import FIXED_ATTRIBUTES, PROFILE_FIELDS

Event = tuple[str, dict[str, Any]]

LIKELY = frozenset({EligibilityStatus.ELIGIBLE, EligibilityStatus.LIKELY_ELIGIBLE_VERIFICATION_REQUIRED})
class _StatusText:
    """Status names in the request's language (`status.*` templates)."""

    def __getitem__(self, status: EligibilityStatus) -> str:
        return t(f"status.{EligibilityStatus(status).value}")


STATUS_TEXT = _StatusText()
MAX_LINES = 5
MAX_CLAIMS = 6
MAX_EXCERPTS = 3
MAX_LIST_EXCERPTS = 8
PASSAGE_CHARS = 3000
_PROFILE_META = {"applicant_type", "include_non_individual", "declarations"}
_SCHOLARSHIP = re.compile(r"(?i)scholarship|fellowship|freeship|stipend|छात्रवृत्ति|उतवृत्ति|உதவித்தொகை")
# Words that name the kind of section asked about rather than its content.
_TYPE_STEMS = frozenset({"eligib", "criter", "qualif", "benefi", "docume", "certif", "apply", "applic",
                         "proces", "proced", "steps", "overvi", "amount", "money", "rupee", "rupees", "cash",
                         "financ", "assist", "receiv", "paid", "offer", "offers", "requir", "needed"})


@dataclass(frozen=True, slots=True)
class ChatInput:
    messages: list[Message]
    profile: Profile | None
    language: str
    scheme_id: str | None
    page: str | None


@dataclass
class Turn:
    intent: str
    intent_source: str
    scheme_id: str | None
    parts: list[str] = field(default_factory=list)
    citations: list[dict[str, Any]] = field(default_factory=list)
    actions: list[dict[str, Any] | None] = field(default_factory=list)
    not_in_source: bool = False
    guard: dict[str, Any] | None = None
    retrieval: dict[str, Any] | None = None
    disclaimers: dict[str, str] = field(default_factory=lambda: {"chat": disclaimers.get("chat")})
    llm_used: bool = False
    language: str = "en"
    translation: dict[str, Any] | None = None

    def say(self, md: str) -> Event:
        self.parts.append(md)
        return ("token", {"text": md})

    def cite(self, catalog: Catalog, section: Section, quote: str) -> int:
        for c in self.citations:
            if c["section_id"] == section.section_id and c["quote"] == quote:
                return c["n"]
        n = len(self.citations) + 1
        m = catalog.schemes[section.scheme_id]
        self.citations.append({"n": n, "section_id": section.section_id, "scheme_id": section.scheme_id,
                               "scheme_name": m.scheme_name, "section_type": section.section_type,
                               "quote": quote, "href": f"/schemes/{m.slug}#{section.section_id}"})
        return n

    @property
    def answer(self) -> str:
        return "".join(self.parts).strip()


# ------------------------------------------------------------------------------------- helpers
def _has_details(profile: Profile | None) -> bool:
    return profile is not None and bool(set(profile.to_engine_dict()) - _PROFILE_META)


def _value_text(attribute: str, value: Any) -> str:
    unit = PROFILE_FIELDS[attribute][1] if attribute in PROFILE_FIELDS else None
    return format_quantity(value, unit) if unit and isinstance(value, (int, float)) else format_value(value)


_FIG = re.compile(r"\*\*[^*]+\*\*|₹?\d[\d,]*(?:\.\d+)?%?")
_PH = re.compile(r"\[\[(\d+)\]\]")


def rephrase(llm: LLM | None, text: str) -> tuple[str, bool]:
    """Let the LLM reword a deterministic sentence. Figures and **names** become [[n]]
    placeholders; the reply is used only if every placeholder survives exactly once and it adds
    no digit or link. Otherwise the deterministic text is kept."""
    if llm is None:
        return text, False
    held: list[str] = []

    def hold(m: re.Match[str]) -> str:
        held.append(m.group(0))
        return f"[[{len(held)}]]"

    masked = _FIG.sub(hold, text)
    system = ("Rewrite the user's text as one or two short, plain and friendly English sentences for a citizen. "
              "Keep every placeholder such as [[1]] exactly once and unchanged. Do not add numbers, names, "
              "links or any fact that is not in the text. Output only the rewritten text.")
    try:
        out = complete(llm, system, [Message("user", masked)], max_tokens=200).strip()
    except LLMError:
        return text, False
    phs = _PH.findall(out)
    if sorted(phs, key=int) != [str(i) for i in range(1, len(held) + 1)]:
        return text, False
    if re.search(r"\d", _PH.sub("", out)) or contains_url(out) or "*" in _PH.sub("", out):
        return text, False
    return _PH.sub(lambda m: held[int(m.group(1)) - 1], out), True


def _grounding_actions(conn: Connection, catalog: Catalog, intent: str, scheme_id: str,
                       first_section: str | None) -> list[dict[str, Any] | None]:
    if intent == "documents":
        return [act.add_to_checklist(catalog, scheme_id), act.open_scheme(catalog, scheme_id, first_section),
                act.open_checklist(), act.official(conn, catalog, scheme_id)]
    if intent == "how_to_apply":
        return [act.apply_or_official(conn, catalog, scheme_id), act.open_scheme(catalog, scheme_id, first_section),
                act.add_to_checklist(catalog, scheme_id), act.view_eligibility(catalog, scheme_id)]
    return [act.open_scheme(catalog, scheme_id, first_section), act.apply_or_official(conn, catalog, scheme_id),
            act.view_eligibility(catalog, scheme_id), act.add_to_checklist(catalog, scheme_id)]


# --------------------------------------------------------------------------- grounded answers
def pick_excerpts(sections: list[Section], message: str, intent: str, asks_amount: bool, types: tuple[str, ...],
                  scheme_name: str) -> list[tuple[Section, str]]:
    """No-LLM answer: verbatim passages from the retrieved sections (deterministic). When the
    question asks about a specific aspect (tax, a last date, how many, ...) only passages that
    state it are used, so a general passage is never offered as the answer."""
    asked = aspects.detect(message)
    name_stems = frozenset(content_terms(scheme_name))
    terms = content_terms(message, name_stems) - _TYPE_STEMS
    typed = [s for s in sections if s.section_type in types]
    if intent in ("documents", "how_to_apply") and typed:
        return [(s, p) for s in typed for p in passages(s.text) if aspects.supports(p, asked)][:MAX_LIST_EXCERPTS]
    if asked:
        sections_passages = [(s, p) for s in sections for p in passages(s.text) if aspects.supports(p, asked)]
        if asks_amount:
            sections_passages = [(s, p) for s, p in sections_passages if has_money_figure(p)]
        return sections_passages[:MAX_EXCERPTS]
    scored = []
    for rank, s in enumerate(sections):
        for j, p in enumerate(passages(s.text)):
            if asks_amount and not has_money_figure(p):
                continue
            overlap = len(terms & content_terms(p))
            # An amount must be stated in a section of the asked-for type, or next to the words asked about.
            if asks_amount and s.section_type not in types and overlap == 0:
                continue
            if not asks_amount and terms and overlap == 0:
                continue
            scored.append((-overlap, s.section_type not in types, rank, j, s, p))
    if not terms and not asks_amount:
        return [(s, p) for s in (typed or sections)[:1] for p in passages(s.text)[:MAX_EXCERPTS]]
    scored.sort(key=lambda t: t[:4])
    return [(s, p) for *_, s, p in scored[:MAX_EXCERPTS]]


_DRAFT_SYSTEM = (
    "You answer questions about Indian government schemes using ONLY the numbered passages given. "
    "Output JSON Lines only: one JSON object per line, no prose, no Markdown, no code fences. Each line is "
    '{"claim": "<one short English sentence that answers part of the question>", "section_id": "<the id of the '
    'passage that supports it>", "quote": "<an exact, verbatim span copied from that passage that supports the '
    'claim>"}. Copy figures exactly as written in the passage; never compute, convert, round or estimate. '
    "Never include links or web addresses. If the passages do not answer the question, output exactly one line: "
    '{"not_in_source": true}. At most 5 lines.'
)


def _draft_prompt(question: str, sections: list[Section], catalog: Catalog) -> str:
    blocks = []
    for s in sections:
        name = catalog.schemes[s.scheme_id].scheme_name
        blocks.append(f"[section_id: {s.section_id}] ({name} — {s.section_type})\n{s.text[:PASSAGE_CHARS]}")
    return "Passages:\n\n" + "\n\n".join(blocks) + f"\n\nQuestion: {question}"


def draft_claims(llm: LLM, question: str, history: list[Message], sections: list[Section],
                 catalog: Catalog) -> Iterator[Claim]:
    """Stream claims from the model's JSON Lines as each line completes. Malformed lines are
    skipped; nothing from the model other than claim text, section id and quote is read."""
    msgs = [*history[-4:], Message("user", _draft_prompt(question, sections, catalog))]
    buf = ""
    count = 0

    def parse(line: str) -> Claim | None:
        line = line.strip().strip(",")
        if not line.startswith("{"):
            return None
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            return None
        if not isinstance(obj, dict) or obj.get("not_in_source"):
            return None
        c, s, q = obj.get("claim"), obj.get("section_id"), obj.get("quote")
        if isinstance(c, str) and isinstance(s, str) and isinstance(q, str):
            return Claim(c.strip(), s.strip(), q)
        return None

    for chunk in llm.stream(_DRAFT_SYSTEM, msgs, max_tokens=900):
        buf += chunk
        while "\n" in buf:
            line, buf = buf.split("\n", 1)
            c = parse(line)
            if c is not None:
                count += 1
                yield c
                if count >= MAX_CLAIMS:
                    return
    c = parse(buf)
    if c is not None:
        yield c


def localize_claim(turn: Turn, english: str, section: Section, scheme_name: str) -> str:
    """A verified English claim in the answer language: machine-translated with figures and official
    terms protected, number-guarded and cached; English when no checked translation is available.
    The citation keeps quoting the English source either way."""
    if turn.language == "en":
        return english
    stats = turn.translation = turn.translation or {"engine": None, "claims_translated": 0, "claims_in_english": 0}
    tr = translate_record(get_engine(), source_table="explanation_cache",
                          record_id=f"chat:{section.section_id}", field="claim", english=english,
                          lang=turn.language, keep_english=[scheme_name])
    stats["engine"] = tr.engine or stats["engine"]
    if tr.translated_text:
        stats["claims_translated"] += 1
        return tr.translated_text
    stats["claims_in_english"] += 1
    return english


def grounded(ctx: Ctx, turn: Turn, routed: Routed) -> Iterator[Event]:
    msg = ctx.message
    types = preferred_types(routed.intent, msg, routed.asks_amount)
    with get_engine().connect() as conn:
        allowed = ctx.allowed_scheme_ids()
        got: Retrieved = retrieve(conn, msg, scheme_id=turn.scheme_id, types=types, allowed_scheme_ids=allowed,
                                 catalog=ctx.catalog)
        conn.rollback()
        turn.retrieval = {"mode": got.mode, "reason": got.reason, "sections": [s.section_id for s in got.sections]}
        if not got.sections:
            turn.not_in_source = True
            yield turn.say(disclaimers.get("not_in_source"))
            turn.actions = [act.search(msg)]
            turn.guard = Guard({}).stats.as_dict()
            return
        scheme_id = got.sections[0].scheme_id
        named = turn.scheme_id is not None
        turn.scheme_id = scheme_id
        m = ctx.catalog.schemes[scheme_id]
        texts = {s.section_id: s.text for s in got.sections}
        by_id = {s.section_id: s for s in got.sections}
        guard = Guard(texts, require_figure=routed.asks_amount)
        heading = (f"**{m.scheme_name}**\n\n" if named
                   else t("chat.closest_match", scheme=m.scheme_name) + "\n\n")
        started = False
        first_section: str | None = None
        asked = aspects.detect(msg)

        def emit(text: str, section: Section, quote: str) -> Event:
            nonlocal started, first_section
            n = turn.cite(ctx.catalog, section, quote)
            first_section = first_section or section.section_id
            prefix = "" if started else heading
            started = True
            return turn.say(f"{prefix}- {localize_claim(turn, text, section, m.scheme_name)} [{n}]\n")

        llm_ok = False
        if ctx.llm is not None:
            try:
                for c in draft_claims(ctx.llm, msg, ctx.history, got.sections, ctx.catalog):
                    # A claim about an asked aspect must quote text that states it (e.g. a tax
                    # question is not answered by a quote of the amount).
                    if aspects.supports(c.quote, asked) and guard.check(c):
                        turn.llm_used = True
                        yield emit(norm_ws(c.text), by_id[c.section_id], norm_ws(c.quote))
                llm_ok = True
                turn.llm_used = True
            except LLMError as exc:
                ctx.llm_error = str(exc)
        if not llm_ok and not started:
            for s, p in pick_excerpts(got.sections, msg, routed.intent, routed.asks_amount, types, m.scheme_name):
                if guard.check(Claim(p, s.section_id, p), claim_text_is_quote=True):
                    yield emit(norm_ws(p), s, norm_ws(p))
        guard.log(routed.intent, "llm" if turn.llm_used else "excerpts")
        turn.guard = guard.stats.as_dict()
        if started and turn.translation and turn.translation["claims_in_english"]:
            yield turn.say(f"\n_{t('chat.english_kept')}_\n")
        if not started:
            turn.not_in_source = True
            turn.citations = []
            yield turn.say(disclaimers.get("not_in_source"))
            turn.actions = [act.official(conn, ctx.catalog, scheme_id), act.open_scheme(ctx.catalog, scheme_id),
                            act.search(msg)]
            return
        turn.actions = _grounding_actions(conn, ctx.catalog, routed.intent, scheme_id, first_section)


# ---------------------------------------------------------------------------- engine answers
def _need_profile(ctx: Ctx, turn: Turn) -> Iterator[Event]:
    yield turn.say(t("chat.need_profile"))
    q = followup.follow_up(ctx.engine, {})["question"]
    turn.actions = [act.answer_follow_up(q["attribute"]) if q else None]
    if turn.scheme_id:
        turn.actions += [act.view_eligibility(ctx.catalog, turn.scheme_id), act.open_scheme(ctx.catalog, turn.scheme_id)]
    turn.disclaimers["privacy"] = disclaimers.get("privacy")


def _verified_condition_citations(conn: Connection, turn: Turn, catalog: Catalog, rows: list[dict[str, Any]]
                                  ) -> dict[str, int]:
    """Cite a condition's source sentence only when it is verbatim in its source section."""
    from app.chat.retrieval import _load
    ids = [r["source_section_id"] for r in rows if r.get("source_section_id")]
    secs = _load(conn, ids)
    out = {}
    for r in rows:
        s = secs.get(r.get("source_section_id") or "")
        q = norm_ws(r["original_source_sentence"] or "")
        if s is not None and len(q) >= 12 and q in norm_ws(s.text):
            out[r["condition_id"]] = turn.cite(catalog, s, q)
    return out


def _condition_lines(conn: Connection, turn: Turn, catalog: Catalog, conds) -> str:
    rows = [condition_view(c) for c in conds]
    cites = _verified_condition_citations(conn, turn, catalog, rows[:MAX_LINES])
    lines = []
    for r in rows[:MAX_LINES]:
        n = cites.get(r["condition_id"])
        lines.append(f"- {r['result_label']}: {r['line']}" + (f" [{n}]" if n else ""))
    if len(rows) > MAX_LINES:
        lines.append("- " + t("chat.more_lines", n=len(rows) - MAX_LINES))
    return "\n".join(lines) + "\n"


def _scheme_whatif_action(ctx: Ctx, r: SchemeResult, pdict: dict[str, Any]) -> dict[str, Any] | None:
    """A what-if that, re-run through the engine, moves this scheme out of NOT_ELIGIBLE."""
    for t in r.failed:
        cand = whatif._candidate(t)
        if cand is None or cand[0] in FIXED_ATTRIBUTES:
            continue
        a, v, _ = cand
        new = ctx.engine.evaluate(r.scheme_id, whatif.apply_changes(pdict, {a: v}))
        if new.status != EligibilityStatus.NOT_ELIGIBLE:
            return act.run_what_if(a, v, _value_text(a, v))
    return None


def eligibility(ctx: Ctx, turn: Turn) -> Iterator[Event]:
    if not _has_details(ctx.profile):
        yield from _need_profile(ctx, turn)
        return
    assert ctx.profile is not None
    pdict = ctx.profile.to_engine_dict()
    turn.disclaimers["results"] = disclaimers.get("results")
    with get_engine().connect() as conn:
        if turn.scheme_id:
            r = ctx.engine.evaluate(turn.scheme_id, pdict)
            m = ctx.catalog.schemes[turn.scheme_id]
            label = STATUS_TEXT[r.status]
            if r.status == EligibilityStatus.POSSIBLY_ELIGIBLE and r.no_rules_extracted:
                label = t("status.no_rules")
            yield turn.say(t("chat.scheme_status", scheme=m.scheme_name, status=label) + "\n\n")
            if r.status == EligibilityStatus.NOT_ELIGIBLE:
                yield turn.say(t("chat.failed_intro") + "\n")
                yield turn.say(_condition_lines(conn, turn, ctx.catalog, r.failed))
            elif r.status == EligibilityStatus.POSSIBLY_ELIGIBLE and r.unknown:
                yield turn.say(t("chat.unknown_intro") + "\n")
                yield turn.say(_condition_lines(conn, turn, ctx.catalog, r.unknown))
            elif r.status in LIKELY:
                yield turn.say(t("chat.all_met") + "\n")
            elif r.status == EligibilityStatus.NOT_APPLICABLE and r.reason:
                from app.api.eligibility import reason_text
                yield turn.say(t("chat.reason", reason=reason_text(r.reason)) + "\n")
            follow = None
            if r.status == EligibilityStatus.POSSIBLY_ELIGIBLE:
                attrs = [t.attribute for t in r.unknown if is_structured(t.attribute) and t.attribute not in pdict]
                follow = act.answer_follow_up(attrs[0]) if attrs else None
            whatif_action = (_scheme_whatif_action(ctx, r, pdict)
                             if r.status == EligibilityStatus.NOT_ELIGIBLE else None)
            if whatif_action:
                turn.disclaimers["what_if"] = disclaimers.get("what_if")
            turn.actions = [act.view_eligibility(ctx.catalog, turn.scheme_id), follow, whatif_action,
                            act.apply_or_official(conn, ctx.catalog, turn.scheme_id),
                            act.add_to_checklist(ctx.catalog, turn.scheme_id)]
            return

        results = ctx.engine.evaluate_all(pdict)
        summary_key = "chat.summary"
        if _SCHOLARSHIP.search(ctx.message):
            results = {k: v for k, v in results.items() if _is_scholarship(ctx.catalog, k)}
            summary_key = "chat.summary_scholarship"
        likely = sorted((r for r in results.values() if r.status in LIKELY), key=lambda r: r.scheme_name)
        possibly = sorted((r for r in results.values() if r.status == EligibilityStatus.POSSIBLY_ELIGIBLE),
                          key=lambda r: (len(r.unknown), r.scheme_name))
        n_not = sum(r.status == EligibilityStatus.NOT_ELIGIBLE for r in results.values())
        checked = sum(r.status != EligibilityStatus.NOT_APPLICABLE for r in results.values())
        summary = t(summary_key, likely=len(likely), possibly=len(possibly), not_eligible=n_not, checked=checked)
        text, used = rephrase(ctx.llm if current_lang() == "en" else None, summary)
        turn.llm_used |= used
        yield turn.say(text + "\n\n")
        shown = likely[:MAX_LINES] or possibly[:MAX_LINES]
        if shown:
            yield turn.say(t("chat.likely_list" if likely else "chat.possibly_list") + "\n"
                           + "".join(f"- **{r.scheme_name}** — {STATUS_TEXT[r.status]}\n" for r in shown))
        q = followup.follow_up(ctx.engine, pdict, results=results)["question"]
        turn.actions = [*(act.open_scheme(ctx.catalog, r.scheme_id) for r in shown[:2]),
                        act.answer_follow_up(q["attribute"]) if q else None, act.open_checklist()]


def _is_scholarship(catalog: Catalog, scheme_id: str) -> bool:
    m = catalog.schemes[scheme_id]
    return bool(_SCHOLARSHIP.search(m.scheme_name)) or any(c.value == "education_learning" for c in m.categories)


def what_if_answer(ctx: Ctx, turn: Turn) -> Iterator[Event]:
    if not _has_details(ctx.profile):
        yield from _need_profile(ctx, turn)
        return
    assert ctx.profile is not None
    pdict = ctx.profile.to_engine_dict()
    turn.disclaimers["what_if"] = disclaimers.get("what_if")
    ask = parse_what_if(ctx.message, pdict)
    if ask is not None and len(ask.candidates) > 1:
        yield turn.say(t("chat.which_income") + "\n\n")
        yield turn.say(f"_{disclaimers.get('what_if')}_")
        turn.actions = [act.run_what_if(a, v, _value_text(a, v)) for a, v in ask.candidates]
        return
    if ask is not None:
        (a, v), = ask.candidates
        try:
            Profile.model_validate({**pdict, a: v})
        except ValidationError:
            ask = None
    if ask is None:
        s = whatif.suggestions(ctx.engine, pdict)
        rows = s["changeable"][:3]
        if rows:
            yield turn.say(t("chat.whatif_intro") + "\n"
                           + "".join(f"- {r['sentence']}\n" for r in rows) + "\n")
        else:
            yield turn.say(t("chat.whatif_none") + "\n\n")
        yield turn.say(f"_{disclaimers.get('what_if')}_")
        turn.actions = [act.run_what_if(r["attribute"], r["value"], r["value_text"]) for r in rows]
        return

    (a, v), = ask.candidates
    v = getattr(Profile.model_validate({**pdict, a: v}), a)
    out = whatif.what_if(ctx.engine, pdict, {a: v})
    sm = out["summary"]
    vt = _value_text(a, v)
    parts = [t("whatif.part_likely", n=sm["to_likely"])] if sm["to_likely"] else []
    if sm["to_possibly"]:
        parts.append(t("whatif.part_possibly", n=sm["to_possibly"]))
    n = sm["no_longer_failing"]
    label = attribute_label(a)
    cond = t("chat.whatif_cond", label=label.lower() if current_lang() == "en" else label, value=vt)
    sentence = (t("chat.whatif_one" if n == 1 else "chat.whatif_many", cond=cond, n=n)
                + (t("chat.whatif_parts", parts=t("join.sep").join(parts)) if parts else "")
                + (t("chat.whatif_newly", n=sm["newly_failing"]) if sm["newly_failing"] else "")
                + t("chat.whatif_end"))
    text, used = rephrase(ctx.llm if current_lang() == "en" else None, sentence)
    turn.llm_used |= used
    yield turn.say(text + "\n\n")
    if a in FIXED_ATTRIBUTES:
        yield turn.say(f"{whatif.fixed_note()}\n\n")
    changed = out["scheme_changes"][:MAX_LINES]
    if changed:
        yield turn.say("".join(f"- **{c['scheme_name']}**: {STATUS_TEXT[c['before']]} → {STATUS_TEXT[c['after']]}\n"
                               for c in changed) + "\n")
    yield turn.say(f"_{disclaimers.get('what_if')}_")
    turn.actions = [act.run_what_if(a, v, vt),
                    *(act.open_scheme(ctx.catalog, c["scheme_id"]) for c in out["scheme_changes"][:2])]


# --------------------------------------------------------------------------- other intents
def find_schemes(ctx: Ctx, turn: Turn) -> Iterator[Event]:
    msg = ctx.message
    state = ctx.profile.state if ctx.profile and ctx.profile.state else None
    vec, mode, reason, model = _query_vector(msg)
    with get_engine().connect() as conn:
        body = hybrid_search(conn, ctx.catalog, q=msg, k=15, query_vector=vec, model_name=model, state=state,
                             include_central=True, level=None, category_values=[])
        conn.rollback()
    turn.retrieval = {"mode": mode, "reason": reason}
    show_all = ctx.profile is not None and (ctx.profile.include_non_individual
                                            or ctx.profile.applicant_type != "individual")
    items = [it for it in body["items"]
             if show_all or ctx.engine.rb.schemes[it["scheme_id"]].evaluate_for_individual_profile][:MAX_LINES]
    filters = {"state": state, "include_central": True} if state else {}
    if not items:
        note = ""
        if mode == "keyword_only" and re.search(r"[^\x00-\x7F]", msg):
            note = t("chat.no_multilingual")
        yield turn.say(t("chat.no_match") + note)
        turn.actions = [act.search(msg, filters)]
        return
    pdict = ctx.profile.to_engine_dict() if _has_details(ctx.profile) else None
    yield turn.say((t("chat.matches_state", state=format_value(state)) if state else t("chat.matches")) + "\n")
    lines = []
    for it in items:
        status = ""
        if pdict is not None:
            r = ctx.engine.evaluate(it["scheme_id"], pdict)
            status = t("chat.match_status", status=STATUS_TEXT[r.status])
        lines.append(f"- **{it['scheme_name']}** ({format_value(it['state'])}){status}\n")
    yield turn.say("".join(lines))
    if pdict is not None:
        turn.disclaimers["results"] = disclaimers.get("results")
    turn.actions = [*(act.open_scheme(ctx.catalog, it["scheme_id"]) for it in items[:3]), act.search(msg, filters)]


def navigation(ctx: Ctx, turn: Turn) -> Iterator[Event]:
    msg = ctx.message.lower()
    with get_engine().connect() as conn:
        if re.search(r"checklist|check list|my list|चेकलिस्ट|சரிபார்ப்பு", msg):
            yield turn.say(t("chat.open_checklist"))
            turn.actions = [act.open_checklist()]
        elif turn.scheme_id and re.search(r"official", msg):
            a = act.official(conn, ctx.catalog, turn.scheme_id)
            yield turn.say(t("chat.official_here") if a else t("chat.no_official"))
            turn.actions = [a, act.open_scheme(ctx.catalog, turn.scheme_id)]
        elif turn.scheme_id:
            yield turn.say(t("chat.opening", scheme=ctx.catalog.schemes[turn.scheme_id].scheme_name))
            turn.actions = [act.open_scheme(ctx.catalog, turn.scheme_id),
                            act.apply_or_official(conn, ctx.catalog, turn.scheme_id)]
        else:
            yield turn.say(t("chat.search_here"))
            turn.actions = [act.search(ctx.message)]


_THANKS = re.compile(r"(?i)thank|thx|धन्यवाद|शुक्रिया|நன்றி")


def smalltalk(ctx: Ctx, turn: Turn) -> Iterator[Event]:
    if _THANKS.search(ctx.message):
        yield turn.say(t("chat.thanks"))
        return
    yield turn.say(t("chat.hello"))
    if _has_details(ctx.profile):
        turn.actions = [act.open_checklist()]


# ------------------------------------------------------------------------------------- driver
@dataclass
class Ctx:
    inp: ChatInput
    engine: EligibilityEngine
    catalog: Catalog
    llm: LLM | None
    llm_status: LLMStatus
    llm_error: str | None = None

    @property
    def message(self) -> str:
        return self.inp.messages[-1].content

    @property
    def history(self) -> list[Message]:
        return self.inp.messages[:-1]

    @property
    def profile(self) -> Profile | None:
        return self.inp.profile

    def allowed_scheme_ids(self) -> list[str] | None:
        st = self.profile.state if self.profile else None
        return list(self.engine.rb.ids_for_state(st)) if st else None


HANDLERS = {"eligibility_for_me": eligibility, "what_if": what_if_answer, "find_schemes": find_schemes,
            "navigation": navigation, "smalltalk": smalltalk}


def run(inp: ChatInput, engine: EligibilityEngine, catalog: Catalog) -> Iterator[Event]:
    llm, status = get_llm()
    ctx = Ctx(inp, engine, catalog, llm, status)
    msg = ctx.message
    mentioned = find_scheme_mention(msg, catalog, get_engine())
    scheme_id = mentioned or inp.scheme_id
    routed = route(msg, scheme_known=scheme_id is not None, scheme_named=mentioned is not None)
    llm_routed = False
    if routed is None:
        label = route_with_llm(llm, msg) if llm is not None else None
        if label is not None:
            routed, llm_routed = Routed(label, "llm", bool(AMOUNT.search(msg))), True  # type: ignore[arg-type]
        else:
            routed = default_intent(msg, scheme_known=scheme_id is not None)
    turn = Turn(routed.intent, routed.source, scheme_id, llm_used=llm_routed, language=current_lang())
    yield ("meta", {"intent": routed.intent, "intent_source": routed.source, "scheme_id": scheme_id})

    handler = HANDLERS.get(routed.intent)
    if handler is not None:
        yield from handler(ctx, turn)
    else:
        yield from grounded(ctx, turn, routed)

    with get_engine().connect() as conn:
        actions = act.enforce_database_urls(conn, act.finalize(turn.actions))
    yield ("final", {
        "answer_markdown": turn.answer,
        "citations": turn.citations,
        "actions": actions,
        "not_in_source": turn.not_in_source,
        "intent": turn.intent,
        "intent_source": turn.intent_source,
        "context": {"scheme_id": turn.scheme_id},
        "language": inp.language,
        "answer_language": turn.language,
        "translation": turn.translation,
        "guard": turn.guard,
        "retrieval": turn.retrieval,
        "llm": {"provider": status.provider, "available": status.available, "used": turn.llm_used,
                "reason": status.reason if not status.available else ctx.llm_error},
        "disclaimers": turn.disclaimers,
    })
