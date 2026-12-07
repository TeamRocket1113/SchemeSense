"""Attribute vocabulary shared by the eligibility engine and the API.

Values mirror SchemeSense_app_data/DATA_DICTIONARY.md and reference/engine.py.
Constants used by the engine (EDU_RANK, UNIT_TO_HECTARE) must stay identical to the reference.
"""

from types import MappingProxyType
from typing import Literal

# Ordinal education scale (reference EDU_RANK).
EDU_RANK: MappingProxyType[str, int] = MappingProxyType({
    "class_1": 1, "class_2": 2, "class_3": 3, "class_4": 4, "class_5": 5, "class_6": 6,
    "class_7": 7, "class_8": 8, "class_9": 9, "class_10": 10, "class_11": 11, "class_12": 12,
    "diploma_or_iti": 13, "undergraduate": 14, "postgraduate": 15, "mphil": 16, "phd": 17,
    "postdoctoral": 18,
})

# Only universally fixed land units; local units (bigha, guntha, ...) evaluate to UNKNOWN.
UNIT_TO_HECTARE: MappingProxyType[str, float] = MappingProxyType({"hectare": 1.0, "acre": 0.404686})

# Attributes a person cannot (or must not) change; what-if marks them as fixed.
FIXED_ATTRIBUTES: frozenset[str] = frozenset({
    "age", "gender", "social_category", "disability", "disability_percentage", "domicile", "state",
    "citizenship", "minority_community", "religion", "marital_status", "orphan_status",
})

STATES: tuple[str, ...] = (
    "Andaman and Nicobar Islands", "Andhra Pradesh", "Arunachal Pradesh", "Assam", "Bihar",
    "Chandigarh", "Chhattisgarh", "Dadra & Nagar Haveli and Daman & Diu", "Delhi", "Goa", "Gujarat",
    "Haryana", "Himachal Pradesh", "Jammu and Kashmir", "Jharkhand", "Karnataka", "Kerala", "Ladakh",
    "Lakshadweep", "Madhya Pradesh", "Maharashtra", "Manipur", "Meghalaya", "Mizoram", "Nagaland",
    "Odisha", "Puducherry", "Punjab", "Rajasthan", "Sikkim", "Tamil Nadu", "Telangana", "Tripura",
    "Uttar Pradesh", "Uttarakhand", "West Bengal",
)

ApplicantType = Literal["individual", "business", "organisation", "institution", "group", "government", "community"]
Gender = Literal["female", "male", "transgender"]
SocialCategory = Literal["SC", "ST", "OBC", "BC", "DNT", "GENERAL", "EWS", "EBC", "MBC", "SEBC"]
MaritalStatus = Literal["widowed", "unmarried", "deserted_or_separated", "married", "divorced"]
RuralUrban = Literal["rural", "urban"]
Religion = Literal["BUDDHIST", "MUSLIM", "CHRISTIAN", "SIKH", "JAIN", "PARSI", "ZOROASTRIAN", "HINDU", "OTHER"]
InstitutionType = Literal[
    "recognised", "government", "government_aided", "aicte_approved", "ugc_recognised", "private",
    "nmc_or_medical_council_recognised",
]
FarmerCategory = Literal["marginal", "small"]
Occupation = Literal[
    "advocate", "agricultural_labourer", "artisan", "artist", "auto_or_taxi_driver", "beedi_worker",
    "construction_worker", "dairy_or_livestock_farmer", "domestic_worker", "entrepreneur",
    "ex_serviceman", "farmer", "fisher", "health_worker", "journalist", "migrant_worker", "mine_worker",
    "research_scholar", "safai_karamchari", "sportsperson", "street_vendor", "teacher",
    "unorganised_worker", "weaver",
]
Registration = Literal[
    "construction_workers_welfare_board", "cooperative_society", "employment_exchange",
    "labour_welfare_board", "udyam_msme",
]
ExistingBenefit = Literal["other_similar_scheme_benefit", "other_scholarship", "other_pension"]
EmploymentStatus = Literal["unemployed", "employed", "self_employed"]

