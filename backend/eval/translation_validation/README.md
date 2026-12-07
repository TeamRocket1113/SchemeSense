# Translation validation sheets

Generated 2026-11-19 by `python -m eval.translation_validation export`.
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
