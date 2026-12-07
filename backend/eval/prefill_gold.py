"""Create the gold templates and pre-fill the condition labelling sheet.

    python -m eval.prefill_gold [--top 60]
    python -m eval.prefill_gold --add-profile-schemes

- gold_profiles.csv, gold_questions.csv, gold_checklists.csv: header only (created if missing).
- gold_condition_labels.csv: every extracted condition (structured and self-declaration) of the
  top N individual scholarship schemes, with the gold columns empty for a person to fill in.

"Top" = most structured conditions first (the schemes where a labelling error matters most), then
most conditions overall, then scheme_id; the order is deterministic. Scholarships are the same set
as the scholarship combination check (category Education & Learning, or scholarship / fellowship /
freeship / stipend in the name or tags), limited to schemes evaluated for individual profiles.

The script never overwrites labels: it refuses if gold_condition_labels.csv already has any gold
column filled in.

--add-profile-schemes appends, with empty gold columns, every extracted condition of the schemes
named in gold_profiles.csv that the sheet does not list yet. Existing rows (and their labels) are
kept unchanged. Labelling them lets eval.metrics report engine accuracy on verified rules
(REPORT.md section 2b).
"""

from __future__ import annotations

import argparse
import csv
import json

from sqlalchemy import text

from eval.common import (
    CHECKLIST_COLUMNS, CONDITION_LABEL_COLUMNS, GOLD_DIR, PROFILE_COLUMNS, QUESTION_COLUMNS, read_csv, write_csv,
)

GOLD_FIELDS = ("gold_is_correct_yes_no", "gold_attribute", "gold_operator", "gold_value", "missing_condition_text",
               "reviewer", "notes")


def top_scholarships(conn, n: int) -> list[str]:
    from app.db import get_engine
    from app.scholarships.index import load_index

    ids = sorted(load_index(get_engine()).scholarship_ids)
    rows = conn.execute(text(
        "SELECT scheme_id FROM schemesense.schemes WHERE scheme_id = ANY(:ids) AND evaluate_for_individual_profile "
        "ORDER BY coalesce(eligibility_structured_count, 0) DESC, coalesce(eligibility_condition_count, 0) DESC, "
        "scheme_id LIMIT :n"), {"ids": ids, "n": n}).all()
    return [r[0] for r in rows]


def _condition_rows(conn, ids: list[str]) -> list[dict]:
    rows = conn.execute(text(
        "SELECT condition_id, scheme_id, attribute, operator, comparison_value, logical_group_id, evaluation_mode, "
        "original_source_sentence FROM schemesense.scheme_conditions WHERE scheme_id = ANY(:ids)"),
        {"ids": ids}).mappings().all()
    order = {sid: i for i, sid in enumerate(ids)}
    return sorted(({**r, "comparison_value": "" if r["comparison_value"] is None
                    else json.dumps(r["comparison_value"], ensure_ascii=False)} for r in rows),
                  key=lambda r: (order[r["scheme_id"]], r["condition_id"]))


def add_profile_schemes() -> int:
    """Append the conditions of gold-profile schemes not yet in the labelling sheet (append only)."""
    from app.db import get_engine

    labels = GOLD_DIR / "gold_condition_labels.csv"
    existing = read_csv(labels) if labels.is_file() else []
    have = {r["scheme_id"] for r in existing}
    wanted = list(dict.fromkeys(r["scheme_id"] for r in read_csv(GOLD_DIR / "gold_profiles.csv")
                                if r.get("scheme_id")))
    missing = [s for s in wanted if s not in have]
    if not missing:
        print(f"kept   {labels.name}: every gold-profile scheme is already listed.")
        return 0
    with get_engine().connect() as conn:
        new = _condition_rows(conn, missing)
    if not labels.is_file():
        write_csv(labels, CONDITION_LABEL_COLUMNS, [])
    # Append to the file as it is: existing rows are never re-read and re-written.
    raw = labels.read_bytes()
    with labels.open("a", encoding="utf-8", newline="") as f:
        if raw and not raw.endswith(b"\n"):
            f.write("\r\n")
        w = csv.DictWriter(f, fieldnames=CONDITION_LABEL_COLUMNS, extrasaction="ignore")
        for r in new:
            w.writerow({k: "" if r.get(k) is None else r.get(k) for k in CONDITION_LABEL_COLUMNS})
    print(f"added  {len(new)} conditions from {len(missing)} gold-profile schemes to {labels.name} "
          f"({len(existing)} existing rows kept unchanged; gold columns of the new rows empty).")
    return 0


def main(argv: list[str] | None = None) -> int:
    from app.db import get_engine

    ap = argparse.ArgumentParser()
    ap.add_argument("--top", type=int, default=60)
    ap.add_argument("--add-profile-schemes", action="store_true",
                    help="append the conditions of gold_profiles.csv schemes missing from the labelling sheet")
    args = ap.parse_args(argv)
    GOLD_DIR.mkdir(parents=True, exist_ok=True)
    if args.add_profile_schemes:
        return add_profile_schemes()

    for name, cols in (("gold_profiles.csv", PROFILE_COLUMNS), ("gold_questions.csv", QUESTION_COLUMNS),
                       ("gold_checklists.csv", CHECKLIST_COLUMNS)):
        p = GOLD_DIR / name
        if p.exists():
            print(f"kept   {p.name} (already exists)")
        else:
            write_csv(p, cols, [])
            print(f"wrote  {p.name} (header only)")

    labels = GOLD_DIR / "gold_condition_labels.csv"
    existing = read_csv(labels)
    filled = [r for r in existing if any(r.get(k) for k in GOLD_FIELDS)]
    if filled:
        print(f"kept   {labels.name}: {len(filled)} row(s) already carry labels; not overwritten.")
        return 0

    with get_engine().connect() as conn:
        ids = top_scholarships(conn, args.top)
        out = _condition_rows(conn, ids)
    write_csv(labels, CONDITION_LABEL_COLUMNS, out)
    print(f"wrote  {labels.name}: {len(out)} conditions from {len(ids)} individual scholarship schemes "
          f"(gold columns empty).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
