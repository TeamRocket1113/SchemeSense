"""Translation validation sheets for human rating (Phase 11, CLAUDE.md section 9).

SchemeSense makes no claim about translation quality. This script fills rating sheets that
people fluent in Hindi or Tamil complete by hand; only their ratings can say anything about
quality.

    python -m eval.translation_validation export [--langs hi ta] [--sample-sections 40] [--translate]
    python -m eval.translation_validation import eval/translation_validation/translation_validation_hi.csv --reviewer "Name"
    python -m eval.translation_validation summary

export   One CSV per language (UTF-8 with BOM, opens in Excel / Google Sheets) with a row per item:
           ui_string       frontend locale files (src/locales/<lang>.json vs en.json)
           backend_string  server catalogs (app/i18n/locales/<lang>.json vs the English catalog)
           translation     rows of the `translations` cache (scheme sections, chat claims)
         `--sample-sections N --translate` first draws a seeded, stratified sample of N scheme
         sections per language (by section type and level) and translates them through the
         configured translator, so the sheet has machine translations to rate. Without a
         configured translator it stops and says so; nothing is invented.
         Automatic columns (figure check, placeholder check, glossary terms) are filled in;
         the rating columns are left empty for reviewers.
import   Reads a completed sheet. For `translation` rows with a decision, sets
         translations.quality_status to human_reviewed (accept = Y) or rejected (accept = N or
         numbers_ok = N), with reviewer and reviewed_at. Locale strings are not changed by
         import: fix them in the locale files.
summary  Counts of rated rows and mean ratings per language and kind from the completed sheets,
         or "not yet measured" when no ratings exist.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import random
import statistics
import sys
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

from sqlalchemy import text

from app.db import SCHEMA, get_engine
from app.i18n import glossary, numguard
from app.i18n.catalog import english, locale, placeholders
from app.i18n.service import translate_record
from app.i18n.translator import get_translator

OUT_DIR = Path(__file__).with_name("translation_validation")
LANGS = ("hi", "ta")
LANG_NAMES = {"hi": "Hindi", "ta": "Tamil"}
RATING_COLUMNS = ["adequacy_1to5", "fluency_1to5", "terminology_ok_YN", "numbers_ok_YN", "accept_YN",
                  "reviewer", "comments"]
COLUMNS = ["item_id", "kind", "source_table", "source_record_id", "source_field", "target_language",
           "english_text", "translated_text", "engine", "glossary_version", "quality_status",
           "auto_figures_check", "auto_placeholders_check", "glossary_terms_in_source"] + RATING_COLUMNS


# ------------------------------------------------------------------------------------ helpers
def ui_locales_dir() -> Path | None:
    candidates = [os.environ.get("UI_LOCALES_DIR"),
                  Path(__file__).resolve().parents[2] / "frontend" / "src" / "locales"]
    for c in candidates:
        if c and Path(c, "en.json").is_file():
            return Path(c)
    return None


def _flat(o: dict, p: str = "") -> dict[str, str]:
    out: dict[str, str] = {}
    for k, v in o.items():
        if isinstance(v, dict):
            out.update(_flat(v, f"{p}{k}."))
        else:
            out[f"{p}{k}"] = v
    return out


def _ui_placeholders(s: str) -> set[str]:
    import re
    return set(re.findall(r"\{\{\s*(\w+)\s*\}\}", s))


def _terms(english_text: str, lang: str) -> str:
    return "; ".join(glossary.mask_terms(english_text, lang).found)


def _figures(en: str, tr: str | None) -> str:
    if not tr:
        return "no_translation"
    g = numguard.check(en, tr)
    return "pass" if g.ok else f"fail:{g.reason}"


def _row(**kw) -> dict[str, str]:
    r = {c: "" for c in COLUMNS}
    r.update({k: "" if v is None else str(v) for k, v in kw.items()})
    return r


# ---------------------------------------------------------------------------------- sampling
def sample_sections(n: int, seed: int) -> list[tuple[str, str, str]]:
    """A seeded sample of (section_id, scheme_name, cleaned_text), stratified by section type and
    level so every kind of text is represented."""
    with get_engine().connect() as conn:
        rows = conn.execute(text(
            f"SELECT s.section_id, s.section_type, sc.level, sc.scheme_name, s.cleaned_text "
            f"FROM {SCHEMA}.scheme_sections s JOIN {SCHEMA}.schemes sc USING (scheme_id) "
            f"WHERE s.char_count BETWEEN 80 AND 1100 ORDER BY s.section_id")).all()
    strata: dict[tuple[str, str], list] = defaultdict(list)
    for r in rows:
        strata[(r.section_type, r.level)].append(r)
    rng = random.Random(seed)
    keys = sorted(strata)
    picked: list = []
    i = 0
    while len(picked) < n and any(strata.values()):
        k = keys[i % len(keys)]
        if strata[k]:
            picked.append(strata[k].pop(rng.randrange(len(strata[k]))))
        i += 1
    return [(r.section_id, r.scheme_name, r.cleaned_text) for r in picked]


# ------------------------------------------------------------------------------------ export
def export(langs: list[str], sample: int, do_translate: bool, seed: int, out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    if do_translate:
        tr, st = get_translator()
        if tr is None:
            sys.exit(f"No translator configured ({st.reason}). Set TRANSLATOR and its keys in .env, or run "
                     f"export without --translate to rate the locale strings and existing cache rows only.")
        for lang in langs:
            results = Counter()
            for sid, name, body in sample_sections(sample, seed):
                r = translate_record(get_engine(), source_table="scheme_sections", record_id=sid, field="cleaned_text",
                                     english=body, lang=lang, keep_english=[name])
                results[r.status] += 1
            print(f"[{lang}] sampled {sample} sections: {dict(results)}")

    ui_dir = ui_locales_dir()
    if ui_dir is None:
        print("NOTE: frontend locale files not found (set UI_LOCALES_DIR); UI strings are NOT in these sheets.")
    en_cat = english()
    for lang in langs:
        rows: list[dict[str, str]] = []
        if ui_dir is not None:
            en_ui = _flat(json.loads((ui_dir / "en.json").read_text(encoding="utf-8")))
            tr_ui = _flat(json.loads((ui_dir / f"{lang}.json").read_text(encoding="utf-8")))
            for k, en_s in en_ui.items():
                t_s = tr_ui.get(k)
                rows.append(_row(item_id=f"ui:{k}", kind="ui_string", source_table="ui_strings", source_record_id=k,
                                 source_field="frontend_locale", target_language=lang, english_text=en_s,
                                 translated_text=t_s, engine="locale_file", quality_status="machine_unreviewed",
                                 auto_figures_check=_figures(en_s, t_s),
                                 auto_placeholders_check="pass" if t_s is not None and
                                 _ui_placeholders(en_s) == _ui_placeholders(t_s) else "fail",
                                 glossary_terms_in_source=_terms(en_s, lang)))
        tr_cat = locale(lang)
        for k, en_s in en_cat.items():
            t_s = tr_cat.get(k)
            rows.append(_row(item_id=f"api:{k}", kind="backend_string", source_table="ui_strings", source_record_id=k,
                             source_field="backend_catalog", target_language=lang, english_text=en_s,
                             translated_text=t_s, engine="locale_file", quality_status="machine_unreviewed",
                             auto_figures_check=_figures(en_s, t_s),
                             auto_placeholders_check="pass" if t_s is not None and placeholders(t_s) <=
                             (placeholders(en_s) | {"requirement", "clause"}) else "fail",
                             glossary_terms_in_source=_terms(en_s, lang)))
        with get_engine().connect() as conn:
            cache = conn.execute(text(
                f"SELECT t.translation_id, t.source_table, t.source_record_id, t.source_field, t.translated_text, "
                f"t.translation_engine, t.glossary_version, t.quality_status, t.source_text_hash, "
                f"s.cleaned_text AS english FROM {SCHEMA}.translations t "
                f"LEFT JOIN {SCHEMA}.scheme_sections s ON t.source_table = 'scheme_sections' "
                f"AND s.section_id = t.source_record_id WHERE t.target_language = :l ORDER BY t.translation_id"),
                {"l": lang}).all()
        for c in cache:
            en_s = c.english or ""   # chat claims are not stored in English; the sheet links the section
            rows.append(_row(item_id=f"tr:{c.translation_id}", kind="translation", source_table=c.source_table,
                             source_record_id=c.source_record_id, source_field=c.source_field, target_language=lang,
                             english_text=en_s, translated_text=c.translated_text, engine=c.translation_engine,
                             glossary_version=c.glossary_version, quality_status=c.quality_status,
                             auto_figures_check=_figures(en_s, c.translated_text) if en_s else "english_not_stored",
                             auto_placeholders_check="n/a", glossary_terms_in_source=_terms(en_s, lang)))
        path = out_dir / f"translation_validation_{lang}.csv"
        with path.open("w", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(f, fieldnames=COLUMNS)
            w.writeheader()
            w.writerows(rows)
        kinds = Counter(r["kind"] for r in rows)
        auto_fail = Counter(r["kind"] for r in rows if r["auto_figures_check"].startswith("fail")
                            or r["auto_placeholders_check"] == "fail")
        print(f"[{lang}] wrote {path} — {dict(kinds)}; automatic check failures: {dict(auto_fail) or 'none'}. "
              f"Ratings: empty (to be filled by a {LANG_NAMES[lang]} reviewer).")
    _write_guide(out_dir)


def _write_guide(out_dir: Path) -> None:
    (out_dir / "README.md").write_text(f"""# Translation validation sheets

