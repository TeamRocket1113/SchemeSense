"""Fixed scenario profiles (CLAUDE.md section 4). Shared by parity and later scenario tests."""

from app.eligibility import Profile

TN_STUDENT = Profile(  # scenario 1
    age=21, gender="female", state="Tamil Nadu", domicile="Tamil Nadu", citizenship="indian",
    social_category="OBC", annual_family_income=180000, student_status=True, education_level="class_12",
    current_course_level="undergraduate", institution_type="government", marks_percentage=82,
    occupation=[], existing_benefits=[], disability=False, marital_status="unmarried", rural_or_urban="rural",
)
TN_STUDENT_HIGH_INCOME = TN_STUDENT.model_copy(update={"annual_family_income": 1_200_000})  # scenario 2
TN_STUDENT_NO_INCOME = TN_STUDENT.model_copy(update={"annual_family_income": None})          # scenario 3

# Scenario 11 household members (merged with shared attributes by hand here).
_HOUSEHOLD_SHARED = dict(state="Uttar Pradesh", domicile="Uttar Pradesh", annual_family_income=96000,
                         bpl_status=True, rural_or_urban="rural", social_category="SC", citizenship="indian")
HH_STUDENT = Profile(**_HOUSEHOLD_SHARED, age=19, gender="male", student_status=True, education_level="class_12",
                     current_course_level="undergraduate", occupation=[], existing_benefits=[])
HH_FARMER = Profile(**_HOUSEHOLD_SHARED, age=46, gender="female", occupation=["farmer"], owns_agricultural_land=True,
                    land_holding_area=0.8, farmer_category="marginal", marital_status="married", student_status=False)
HH_GRANDPARENT = Profile(**_HOUSEHOLD_SHARED, age=65, gender="male", senior_citizen=True, marital_status="widowed",
                         occupation=[], receives_pension=False, student_status=False)

# Scenario 14 life-event pre-fills.
STARTING_COLLEGE = Profile(state="Kerala", student_status=True, current_course_level="undergraduate")
EXPECTING_BABY = Profile(state="Bihar", gender="female", pregnant_or_lactating=True)
STARTING_BUSINESS = Profile(state="Gujarat", applicant_type="business")
FARMING = Profile(state="Maharashtra", occupation=["farmer"])
LOST_JOB = Profile(state="Karnataka", employment_status=["unemployed"])
PERSON_WITH_DISABILITY = Profile(state="Delhi", disability=True, disability_percentage=45)
WIDOW = Profile(state="Rajasthan", gender="female", marital_status="widowed", age=52, annual_family_income=60000)

EMPTY = Profile()
NO_STATE_STUDENT = TN_STUDENT.model_copy(update={"state": None, "domicile": None})
INDIVIDUAL_WITH_NON_INDIVIDUAL = TN_STUDENT.model_copy(update={"include_non_individual": True})

SCENARIO_PROFILES: dict[str, Profile] = {
    "tn_student": TN_STUDENT,
    "tn_student_high_income": TN_STUDENT_HIGH_INCOME,
    "tn_student_no_income": TN_STUDENT_NO_INCOME,
    "household_student": HH_STUDENT,
    "household_farmer": HH_FARMER,
    "household_grandparent": HH_GRANDPARENT,
    "starting_college": STARTING_COLLEGE,
    "expecting_baby": EXPECTING_BABY,
    "starting_business": STARTING_BUSINESS,
    "farming": FARMING,
    "lost_job": LOST_JOB,
    "person_with_disability": PERSON_WITH_DISABILITY,
    "widow": WIDOW,
    "empty": EMPTY,
    "no_state_student": NO_STATE_STUDENT,
    "include_non_individual": INDIVIDUAL_WITH_NON_INDIVIDUAL,
}

# Raw dicts that bypass Profile validation, to exercise the engine's defensive paths
# (type mismatch, off-scale ordinal, list for a scalar) against the reference.
RAW_EDGE_PROFILES: dict[str, dict] = {
    "age_not_a_number": {"state": "Kerala", "age": "abc", "annual_family_income": "1,00,000"},
    "numeric_strings": {"state": "Kerala", "age": "25", "marks_percentage": "75.5"},
    "education_off_scale": {"state": "Tamil Nadu", "education_level": "bachelor", "current_course_level": "grade_x"},
    "list_for_scalar": {"state": "Bihar", "social_category": ["SC", "OBC"], "gender": ["female"]},
    "scalar_for_list": {"state": "Bihar", "occupation": "farmer", "existing_benefits": "other_scholarship"},
    "income_as_list": {"state": "Punjab", "annual_family_income": [100000]},
    "bool_as_number": {"state": "Goa", "student_status": 1, "disability": 0},
    "state_without_own_schemes": {"state": "Ladakh", "age": 30},
    "unknown_state": {"state": "Atlantis", "age": 30},
    "government_applicant": {"applicant_type": "government", "state": "Assam"},
    "institution_applicant": {"applicant_type": "institution"},
}