# ---------------------------------------------------------------- display labels (English)
# Used by the deterministic explanation formatter. Translations come later from locale files;
# rules and numbers are never translated.

# List-valued profile attributes: [] means "none", a missing value means unknown.
LIST_ATTRIBUTES: frozenset[str] = frozenset({
    "occupation", "registration_status", "existing_benefits", "employment_status",
})

ATTRIBUTE_LABELS: MappingProxyType[str, str] = MappingProxyType({
    "age": "Age",
    "family_member_age": "Family member's age",
    "annual_family_income": "Annual family income",
    "annual_income": "Annual income (own)",
    "monthly_family_income": "Monthly family income",
    "monthly_income": "Monthly income (own)",
    "marks_percentage": "Marks percentage",
    "cgpa": "CGPA",
    "disability_percentage": "Disability percentage",
    "residence_duration_years": "Years of residence",
    "land_holding_area": "Land holding",
    "student_status": "Currently a student",
    "disability": "Person with disability",
    "bpl_status": "Below poverty line (BPL)",
    "owns_agricultural_land": "Owns agricultural land",
    "minority_community": "Belongs to a minority community",
    "government_employee": "Government employee",
    "receives_pension": "Receives a pension",
    "pregnant_or_lactating": "Pregnant or lactating",
    "family_member_disability": "Family member with disability",
    "income_tax_payer": "Income tax payer",
    "orphan_status": "Orphan",
    "family_member_government_employee": "Family member is a government employee",
    "family_income_tax_payer": "Family pays income tax",
    "senior_citizen": "Senior citizen",
    "state": "State of residence",
    "domicile": "Domicile",
    "gender": "Gender",
    "social_category": "Social category",
    "citizenship": "Citizenship",
    "rural_or_urban": "Area (rural or urban)",
    "marital_status": "Marital status",
    "religion": "Religion",
    "education_level": "Highest education completed",
    "current_course_level": "Current course level",
    "institution_type": "Type of institution",
    "farmer_category": "Farmer category",
    "occupation": "Occupation",
    "registration_status": "Registrations",
    "existing_benefits": "Benefits already received",
    "employment_status": "Employment status",
    # self-declaration attributes
    "other_special_conditions": "Other condition",
    "education_level_or_course": "Education or course",
    "agricultural_conditions": "Agricultural condition",
    "family_composition": "Family composition",
    "family_member_occupation": "Family member's occupation",
    "family_member_residence": "Family member's residence",
    "district_or_local_area": "District or local area",
})

# Enum values whose display differs from a plain "snake_case -> Sentence case" rendering.
VALUE_LABELS: MappingProxyType[str, str] = MappingProxyType({
    "GENERAL": "General",
    "BUDDHIST": "Buddhist", "MUSLIM": "Muslim", "CHRISTIAN": "Christian", "SIKH": "Sikh",
    "JAIN": "Jain", "PARSI": "Parsi", "ZOROASTRIAN": "Zoroastrian", "HINDU": "Hindu", "OTHER": "Other",
    "diploma_or_iti": "Diploma or ITI", "phd": "PhD", "mphil": "MPhil",
    "aicte_approved": "AICTE-approved", "ugc_recognised": "UGC-recognised",
    "nmc_or_medical_council_recognised": "NMC or medical council recognised",
    "udyam_msme": "Udyam (MSME) registration",
    "ex_serviceman": "Ex-serviceman",
    "deserted_or_separated": "Deserted or separated",
    "other_scholarship": "another scholarship",
    "other_similar_scheme_benefit": "a benefit from another similar scheme",
    "other_pension": "another pension",
    "indian": "Indian",
    **{f"class_{i}": f"Class {i}" for i in range(1, 13)},
})

# How a stored unit is shown after a number: (singular, plural). Unlisted units are shown as stored.
UNIT_LABELS: MappingProxyType[str, tuple[str, str]] = MappingProxyType({
    "years": ("year", "years"),
    "hectare": ("hectare", "hectares"),
    "acre": ("acre", "acres"),
})

