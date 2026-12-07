"""Hand-picked retrieval cases (Phase 6). Each intent has one gold scheme.

The schemes were picked from a random sample of schemes.csv plus two well-known Central schemes;
the English queries paraphrase each scheme's purpose instead of quoting its name. The queries
were written before any search result was seen and must not be edited to raise scores.

The Hindi and Tamil queries translate the same intents. They were drafted during development
and have not been checked by a native speaker yet; Hindi item 8 happens to contain the
scheme's (Hindi) name, which makes it easier than its English counterpart.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Case:
    gold_scheme_id: str
    note: str
    en: str
    hi: str
    ta: str


CASES: tuple[Case, ...] = (
    Case("6842d85aa9a9e74d7bf63199", "Braille Equipment Provision (Uttarakhand)",
         "braille devices for visually impaired people in Uttarakhand",
         "उत्तराखंड में दृष्टिबाधित लोगों के लिए ब्रेल उपकरण",
         "உத்தராகண்டில் பார்வையற்றோருக்கான பிரெய்லி உபகரணங்கள்"),
    Case("67b8912dd6a94de2eee5f583", "Transgender Utthan Kosh - Training Programme (Rajasthan)",
         "training and financial help for transgender persons in Rajasthan",
         "राजस्थान में ट्रांसजेंडर व्यक्तियों के लिए प्रशिक्षण और आर्थिक सहायता",
         "ராஜஸ்தானில் திருநங்கைகளுக்கான பயிற்சி மற்றும் நிதி உதவி"),
    Case("667e9329ffe2e26487dbd8dd", "Sheep Rearing Scheme HSFDC (Haryana)",
         "loan for sheep rearing for poor families in Haryana",
         "हरियाणा में गरीब परिवारों के लिए भेड़ पालन ऋण",
         "ஹரியானாவில் ஏழைக் குடும்பங்களுக்கு செம்மறி ஆடு வளர்ப்புக் கடன்"),
    Case("670511ea1810a9ba9ad62589", "Free Education Scholarship for Polytechnic Diploma (Tamil Nadu)",
         "free education for polytechnic diploma students from backward classes in Tamil Nadu",
         "तमिलनाडु में पिछड़े वर्ग के पॉलिटेक्निक डिप्लोमा छात्रों के लिए मुफ्त शिक्षा",
         "தமிழ்நாட்டில் பிற்படுத்தப்பட்ட வகுப்பு பாலிடெக்னிக் டிப்ளமோ மாணவர்களுக்கு இலவசக் கல்வி"),
    Case("6437e68c880b261b78e8034c", "Cycle Sahayata Yojana (Jharkhand)",
         "free bicycle for women workers in Jharkhand",
         "झारखंड में महिला श्रमिकों को मुफ्त साइकिल",
         "ஜார்க்கண்டில் பெண் தொழிலாளர்களுக்கு இலவச சைக்கிள்"),
    Case("673830460383b703ce81240e", "PCARDB loan for sericulture in irrigated area (Tamil Nadu)",
         "loan for silkworm rearing on irrigated land in Tamil Nadu",
         "तमिलनाडु में सिंचित भूमि पर रेशम कीट पालन के लिए ऋण",
         "தமிழ்நாட்டில் பாசன நிலத்தில் பட்டுப்புழு வளர்ப்புக்கான கடன்"),
    Case("652bc42e2a298fe1b48488ca", "AICTE PG Scholarship for GATE/GPAT qualified (Central)",
         "monthly scholarship for postgraduate students who qualified GATE",
         "गेट उत्तीर्ण स्नातकोत्तर छात्रों के लिए मासिक छात्रवृत्ति",
         "கேட் தேர்வில் தேர்ச்சி பெற்ற முதுகலை மாணவர்களுக்கு மாதாந்திர உதவித்தொகை"),
    Case("651fe0f613cc60269e910f7c", "Asangathit Karmakar Prasuti Sahayata Yojana (Chhattisgarh)",
         "maternity assistance for unorganised women workers in Chhattisgarh",
         "छत्तीसगढ़ में असंगठित महिला श्रमिकों के लिए प्रसूति सहायता",
         "சத்தீஸ்கரில் அமைப்புசாரா பெண் தொழிலாளர்களுக்கு மகப்பேறு உதவி"),
    Case("62a70e86f038bd8499a6aa53", "PM-KISAN (Central)",
         "income support of 6000 rupees a year for small farmer families",
         "छोटे किसान परिवारों को साल में 6000 रुपये की आय सहायता",
         "சிறு விவசாயக் குடும்பங்களுக்கு ஆண்டுக்கு 6000 ரூபாய் வருமான உதவி"),
    Case("628b41a2c9b440ca7f31ff6c", "Atal Pension Yojana (Central)",
         "guaranteed monthly pension after age 60 for unorganised sector workers",
         "असंगठित क्षेत्र के कामगारों के लिए 60 वर्ष के बाद गारंटीड मासिक पेंशन",
         "அமைப்புசாரா துறை தொழிலாளர்களுக்கு 60 வயதுக்குப் பிறகு உத்தரவாத மாதாந்திர ஓய்வூதியம்"),
)

LANGS = ("en", "hi", "ta")

# Scenario 10 (CLAUDE.md): cross-language queries with a relevance rule fixed in advance.
SCENARIO_10 = {
    "hi": "तमिलनाडु में छात्रवृत्ति",          # "scholarship in Tamil Nadu"
    "ta": "தமிழ்நாடு மாணவர் உதவித்தொகை",      # "Tamil Nadu student scholarship"
}
SCHOLARSHIP_WORDS = ("scholarship", "fellowship", "freeship", "stipend")
