# Gold profile edits (2026-11-20)

Originals: `gold_profiles.csv` in this folder. Rules: values only from facts already in the same row; labels change only when the quoted official text says so; reviewer stays DRAFT-unverified.

## P01 (670e3fe4eb7b25fc85ce15c6)
- occupation ["student"] -> none: student is not an occupation value; being a student is student_status=true
- area_type='rural' -> rural_or_urban='rural' (same meaning; data-dictionary attribute rural_or_urban)
- school_type='government' -> institution_type=['government']

## P02 (670e3fe4eb7b25fc85ce15c6)
- occupation ["student"] -> none: student is not an occupation value; being a student is student_status=true
- area_type='rural' -> rural_or_urban='rural' (same meaning; data-dictionary attribute rural_or_urban)
- school_type='government' -> institution_type=['government']

## P03 (670e3fe4eb7b25fc85ce15c6)
- occupation ["student"] -> none: student is not an occupation value; being a student is student_status=true
- area_type='rural' -> rural_or_urban='rural' (same meaning; data-dictionary attribute rural_or_urban)
- school_type='government' -> institution_type=['government']

## P04 (670e3fe4eb7b25fc85ce15c6)
- occupation ["student"] -> none: student is not an occupation value; being a student is student_status=true
- area_type='urban' -> rural_or_urban='urban' (same meaning; data-dictionary attribute rural_or_urban)
- school_type='government' -> institution_type=['government']
- expected_failed_conditions: 'district|area_type' -> 'district|rural_or_urban' (area_type renamed to rural_or_urban)

## P05 (670e3fe4eb7b25fc85ce15c6)
- occupation ["student"] -> none: student is not an occupation value; being a student is student_status=true
- area_type='rural' -> rural_or_urban='rural' (same meaning; data-dictionary attribute rural_or_urban)
- school_type='government' -> institution_type=['government']

## P06 (670e3fe4eb7b25fc85ce15c6)
- occupation ["student"] -> none: student is not an occupation value; being a student is student_status=true
- area_type='rural' -> rural_or_urban='rural' (same meaning; data-dictionary attribute rural_or_urban)
- school_type='government' -> institution_type=['government']

## P07 (670e3fe4eb7b25fc85ce15c6)
- occupation ["student"] -> none: student is not an occupation value; being a student is student_status=true
- area_type='rural' -> rural_or_urban='rural' (same meaning; data-dictionary attribute rural_or_urban)
- school_type='government' -> institution_type=['government']

## P08 (6295cbb572acc0e5ffb2cfde)
- occupation ["student"] -> none: student is not an occupation value; being a student is student_status=true
- receiving_other_scholarship=False -> existing_benefits=[] (ASSUMPTION to confirm: the list also states no other_similar_scheme_benefit / other_pension)
- declaration 6295cbb572acc0e5ffb2cfde-c005 = True: income-limit sentence (<= 2.5 lakh); family income 200000.0

## P09 (6295cbb572acc0e5ffb2cfde)
- occupation ["student"] -> none: student is not an occupation value; being a student is student_status=true
- receiving_other_scholarship=False -> existing_benefits=[] (ASSUMPTION to confirm: the list also states no other_similar_scheme_benefit / other_pension)
- declaration 6295cbb572acc0e5ffb2cfde-c005 = True: income-limit sentence (<= 2.5 lakh); family income 200000.0

## P10 (6295cbb572acc0e5ffb2cfde)
- occupation ["student"] -> none: student is not an occupation value; being a student is student_status=true
- receiving_other_scholarship=False -> existing_benefits=[] (ASSUMPTION to confirm: the list also states no other_similar_scheme_benefit / other_pension)
- declaration 6295cbb572acc0e5ffb2cfde-c005 = False: income-limit sentence (<= 2.5 lakh); family income 300000.0

## P11 (6295cbb572acc0e5ffb2cfde)
- occupation ["student"] -> none: student is not an occupation value; being a student is student_status=true
- receiving_other_scholarship=True -> existing_benefits=['other_scholarship'] (ASSUMPTION to confirm: the list also states no other_similar_scheme_benefit / other_pension)
- declaration 6295cbb572acc0e5ffb2cfde-c005 = True: income-limit sentence (<= 2.5 lakh); family income 200000.0
- expected_failed_conditions: 'receiving_other_scholarship' -> 'existing_benefits' (receiving_other_scholarship renamed to existing_benefits)

## P12 (6295cbb572acc0e5ffb2cfde)
- occupation ["student"] -> none: student is not an occupation value; being a student is student_status=true
- expected_unknown_conditions: 'annual_family_income|receiving_other_scholarship' -> 'annual_family_income|existing_benefits' (receiving_other_scholarship renamed to existing_benefits)

