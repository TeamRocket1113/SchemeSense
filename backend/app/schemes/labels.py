"""Display labels for document types, source types and verification levels.

Labels only: every value they describe comes from the database. These English strings are the
source; Hindi and Tamil come from app/i18n/locales (`doc.*`, `source_type.*`, `verification.*`).
"""

from __future__ import annotations

DOCUMENT_LABELS: dict[str, str] = {
    "aadhaar_card": "Aadhaar card",
    "address_proof": "Address proof",
    "admission_or_bonafide_certificate": "Admission or bonafide certificate",
    "affidavit_or_self_declaration": "Affidavit or self-declaration",
    "application_form": "Application form",
    "bank_account_details": "Bank account details",
    "birth_or_age_proof": "Birth certificate or age proof",
    "bpl_proof": "BPL proof",
    "business_registration": "Business registration",
    "caste_certificate": "Caste / community certificate",
    "death_certificate": "Death certificate",
    "disability_certificate": "Disability certificate",
    "domicile_certificate": "Domicile certificate",
    "driving_licence": "Driving licence",
    "educational_marksheet_or_certificate": "Educational marksheet or certificate",
    "employment_or_service_certificate": "Employment or service certificate",
    "identity_proof": "Identity proof",
    "income_certificate": "Income certificate",
    "land_records": "Land records",
    "marriage_certificate": "Marriage certificate",
    "medical_document": "Medical document",
    "narrative_text_not_a_document": "Other information",
    "other_as_required_by_authority": "Other documents as required by the authority",
    "pan_card": "PAN card",
    "passport": "Passport",
    "passport_size_photograph": "Passport-size photograph",
    "project_report_or_quotation": "Project report or quotation",
    "ration_card": "Ration card",
    "scheme_specific_document": "Scheme-specific document",
    "voter_id": "Voter ID",
    "welfare_board_registration": "Welfare board registration",
}

SPECIFIC_PREFIX = "specific:"

SOURCE_TYPE_LABELS: dict[str, str] = {
    "application_portal": "Application portal",
    "application_form": "Application form",
    "guidelines": "Guidelines",
    "official_website": "Official website",
    "scheme_details": "Scheme details",
    "faq": "FAQ",
    "contact": "Contact",
    "grievance": "Grievance",
    "user_manual": "User manual",
    "citizen_charter": "Citizen charter",
    "news_or_press": "News or press",
    "other": "Other link",
    "unlabelled": "Link",
}

VERIFICATION_BADGES: dict[str, tuple[str, str]] = {
    "VERIFIED": ("Verified", "Eligibility rules were checked by hand against the official source."),
    "REVIEWED": ("Reviewed", "Eligibility rules were reviewed but not fully verified against the official source."),
    "UNVERIFIED": ("Unverified", "Eligibility rules were extracted automatically and have not been checked by hand. "
                                 "Confirm details on the official page."),
}


def _humanise(slug: str) -> str:
    s = slug.replace("_", " ").replace("-", " ").strip()
    return s[:1].upper() + s[1:] if s else slug


def document_label(key: str) -> str:
    """Label for a checklist_key or normalized_document_type, in the request's language.

    Scheme-specific documents (`specific:<slug>`) are named by the scheme's own English wording;
    they are not in the catalogs, so they are never translated loosely.
    """
    from app.i18n.catalog import t_opt
    if key.startswith(SPECIFIC_PREFIX):
        return _humanise(key[len(SPECIFIC_PREFIX):])
    return t_opt(f"doc.{key}", DOCUMENT_LABELS.get(key, _humanise(key)))


def source_type_label(source_type: str) -> str:
    from app.i18n.catalog import t_opt
    return t_opt(f"source_type.{source_type}", SOURCE_TYPE_LABELS.get(source_type, _humanise(source_type)))


def verification_badge(status: str) -> dict[str, str]:
    from app.i18n.catalog import t_opt
    label, note = VERIFICATION_BADGES.get(status, (status.title(), ""))
    return {"status": status, "label": t_opt(f"verification.{status}.label", label),
            "note": t_opt(f"verification.{status}.note", note)}