# ---------------------------------------------------------------- structured profile fields
# One entry per structured profile attribute: how to ask for it. Used by the follow-up question,
# the what-if inputs and (later) the profile form. Allowed values come from the Literal types on
# Profile, so they cannot drift from what the API accepts.

InputType = Literal["number", "boolean", "enum", "enum_list"]

# (input_type, unit of the profile value or None, question text)
PROFILE_FIELDS: MappingProxyType[str, tuple[InputType, str | None, str]] = MappingProxyType({
    "age": ("number", "years", "How old are you (in years)?"),
    "family_member_age": ("number", "years", "How old is the family member the scheme is for (in years)?"),
    "annual_family_income": ("number", "INR", "What is your family's total annual income (in ₹)?"),
    "annual_income": ("number", "INR", "What is your own annual income (in ₹)?"),
    "monthly_family_income": ("number", "INR", "What is your family's total monthly income (in ₹)?"),
    "monthly_income": ("number", "INR", "What is your own monthly income (in ₹)?"),
    "marks_percentage": ("number", "percent", "What percentage of marks did you get in your last qualifying exam?"),
    "cgpa": ("number", "points_out_of_10", "What is your CGPA (out of 10)?"),
    "disability_percentage": ("number", "percent", "What is your disability percentage, as on your certificate?"),
    "residence_duration_years": ("number", "years", "For how many years have you lived in your state?"),
    "land_holding_area": ("number", "hectare", "How much agricultural land do you hold (in hectares)?"),
    "student_status": ("boolean", None, "Are you currently a student?"),
    "disability": ("boolean", None, "Are you a person with a disability?"),
    "bpl_status": ("boolean", None, "Does your family hold a below poverty line (BPL) card?"),
    "owns_agricultural_land": ("boolean", None, "Do you own agricultural land?"),
    "minority_community": ("boolean", None, "Do you belong to a notified minority community?"),
    "government_employee": ("boolean", None, "Are you a government employee?"),
    "receives_pension": ("boolean", None, "Do you receive a pension?"),
    "pregnant_or_lactating": ("boolean", None, "Are you pregnant or breastfeeding?"),
    "family_member_disability": ("boolean", None, "Does a member of your family have a disability?"),
    "income_tax_payer": ("boolean", None, "Do you pay income tax?"),
    "orphan_status": ("boolean", None, "Have you lost both parents (orphan)?"),
    "family_member_government_employee": ("boolean", None, "Is any member of your family a government employee?"),
    "family_income_tax_payer": ("boolean", None, "Does any member of your family pay income tax?"),
    "senior_citizen": ("boolean", None, "Are you a senior citizen?"),
    "state": ("enum", None, "Which state or union territory do you live in?"),
    "domicile": ("enum", None, "Which state or union territory is your domicile?"),
    "gender": ("enum", None, "What is your gender?"),
    "social_category": ("enum", None, "Which social category do you belong to?"),
    "citizenship": ("enum", None, "What is your citizenship?"),
    "rural_or_urban": ("enum", None, "Do you live in a rural or an urban area?"),
    "marital_status": ("enum", None, "What is your marital status?"),
    "religion": ("enum", None, "What is your religion?"),
    "education_level": ("enum", None, "What is the highest level of education you have completed?"),
    "current_course_level": ("enum", None, "What level of course are you studying in now?"),
    "institution_type": ("enum", None, "What type of institution do you study in?"),
    "farmer_category": ("enum", None, "Which farmer category are you in?"),
    "occupation": ("enum_list", None, "What is your occupation? Select all that apply, or none."),
    "registration_status": ("enum_list", None, "Which of these registrations do you hold? Select all that apply, or none."),
    "existing_benefits": ("enum_list", None, "Are you already receiving any of these? Select all that apply, or none."),
    "employment_status": ("enum_list", None, "What is your employment status? Select all that apply."),
})

# Expected answering effort per input type: one tap (boolean, single choice) < multi-select < typed number.
# Used to break ties between equally useful follow-up questions.
INPUT_COST: MappingProxyType[str, int] = MappingProxyType({"boolean": 1, "enum": 1, "enum_list": 2, "number": 3})