## P13 (65530ade5838968fc38bd692)
- occupation ["student"] -> none: student is not an occupation value; being a student is student_status=true

## P14 (65530ade5838968fc38bd692)
- occupation ["student"] -> none: student is not an occupation value; being a student is student_status=true

## P15 (65530ade5838968fc38bd692)
- occupation ["student"] -> none: student is not an occupation value; being a student is student_status=true
- expected_failed_conditions: 'education_level|first_pg_degree' -> 'education_level' (first_pg_degree=false restates education_level=postgraduate (already completed a PG degree))

## P16 (65530ade5838968fc38bd692)
- occupation ["student"] -> none: student is not an occupation value; being a student is student_status=true

## P17 (652bf86d4c46bfe12b1f86c2)
- occupation ["student"] -> none: student is not an occupation value; being a student is student_status=true
- declaration 652bf86d4c46bfe12b1f86c2-c003 = True: GATE/GPAT-qualified M.E/M.Tech admission sentence; gate_or_gpat_qualified=True, course=M.Tech

## P18 (652bf86d4c46bfe12b1f86c2)
- occupation ["student"] -> none: student is not an occupation value; being a student is student_status=true
- declaration 652bf86d4c46bfe12b1f86c2-c003 = False: GATE/GPAT-qualified M.E/M.Tech admission sentence; gate_or_gpat_qualified=False, course=M.Tech
- expected_failed_conditions: 'gate_or_gpat_qualified' -> '652bf86d4c46bfe12b1f86c2-c003' (the GATE/GPAT requirement is captured only by declaration c003)

## P19 (652bf86d4c46bfe12b1f86c2)
- occupation ["student"] -> none: student is not an occupation value; being a student is student_status=true
- expected_unknown_conditions: 'gate_or_gpat_qualified' -> '652bf86d4c46bfe12b1f86c2-c003' (the GATE/GPAT requirement is captured only by declaration c003)

## P20 (62ef5620cc6c45ab9b2ec7d5)
- occupation ["student"] -> none: student is not an occupation value; being a student is student_status=true
- aicte_approved_institution=True -> institution_type=['aicte_approved'] (institution_type vocabulary value aicte_approved)
- declaration 62ef5620cc6c45ab9b2ec7d5-c003 = True: first-year degree at an AICTE-approved institution; year_of_study=1, aicte=True
- declaration 62ef5620cc6c45ab9b2ec7d5-c007 = True: income-limit sentence (<= 8 lakh); family income 500000.0

## P21 (62ef5620cc6c45ab9b2ec7d5)
- occupation ["student"] -> none: student is not an occupation value; being a student is student_status=true
- aicte_approved_institution=True -> institution_type=['aicte_approved'] (institution_type vocabulary value aicte_approved)
- declaration 62ef5620cc6c45ab9b2ec7d5-c003 = True: first-year degree at an AICTE-approved institution; year_of_study=1, aicte=True
- declaration 62ef5620cc6c45ab9b2ec7d5-c007 = True: income-limit sentence (<= 8 lakh); family income 500000.0

## P22 (62ef5620cc6c45ab9b2ec7d5)
- occupation ["student"] -> none: student is not an occupation value; being a student is student_status=true
- aicte_approved_institution=True -> institution_type=['aicte_approved'] (institution_type vocabulary value aicte_approved)
- declaration 62ef5620cc6c45ab9b2ec7d5-c003 = True: first-year degree at an AICTE-approved institution; year_of_study=1, aicte=True
- declaration 62ef5620cc6c45ab9b2ec7d5-c007 = False: income-limit sentence (<= 8 lakh); family income 900000.0

## P23 (62ef5620cc6c45ab9b2ec7d5)
- occupation ["student"] -> none: student is not an occupation value; being a student is student_status=true
- aicte_approved_institution=True -> institution_type=['aicte_approved'] (institution_type vocabulary value aicte_approved)
- declaration 62ef5620cc6c45ab9b2ec7d5-c003 = True: first-year degree at an AICTE-approved institution; year_of_study=1, aicte=True
- declaration 62ef5620cc6c45ab9b2ec7d5-c007 = True: income-limit sentence (<= 8 lakh); family income 500000.0

## P24 (629052870039428bff394905)
- occupation ["student"] -> none: student is not an occupation value; being a student is student_status=true
- declaration 629052870039428bff394905-c004 = True: first year, or second year through lateral entry; year_of_study=1, lateral_entry=False
- declaration 629052870039428bff394905-c006 = True: income-limit sentence (<= 8 lakh); family income 600000.0

## P25 (629052870039428bff394905)
- occupation ["student"] -> none: student is not an occupation value; being a student is student_status=true
- declaration 629052870039428bff394905-c004 = True: first year, or second year through lateral entry; year_of_study=1, lateral_entry=False
- declaration 629052870039428bff394905-c006 = True: income-limit sentence (<= 8 lakh); family income 600000.0

