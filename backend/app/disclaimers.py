"""Disclaimer texts (CLAUDE.md section 8). Single source for API responses, so the UI never drifts.

The constants are the English source; `get(name)` returns the request's language (Hindi and Tamil
wording in app/i18n/locales, checked against the frontend locale files by tests).
"""

RESULTS = ("Results are guidance, not a decision. Final eligibility is decided by the issuing authority. "
           "This is not legal advice.")
DATA = ("Scheme information comes from a public dataset snapshot and may be outdated or incomplete. "
        "Eligibility rules were extracted automatically and are unverified unless marked Verified. "
        "Always confirm details on the official scheme page before applying.")
WHAT_IF = ("What-if results are informational only. They show how the scheme rules work and are not advice "
           "to change or misstate any fact about yourself.")
PRIVACY = ("Your details stay in this browser session. SchemeSense does not ask for Aadhaar or upload any "
           "documents.")

HOUSEHOLD = ("Each member is checked separately; schemes may have additional family-level rules not captured "
             "here.")

BENEFIT_ESTIMATE = ("Amounts are estimates based on figures stated in the scheme text; actual amounts may "
                    "differ.")

SCHOLARSHIP_COMBINATION = ("SchemeSense does not decide whether scholarships can be held together. It shows the "
                           "clauses found in the scheme text; confirm on the official page.")

CHAT = ("Answers are generated from scheme text and cite their sources. If something isn't in the source, "
        "SchemeSense will say so.")

# Rule 10: the exact reply when the answer is not in the retrieved scheme text.
NOT_IN_SOURCE = "This information is not available in the source."

DEADLINE_NOTE = "Check the official page for dates"


def get(name: str) -> str:
    """A disclaimer in the request's language (English constants above are the source)."""
    from app.i18n.catalog import t
    return t(f"disclaimer.{name}")


def for_results() -> dict[str, str]:
    return {"results": get("results"), "data": get("data")}