Generated {date.today().isoformat()} by `python -m eval.translation_validation export`.
SchemeSense does not claim any translation quality; these sheets are for people fluent in the
target language to rate. Leave a cell empty when unsure.

| column | how to fill it |
|---|---|
| adequacy_1to5 | 5 = all meaning kept, 3 = some meaning lost, 1 = wrong or misleading |
| fluency_1to5 | 5 = natural and formal, 3 = understandable but awkward, 1 = hard to read |
| terminology_ok_YN | Official terms (Aadhaar, certificates, Post-Matric, SC/ST/OBC, scheme names) are correct: Y or N |
| numbers_ok_YN | Every figure, amount and date matches the English exactly: Y or N |
| accept_YN | Fit to show to applicants beside the English: Y or N |
| reviewer, comments | Your name or initials; any correction you would make |

Automatic columns: `auto_figures_check` (number guard), `auto_placeholders_check` (template
placeholders) and `glossary_terms_in_source` are computed by code and are not quality ratings.

After rating, run `python -m eval.translation_validation import <sheet> --reviewer "<name>"`
to record decisions on cached machine translations, and
`python -m eval.translation_validation summary` to report the ratings.
""", encoding="utf-8")


# ------------------------------------------------------------------------------------ import
def _yn(v: str) -> bool | None:
    v = (v or "").strip().upper()
    return True if v in ("Y", "YES") else False if v in ("N", "NO") else None


def import_sheet(path: Path, reviewer: str) -> None:
    updated = Counter()
    with path.open(encoding="utf-8-sig", newline="") as f, get_engine().begin() as conn:
        for r in csv.DictReader(f):
            if r["kind"] != "translation":
                continue
            accept, numbers = _yn(r["accept_YN"]), _yn(r["numbers_ok_YN"])
            if accept is None and numbers is not False:
                continue
            status = "rejected" if (accept is False or numbers is False) else "human_reviewed"
            tid = int(r["item_id"].split(":", 1)[1])
            conn.execute(text(f"UPDATE {SCHEMA}.translations SET quality_status = :q, reviewer = :w, "
                              f"reviewed_at = now() WHERE translation_id = :i"),
                         {"q": status, "w": (r["reviewer"] or reviewer)[:100], "i": tid})
            updated[status] += 1
    print(f"{path.name}: {dict(updated) or 'no decisions found'} (locale strings are fixed in the locale files).")


# ----------------------------------------------------------------------------------- summary
def summary(out_dir: Path) -> None:
    sheets = sorted(out_dir.glob("translation_validation_*.csv"))
    if not sheets:
        print("No sheets found. Run `export` first. Translation quality: not yet measured.")
        return
    for p in sheets:
        by_kind: dict[str, dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
        total = Counter()
        with p.open(encoding="utf-8-sig", newline="") as f:
            for r in csv.DictReader(f):
                total[r["kind"]] += 1
                for col in ("adequacy_1to5", "fluency_1to5"):
                    try:
                        by_kind[r["kind"]][col].append(float(r[col]))
                    except ValueError:
                        pass
                for col in ("terminology_ok_YN", "numbers_ok_YN", "accept_YN"):
                    yn = _yn(r[col])
                    if yn is not None:
                        by_kind[r["kind"]][col].append(1.0 if yn else 0.0)
        print(f"\n{p.name}")
        for kind, n in sorted(total.items()):
            cols = by_kind.get(kind, {})
            rated = len(cols.get("adequacy_1to5", []))
            if not any(cols.values()):
                print(f"  {kind:15s} {n:5d} rows — not yet measured (no human ratings)")
                continue
            parts = []
            for col, vals in cols.items():
                if vals:
                    m = statistics.mean(vals)
                    parts.append(f"{col}={m:.2f} (n={len(vals)})" if col.endswith("5") else
                                 f"{col}={100 * m:.0f}% yes (n={len(vals)})")
            print(f"  {kind:15s} {n:5d} rows, {rated} rated — " + ", ".join(parts))


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("export")
    e.add_argument("--langs", nargs="+", default=list(LANGS), choices=LANGS)
    e.add_argument("--sample-sections", type=int, default=40)
    e.add_argument("--translate", action="store_true", help="translate a sample of sections first")
    e.add_argument("--seed", type=int, default=11)
    e.add_argument("--out", type=Path, default=OUT_DIR)
    i = sub.add_parser("import")
    i.add_argument("sheet", type=Path)
    i.add_argument("--reviewer", default="")
    s = sub.add_parser("summary")
    s.add_argument("--out", type=Path, default=OUT_DIR)
    a = ap.parse_args(argv)
    if a.cmd == "export":
        export(a.langs, a.sample_sections, a.translate, a.seed, a.out)
    elif a.cmd == "import":
        import_sheet(a.sheet, a.reviewer)
    else:
        summary(a.out)


if __name__ == "__main__":
    main()