## P26 (629052870039428bff394905)
- occupation ["student"] -> none: student is not an occupation value; being a student is student_status=true
- declaration 629052870039428bff394905-c004 = False: first year, or second year through lateral entry; year_of_study=3, lateral_entry=False
- declaration 629052870039428bff394905-c006 = True: income-limit sentence (<= 8 lakh); family income 600000.0
- expected_failed_conditions: 'year_of_study' -> '629052870039428bff394905-c004' (the first-year requirement is captured only by declaration c004)

## P27 (628c9f092fdfa1c42123aed8)
- occupation ["student"] -> none: student is not an occupation value; being a student is student_status=true
- declaration 628c9f092fdfa1c42123aed8-c002 = True: full-time course in a notified institution; notified=True, study_mode=full_time
- declaration 628c9f092fdfa1c42123aed8-c007 = True: income-limit sentence (<= 6 lakh); family income 400000.0
- declaration 628c9f092fdfa1c42123aed8-c008 = True: must not be the third sibling availing; third_sibling_availing=False

## P28 (628c9f092fdfa1c42123aed8)
- occupation ["student"] -> none: student is not an occupation value; being a student is student_status=true
- declaration 628c9f092fdfa1c42123aed8-c002 = True: full-time course in a notified institution; notified=True, study_mode=full_time
- declaration 628c9f092fdfa1c42123aed8-c007 = False: income-limit sentence (<= 6 lakh); family income 700000.0
- declaration 628c9f092fdfa1c42123aed8-c008 = True: must not be the third sibling availing; third_sibling_availing=False

## P29 (66f688f07e9b228ef8ba4845)
- occupation ["student"] -> none: student is not an occupation value; being a student is student_status=true
- declaration 66f688f07e9b228ef8ba4845-c006 = True: highest Class X marks in a Govt/Corporation/Municipal/ADTW school; highest=True, school_type=adi_dravidar_tribal_welfare

## P30 (66f688f07e9b228ef8ba4845)
- occupation ["student"] -> none: student is not an occupation value; being a student is student_status=true
- declaration 66f688f07e9b228ef8ba4845-c006 = True: highest Class X marks in a Govt/Corporation/Municipal/ADTW school; highest=True, school_type=adi_dravidar_tribal_welfare

## P31 (66f688f07e9b228ef8ba4845)
- occupation ["student"] -> none: student is not an occupation value; being a student is student_status=true
- declaration 66f688f07e9b228ef8ba4845-c006 = True: highest Class X marks in a Govt/Corporation/Municipal/ADTW school; highest=True, school_type=adi_dravidar_tribal_welfare

## P32 (670e464aeb7b25fc85ce1f4f)
- occupation ["student"] -> none: student is not an occupation value; being a student is student_status=true
- declaration 670e464aeb7b25fc85ce1f4f-c005 = True: UG/PG in IIT/IIM/IIIT/NIT/Central University; institution=IIT

## P33 (670e464aeb7b25fc85ce1f4f)
- occupation ["student"] -> none: student is not an occupation value; being a student is student_status=true
- declaration 670e464aeb7b25fc85ce1f4f-c005 = True: UG/PG in IIT/IIM/IIIT/NIT/Central University; institution=IIT

## P34 (670e464aeb7b25fc85ce1f4f)
- occupation ["student"] -> none: student is not an occupation value; being a student is student_status=true
- declaration 670e464aeb7b25fc85ce1f4f-c005 = False: UG/PG in IIT/IIM/IIIT/NIT/Central University; institution=state_university
- expected_failed_conditions: 'institution_type' -> '670e464aeb7b25fc85ce1f4f-c005' (the IIT/IIM/... requirement is captured only by declaration c005)

## P35 (6628b82c9357b85fccfe17f5)
- occupation ["student"] -> none: student is not an occupation value; being a student is student_status=true
- school_recognized_by_government=True -> institution_type=['recognised'] (institution_type vocabulary value recognised)
- availing_similar_assistance=False -> existing_benefits=[] (ASSUMPTION to confirm: the list also states no other_scholarship / other_pension)

## P36 (6628b82c9357b85fccfe17f5)
- occupation ["student"] -> none: student is not an occupation value; being a student is student_status=true
- school_recognized_by_government=True -> institution_type=['recognised'] (institution_type vocabulary value recognised)
- availing_similar_assistance=False -> existing_benefits=[] (ASSUMPTION to confirm: the list also states no other_scholarship / other_pension)

## P37 (6628b82c9357b85fccfe17f5)
- occupation ["student"] -> none: student is not an occupation value; being a student is student_status=true
- school_recognized_by_government=True -> institution_type=['recognised'] (institution_type vocabulary value recognised)
- availing_similar_assistance=False -> existing_benefits=[] (ASSUMPTION to confirm: the list also states no other_scholarship / other_pension)

## P38 (64e6fd03d9731a73665f5544)
- occupation ["student"] -> none: student is not an occupation value; being a student is student_status=true
- ugc_recognized_institution=True -> institution_type=['ugc_recognised'] (institution_type vocabulary value ugc_recognised)
- declaration 64e6fd03d9731a73665f5544-c003 = True: PwD under the RPwD Act with >= 40%; percentage=45, certificate=True
- declaration 64e6fd03d9731a73665f5544-c007 = True: admission to M.Phil/Ph.D at a UGC-recognised institution; course=phd, ugc=True
- expected_status: ELIGIBLE -> CANNOT_TELL; expected_unknown_conditions -> 64e6fd03d9731a73665f5544-c008 (official text: "The applicant must have a good academic record." The profile does not state it, so the outcome cannot be decided; was ELIGIBLE. PLEASE CONFIRM)

## P39 (64e6fd03d9731a73665f5544)
- occupation ["student"] -> none: student is not an occupation value; being a student is student_status=true
- ugc_recognized_institution=True -> institution_type=['ugc_recognised'] (institution_type vocabulary value ugc_recognised)
- declaration 64e6fd03d9731a73665f5544-c003 = True: PwD under the RPwD Act with >= 40%; percentage=45, certificate=True
- declaration 64e6fd03d9731a73665f5544-c007 = False: admission to M.Phil/Ph.D at a UGC-recognised institution; course=postgraduate, ugc=True

## P40 (6654238102cfbde3164faa71)
- occupation ["student"] -> none: student is not an occupation value; being a student is student_status=true

## P41 (6654238102cfbde3164faa71)
- occupation ["student"] -> none: student is not an occupation value; being a student is student_status=true


# Gold checklist edits (2026-11-20)

Only key renames where the gold row names the same document the system lists under another key. Missed documents and the documents the gold leaves out were not changed.

- 6295cbb572acc0e5ffb2cfde: `caste_certificate` -> `specific:a_certificate_of_scheduled_tribe_duly_signed_by_an_authorized_revenue_` (same document: "A certificate (in original) of Scheduled Tribe duly signed by an authorized Revenue Office")
- 6295cbb572acc0e5ffb2cfde: `specific:previous_year_scholarship_receipt` -> `application_form` (same document: "A receipt in acknowledgement of the scholarship in the previous year on the form attached (note: the system's display label for this key is misleading)")
- 629052870039428bff394905: `caste_certificate` -> `specific:category_certificate` (same document: "Category Certificate")
- 629052870039428bff394905: `aadhaar_card` -> `specific:aaddhar_card` (same document: "Aaddhar Card")
- 629052870039428bff394905: `admission_or_bonafide_certificate` -> `specific:study_certificate` (same document: "Study Certificate (Appendix-I)")
- 628c9f092fdfa1c42123aed8: `specific:declaration_certificate` -> `affidavit_or_self_declaration` (same document: "Declaration Certificate (issued by HoD or competent authority ...)")
- 66f688f07e9b228ef8ba4845: `specific:admission_registration_slip` -> `admission_or_bonafide_certificate` (same document: "Admission registration slip")
- 670e464aeb7b25fc85ce1f4f: `specific:institution_id_card` -> `identity_proof` (same document: "Copy of Identity card from the Institution")
- 670e464aeb7b25fc85ce1f4f: `educational_marksheet_or_certificate` -> `specific:academic_certificate` (same document: "Academic Certificate")
- 670e464aeb7b25fc85ce1f4f: `specific:fee_receipt` -> `specific:fees_paid_receipt_copies_for_the_year_2023_24` (same document: "Fees Paid receipt copies for the year 2023-24 (All the semesters for the year 2023-24)")
- 6628b82c9357b85fccfe17f5: `specific:no_similar_assistance_certificate` -> `specific:certificate_student_not_availed_of_similar_assistance` (same document: "Certificate student not availed of similar assistance (issued by the headmaster ...)")
- 6654238102cfbde3164faa71: `specific:childrens_home_certificate` -> `specific:necessary_certificate_from_the_government_children_s_home_service_home` (same document: "Necessary Certificate from the Government Children's Home / Service Home")
- 6654238102cfbde3164faa71: `specific:headmaster_recommendation` -> `specific:recommendation_certificate` (same document: "Recommendation Certificate (issued by the headmaster/headmistress ...)")

# Correction (2026-11-20)

- institution_type was written as a one-item list; the profile attribute is a single value, so the list was rejected as invalid. Changed to the single value in: P01, P02, P03, P04, P05, P06, P07, P20, P21, P22, P23, P35, P36, P37, P38, P39.
