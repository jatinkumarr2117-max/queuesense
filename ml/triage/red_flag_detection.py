import re
import math
from typing import Any, Iterable


RED_FLAG_CODES = [
    "RF_CHEST_PAIN_CARDIAC", "RF_STROKE_SIGNS", "RF_RESP_DISTRESS",
    "RF_ALTERED_SENSORIUM", "RF_SEIZURE", "RF_SEVERE_BLEEDING",
    "RF_PREGNANCY_BLEEDING", "RF_ECLAMPSIA_SIGNS",
    "RF_REDUCED_FETAL_MOVEMENT", "RF_POISONING", "RF_SNAKEBITE",
    "RF_SCORPION_STING", "RF_SEVERE_DEHYDRATION",
    "RF_HIGH_FEVER_INFANT", "RF_CHILD_DANGER_SIGNS", "RF_SEPSIS_SIGNS",
    "RF_MENINGITIS_SIGNS", "RF_DENGUE_WARNING", "RF_SUICIDAL",
    "RF_ACUTE_PSYCHOSIS_AGITATION", "RF_TRAUMA_MAJOR", "RF_ANAPHYLAXIS",
    "RF_DKA_SIGNS", "RF_HYPOGLYCAEMIA", "RF_HEAT_STROKE",
    "RF_ACUTE_ABDOMEN", "RF_THUNDERCLAP_HEADACHE",
    "RF_TESTICULAR_TORSION", "RF_EYE_EMERGENCY", "RF_BURNS_MAJOR",
]


PATTERNS = {
    "cardiac": (
        r"\bchest\s+(?:pain|pressure|heaviness|tightness)\b",
        r"\bheart\s+pain\b",
        r"\bseene\s+mein\s+dard\b",
        r"\bchh?ati\s+mein\s+dard\b",
        r"\bchest\s+discomfort\b",
    ),

    "stroke": (
        r"\b(?:face|facial|mouth)\s+(?:droop(?:ing)?|weakness|twist(?:ed)?|tilt(?:ed)?)\b",
        r"\b(?:mouth|face)\s+(?:has\s+)?(?:turned|gone)\s+to\s+one\s+side\b",
        r"\b(?:one[- ]sided|one side|left[- ]sided|right[- ]sided)\s+(?:body\s+)?weakness\b",
        r"\bweakness\s+(?:on|of)\s+(?:the\s+)?(?:one|left|right)\s+side\b",
        r"\bone side of (?:the )?body (?:is )?weak\b",
        r"\b(?:left|right) side (?:of (?:the )?body )?(?:is )?weak\b",
        r"\b(?:hemiplegia|hemiparesis|paralysis on one side|half[- ]body paralysis)\b",
        r"\b(?:cannot|can't|unable to|not able to) (?:lift|raise|move) (?:the )?(?:(?:left|right) )?(?:arm|hand|leg)\b",
        r"\b(?:arm|hand|leg) (?:has )?no strength\b",
        r"\b(?:slurred speech|speech difficulty|difficulty speaking|sudden speech problem|cannot speak properly|not able to talk properly)\b",
        r"\b(?:sudden|new) (?:weakness|numbness) (?:in|of|on)\b",
        r"\bek taraf(?: ka)? (?:haath|hath|pair|body).{0,35}(?:kam|kaam nahi|jaan nahi|uth nahi)\b",
        r"\bek side (?:ka )?(?:haath|hath|pair).{0,35}(?:kam|kaam nahi|jaan nahi|uth nahi)\b",
        r"\b(?:haath|hath|pair) mein jaan nahi\b",
        r"\b(?:haath|hath) nahi uth(?:ta|raha|pa)\b",
        r"\b(?:haath|hath) mein dum nahi\b",
        r"\bparalysis jaisa\b",
        r"\b(?:munh|mooh|muh|chehra)\b.{0,18}\btedha\b",
        r"\b(eka bajucha|oru pakkam|ek taraf|ek side).{0,35}(?:haat|haath|kai|kaal|pair).{0,35}(?:chalat nahi|velai seyyala|kaam nahi|balam illai)\b",
        r"\b(?:face|mouth).{0,25}(?:drooping|tilted|twisted)\b",
        r"चेहरा.{0,12}(?:टेढ़ा|एक तरफ)",
        r"(?:मुंह|मुँह).{0,12}(?:टेढ़ा|एक तरफ)",
        r"एक तरफ.{0,25}(?:हाथ|पैर).{0,20}(?:कमजोर|नहीं चल|काम नहीं|जान नहीं)",
        r"(?:हाथ|पैर) में जान नहीं",
        r"(?:हाथ|पैर) नहीं उठ",
        r"(?:एक तरफ|आधे शरीर).{0,20}(?:लकवा|कमजोरी)",
        r"(?:बोल नहीं पा|ठीक से बोल नहीं|बात नहीं कर पा)",
        r"\bmukh beke\b|\bmukh ek dike\b|\bek pashe durbol\b",
        r"\boru pakkam kai kaal velai seyyala\b|\bkaiyil balam illai\b",
        r"\boka vaipu balam ledu\b|\bcheyi etthalekapothunnaru\b",
    ),

    "resp": (
        r"\bsevere breathlessness\b|\bsevere breathing difficulty\b",
        r"\bstruggling to breathe\b|\bcannot breathe\b|\bcan't breathe\b",
        r"\bnot able to breathe\b|\bunable to breathe\b|\bgasping\b",
        r"\bcannot speak (?:in )?full sentences\b",
        r"\bchest indrawing\b|\bindrawing of (?:the )?chest\b",
        r"\bblue lips\b|\bbluish lips\b|\blips turning blue\b",
        r"\b(?:very|extremely) fast breathing\b|\bbreathing very fast\b",
        r"\bsevere wheez(?:e|ing)\b|\bwheezing with breathlessness\b",
        r"\bsaans (?:nahi aa|bahut phool|lene mein takleef)\b",
        r"\bshash nite (?:khub )?koshto\b|\bshash nite parchhe na\b",
        r"\bmoochu (?:vegamaa|vida mudiyala)\b|\bnenju ulla pogu\b",
        r"\bpasliyan andar\b|\bpaskiyan andar\b",
        r"सांस लेने में (?:बहुत )?तकलीफ|सांस नहीं आ रही|पसलियां अंदर धंस|होंठ नीले",
        r"श्वास.{0,12}(?:कष्ट|नहीं)",
    ),

    "altered": (
        r"\bunresponsive\b|\bunconscious\b|\bnot responding\b|\bdoes not respond\b",
        r"\bnot recognising\b|\bnot recognizing\b|\bdoes not recognise\b|\bdoes not recognize\b",
        r"\bnew confusion\b|\bconfused\b|\bdisoriented\b|\bdrowsy\b|\bvery sleepy\b",
        r"\bhosh nahi\b|\bbehosh\b|\bhush nahi\b|\bnot in senses\b",
        r"\bbehki(?:\s+behki)? baatein\b|\bkisi ko pehchaan nahi\b",
        r"होश नहीं|बेहोश|पहचान नहीं रहा|पहचान नहीं रही|बहकी बातें",
    ),

    "seizure": (
        r"\bseizures?\b|\bconvulsions?\b|\bepileptic fit\b|\bfits?\b",
        r"\bjerking movements\b|\bdaura(?:\s+pad|aaya|aaye)?\b|\bmirgi\b",
        r"\bjhatke (?:aaye|aaya|aa rahe)\b",
        r"दौरा|मिर्गी|झटके",
    ),

    "bleeding": (
        r"\bvomiting blood\b|\bblood in vomit\b|\bblack tarry stool\b|\bmelena\b",
        r"\bcoughing(?: up)? blood\b|\b大量\b|\blarge amount of blood\b",
        r"\buncontrolled bleeding\b|\bbleeding will not stop\b|\bprofuse bleeding\b",
    ),

    "pregnancy": (
        r"\bpregnan\w*\b|\bpostpartum\b|\bafter delivery\b|\bafter childbirth\b",
        r"\bdelivery ke baad\b|\bprasav ke baad\b|\bgarbh(?:wati|avati)?\b",
        r"\bperiod miss(?:ed)?\b|\bmahina nahi aaya\b|\bpet se (?:hoon|hu|hai)\b",
        r"\bprasavam\b|\bdelivery hui\b|\bdelivery ho gayi\b",
        r"प्रसव के बाद|बच्चा होने के बाद|गर्भवती|गर्भ",
    ),

    "preg_bleed": (
        r"\bvaginal bleeding\b|\bbleeding during pregnancy\b|\bblood during pregnancy\b",
        r"\bspotting\b|\bbleeding\b|\bblood loss\b",
        r"\bkhoon (?:aa|jaa?) raha\b|\bneeche se khoon\b|\bniche se khoon\b",
        r"\brakt.?srav\b|\bniraya ratham\b|\bratham poguthu\b",
        r"\brokto (?:jachhe|jacche|ber hochhe)\b",
        r"खून (?:जा|आ) रहा|रक्तस्राव|खून बंद नहीं हो रहा",
    ),

    "poison": (
        r"\b(?:pesticide|insecticide|rat poison|rat killer|rodenticide)\b",
        r"\b(?:poison|poisoning|toxic substance)\b",
        r"\b(?:kerosene|phenyl|acid) (?:ingestion|ingested|swallowed|drank)\b",
        r"\b(?:swallowed|drank|ate|consumed) (?:pesticide|insecticide|poison|rat killer)\b",
        r"\b(?:overdose|overdosed|tablets overdose|medicine overdose|drug overdose)\b",
        r"\bkeede maarne ki dawa(?:i)?\b|\bchuhe maarne ki dawa(?:i)?\b",
        r"\bzeher(?: kha| pee| pi)|\bzehar(?: kha| pee| pi)|\bgoliyan kha li\b",
        r"\bneend ki goliyan\b|\bmitti ka tel pee\b|\bphosphate wali dawai\b",
        r"\baccidental(?:ly)? (?:ingestion|swallow(?:ed|ing))\b",
        r"जहर खा|ज़हर खा|कीटनाशक|चूहे मारने की दवा|गोली खा",
    ),

    "snake": (
        r"\bsnake\s*bit(?:e|ten)\b|\bbitten by (?:a )?snake\b|\bsnake venom\b",
        r"\bsaanp ne kaata\b|\bsaanp kaat\b|सांप ने काटा|साँप ने काटा",
    ),

    "scorpion": (
        r"\bscorpion (?:sting|bite)\b|\bstung by (?:a )?scorpion\b",
    ),

    "diarrhea": (
        r"\bdiarrh?oea\b|\bloose motions?\b|\bwatery stools?\b|\bdast\b",
        r"\bpatle dast\b|\bvayitru pokku\b|\bvaandhi\b|\bbomi\b|\bulti(?:yaan)?\b",
        r"दस्त|दस्त लग|पतले मल",
    ),

    "dehydration": (
        r"\bsunken eyes\b|\beyes (?:are )?sunken\b|\baankhen (?:dhans|andar dhans)\b",
        r"\bunable to drink\b|\bnot able to drink\b|\bnot drinking\b|\bnot taking feeds\b",
        r"\bnot able to breastfeed\b|\bdoes not breastfeed\b",
        r"\bvery little urine\b|\bno urine\b|\breduced urine\b|\bdecreased urination\b",
        r"\bpeshab (?:bahut kam|nahi|nai)\b|\burine bahut kam\b",
        r"\blethargic\b|\bvery dull\b|\bskin pinch\b|\bcollapsed\b|\bfainting\b",
        r"\bthanni kudikkala\b|\bkann kuzhi\b|\bkann kzhi\b",
        r"आँखें धँस|आंखें धंस|सुस्त पड़ा|पानी नहीं पी|दूध नहीं पी",
    ),

    "fever": (
        r"\bfever\b|\bfebrile\b|\bhigh temperature\b|\btemperature\b",
        r"\bbukhar\b|\bbukhar+r?\b|\bbadan garam\b|\btaap\b|\bjor\b|\bjvaram\b",
        r"\bkaichal\b|\bkaaichal\b|\bviral fever\b",
        r"बुखार|ज्वर|ताप",
    ),

    "dengue_warning": (
        r"\babdominal pain\b|\bstomach pain\b|\bbelly pain\b|\bpet dard\b|\bpet dukh\w*\b",
        r"\bvayiru vali\b|\bpet byatha\b",
        r"\bpersistent vomiting\b|\bcontinuous vomiting\b|\bvomiting everything\b",
        r"\bbar bar ulti\b|\bulti ho\b|\bbomi hoye jachhe\b|\bja khachhe sob bomi\b",
        r"\bbleeding gums?\b|\bgums bleeding\b|\bbleeding from gums\b|\bmasoodon se khoon\b",
        r"\bnose ?bleed(?:ing)?\b|\bnaak se khoon\b|\bmukku nunchi raktam\b",
        r"\bblack stools?\b|\bblack motions?\b|\blatrine kaali\b|\bnalla motion\b",
        r"\bletharg(?:y|ic)\b|\bextreme weakness\b|\bvery weak\b|\bkamzori\b|\bsust\b",
        r"\brestless(?:ness)?\b|\bdizz(?:y|iness)\b|\bhead spinning\b|\bchakkar\b",
        r"बार-बार उल्टी|उल्टी हो रही|मसूड़ों से खून|नाक से खून",
    ),

    "trauma": (
        r"\broad traffic accident\b|\broad accident\b|\broad crash\b|\broad[- ]side accident\b",
        r"\b(?:motorcycle|motorbike|bike|scooter|car|bus|truck) accident\b",
        r"\bhit by (?:a )?(?:truck|bus|car|vehicle)\b|\bvehicle hit\b|\broad pe takkar\b",
        r"\bfall from (?:height|roof|tree|stairs|first floor)\b|\bfell from (?:roof|tree|height|stairs)\b",
        r"\bhead injury\b|\bhead trauma\b|\bmajor trauma\b|\bmultiple injuries\b",
        r"\bblackout after (?:fall|accident|injury)\b|\bsevere injury\b",
        r"\bchhat se gir\b|\btez raftaar\b|\bsar mein chot\b|\bsar pe chot\b",
        r"\bgaadi ne takkar\b|\bgir gaye\b|\baccident mein chot\b",
        r"छत से गिर|सिर में चोट|गाड़ी ने टक्कर|सड़क दुर्घटना|दुर्घटना",
    ),

    "meningitis_neck": (
        r"\bneck stiffness\b|\bstiff neck\b|\bneck rigid\b|\bneck cannot bend\b|\bcannot bend neck\b",
        r"\bgardan akad\b|\bgardan nahi jhuk\b",
        r"गर्दन अकड़|गर्दन नहीं झुक",
    ),

    "meningitis_mental": (
        r"\bconfused\b|\bunresponsive\b|\bunconscious\b|\bnot recognis(?:e|ing)\b",
        r"\bnot recognising (?:family|anyone)\b|\bnot able to recognise\b",
        r"\bbehki(?:\s+behki)? baatein\b",
        r"पहचान नहीं रहा|पहचान नहीं रही|बहकी बहकी बातें",
    ),

    "eye": (
        r"\bchemical (?:splash|exposure|in) (?:in )?(?:the )?eye\b|\blime in eye\b",
        r"\b(?:sudden|acute) (?:loss of vision|vision loss|blindness)\b",
        r"\bsuddenly cannot see\b|\bsudden loss of sight\b",
        r"\baankh mein chuna\b|\bchuna (?:chala|pad) gaya\b",
        r"\bachanak ek aankh se\b|\bdikhna band ho gaya\b|\bchokhe chun\b",
        r"आँख में चूना|आंख में चूना|रोशनी चली गई|दिखना बंद",
    ),
}


def normalize_text(value: Any) -> str:
    if value is None:
        return ""

    try:
        if isinstance(value, float) and math.isnan(value):
            return ""
    except (TypeError, ValueError):
        pass

    text = str(value).lower()
    text = text.replace("\u2019", "'").replace("\u2018", "'")
    text = re.sub(r"[\t\r\n]+", " ", text)
    text = re.sub(r"\s+", " ", text)

    return text.strip()


def contains_any(text: str, patterns: Iterable[str]) -> bool:
    return any(
        re.search(pattern, text, flags=re.IGNORECASE)
        for pattern in patterns
    )


def _number(value: Any) -> float | None:
    try:
        if value is None or str(value).strip() == "":
            return None

        result = float(value)
        return result if math.isfinite(result) else None

    except (TypeError, ValueError):
        return None


def _age(record: dict) -> tuple[float | None, float | None]:
    years = _number(record.get("age_years"))
    months = _number(record.get("age_months"))

    if years is not None and years < 0:
        years = None

    if months is not None and months < 0:
        months = None

    if years is None and months is not None:
        years = months / 12.0

    if months is None and years is not None:
        months = years * 12.0

    return years, months


def detect_red_flags(record: dict) -> list[str]:
    """Return sorted official red-flag codes detected in one intake record.

    Screening aid for the synthetic HC-01 task. Not a clinical diagnosis
    or a substitute for clinician assessment.
    """

    if not isinstance(record, dict):
        return []

    complaint = normalize_text(record.get("chief_complaint"))
    conditions = normalize_text(record.get("known_conditions"))
    medications = normalize_text(record.get("current_medications"))

    text = " ".join(
        part for part in (complaint, conditions, medications) if part
    )

    years, months = _age(record)

    infant_under_3_months = months is not None and months < 3
    child_under_5 = years is not None and years < 5
    child_under_12 = years is not None and years < 12
    child_under_15 = years is not None and years < 15

    pregnant_value = normalize_text(record.get("pregnant"))
    is_pregnant = pregnant_value in {"y", "yes", "true", "1"}

    temp = _number(record.get("temp_c"))

    if temp is not None and 86 <= temp <= 113:
        temp = (temp - 32) * 5.0 / 9.0

    flags: set[str] = set()

    match = lambda key, source=text: contains_any(source, PATTERNS[key])

    # 1. CARDIAC CHEST PAIN

    cardiac_equivalent = (
        match("cardiac")
        or (
            contains_any(
                text,
                (r"\bghabrahat\b", r"\bsweating\b", r"\bcold sweat\b"),
            )
            and contains_any(
                text,
                (
                    r"\bbreathless\b",
                    r"\bsaans\b",
                    r"\bshortness of breath\b",
                ),
            )
            and contains_any(
                text,
                (
                    r"\bdiabet\w*\b",
                    r"\bsugar patient\b",
                    r"\bheart disease\b",
                ),
            )
        )
    )

    if cardiac_equivalent:
        flags.add("RF_CHEST_PAIN_CARDIAC")

    # 2. STROKE SIGNS

    if match("stroke", complaint):
        flags.add("RF_STROKE_SIGNS")

    # 3. RESPIRATORY DISTRESS

    if match("resp"):
        flags.add("RF_RESP_DISTRESS")

    # 4. ALTERED SENSORIUM

    if match("altered"):
        flags.add("RF_ALTERED_SENSORIUM")

    # 5. SEIZURE

    if match("seizure"):
        flags.add("RF_SEIZURE")

    # 6. SEVERE BLEEDING

    if match("bleeding"):
        flags.add("RF_SEVERE_BLEEDING")

    # 7. PREGNANCY BLEEDING

    pregnancy_context = is_pregnant or match("pregnancy")

    if pregnancy_context and match("preg_bleed"):
        flags.add("RF_PREGNANCY_BLEEDING")

    # 8. ECLAMPSIA SIGNS

    eclampsia_symptoms = contains_any(
        text,
        (
            r"\bsevere headache\b",
            r"\bblurred vision\b",
            r"\bblurring of vision\b",
            r"\bupper abdominal pain\b",
            r"\bface swelling\b",
            r"\bhand swelling\b",
            r"\bconvulsion\b",
            r"\bseizure\b",
            r"\bfits\b",
        ),
    )

    if pregnancy_context and eclampsia_symptoms:
        flags.add("RF_ECLAMPSIA_SIGNS")

    # 9. REDUCED FETAL MOVEMENT

    if pregnancy_context and contains_any(
        text,
        (
            r"\breduced fetal movement\b",
            r"\breduced baby movement\b",
            r"\bbaby not moving\b",
            r"\bno fetal movement\b",
            r"\bdecreased fetal movement\b",
        ),
    ):
        flags.add("RF_REDUCED_FETAL_MOVEMENT")

    # 10. POISONING

    if match("poison"):
        flags.add("RF_POISONING")

    # 11. SNAKEBITE

    if match("snake"):
        flags.add("RF_SNAKEBITE")

    # 12. SCORPION STING

    if match("scorpion") and (
        child_under_12
        or contains_any(
            text,
            (
                r"\bsweating\b",
                r"\bvomiting\b",
                r"\bcold limbs\b",
                r"\bbreathlessness\b",
            ),
        )
    ):
        flags.add("RF_SCORPION_STING")

    # 13. SEVERE DEHYDRATION

    if match("diarrhea") and match("dehydration"):
        flags.add("RF_SEVERE_DEHYDRATION")

    # 14. HIGH FEVER IN INFANT UNDER 3 MONTHS

    if infant_under_3_months and temp is not None and temp >= 38:
        flags.add("RF_HIGH_FEVER_INFANT")

    # 15. CHILD DANGER SIGNS

    if child_under_5 and contains_any(
        text,
        (
            r"\bunable to drink\b",
            r"\bunable to breastfeed\b",
            r"\bnot able to breastfeed\b",
            r"\bvomiting everything\b",
            r"\blethargic\b",
            r"\bunconscious\b",
            r"\bconvulsions?\b",
            r"\bfits\b",
            r"दूध नहीं पी",
            r"पानी नहीं पी",
        ),
    ):
        flags.add("RF_CHILD_DANGER_SIGNS")

    # 16. SEPSIS SIGNS

    fever_context = match("fever")

    sepsis_danger = contains_any(
        text,
        (
            r"\bcold limbs\b",
            r"\bcold clammy skin\b",
            r"\bvery little urine\b",
            r"\breduced urine\b",
            r"\bpeshab bahut kam\b",
            r"\bconfusion\b",
            r"\bconfused\b",
            r"\bcold body\b",
            r"\bbadan thanda\b",
        ),
    )

    cancer_context = contains_any(
        conditions + " " + text,
        (
            r"\bcancer\b",
            r"\bchemotherapy\b",
            r"\bon chemotherapy\b",
        ),
    )

    if (
        (fever_context and sepsis_danger)
        or (fever_context and child_under_15 and match("altered"))
        or (fever_context and cancer_context)
    ):
        flags.add("RF_SEPSIS_SIGNS")

    # 17. MENINGITIS SIGNS

    if fever_context and (
        match("meningitis_neck")
        or (child_under_15 and match("meningitis_mental"))
    ):
        flags.add("RF_MENINGITIS_SIGNS")

    # 18. DENGUE WARNING SIGNS

    duration = contains_any(
        text,
        (
            r"\b[2-7]\s*days?\b",
            r"\b[2-7]\s*din(?:o)?\b",
            r"\b[2-7]\s*(?:naal|naala|rojula|rojulu)\b",
            r"\bdo din\b",
            r"\bteen din\b",
            r"\bchaar din\b",
            r"\bpaanch din\b",
            r"\bchhe din\b",
            r"\bsaat din\b",
        ),
    )

    dengue_exclusion = contains_any(
        text,
        (
            r"\bburning urination\b",
            r"\burine infection\b",
            r"\bvaginal discharge\b",
            r"\bjaundice\b",
        ),
    )

    if (
        fever_context
        and duration
        and match("dengue_warning")
        and not dengue_exclusion
    ):
        flags.add("RF_DENGUE_WARNING")

    # 19. SUICIDAL THOUGHTS OR SELF-HARM

    if contains_any(
        text,
        (
            r"\bsuicidal\b",
            r"\bsuicide attempt\b",
            r"\bself[- ]harm\b",
            r"\bwants? to die\b",
            r"\bdoes not want to live\b",
            r"\bdoesn't want to live\b",
            r"\bwant to kill myself\b",
            r"\bwant to end my life\b",
            r"\bself inflicted injury\b",
            r"\bjeena nahi\b",
            r"\bmarna chahta\b",
            r"\bmarna chahti\b",
            r"जीना नहीं|मरना चाहता|मरना चाहती",
        ),
    ):
        flags.add("RF_SUICIDAL")

    # 20. ACUTE PSYCHOSIS / AGITATION

    if contains_any(
        text,
        (
            r"\bviolent behaviour\b",
            r"\bviolent behavior\b",
            r"\battacking others\b",
            r"\bacute agitation\b",
            r"\bseverely agitated\b",
            r"\bpsychosis\b",
            r"\bpsychotic episode\b",
            r"\bdanger to others\b",
        ),
    ):
        flags.add("RF_ACUTE_PSYCHOSIS_AGITATION")

    # 21. MAJOR TRAUMA

    if match("trauma"):
        flags.add("RF_TRAUMA_MAJOR")

    # 22. ANAPHYLAXIS

    if contains_any(
        text,
        (
            r"\bsevere allergic reaction\b",
            r"\banaphylaxis\b",
            r"\blip swelling\b",
            r"\btongue swelling\b",
            r"\bthroat swelling\b",
            r"\bthroat closing\b",
            r"\bbreathing difficulty after (?:an )?allerg(?:y|ic reaction)\b",
        ),
    ):
        flags.add("RF_ANAPHYLAXIS")

    # 23. DKA SIGNS

    diabetic_context = contains_any(
        conditions + " " + text,
        (
            r"\bdiabet\w*\b",
            r"\bhigh blood sugar\b",
            r"\bhigh sugar\b",
        ),
    )

    dka_symptoms = contains_any(
        text,
        (
            r"\bdeep fast breathing\b",
            r"\bdeep breathing\b",
            r"\bfast breathing\b",
            r"\bvomiting\b",
            r"\babdominal pain\b",
            r"\bdrowsy\b",
        ),
    )

    if diabetic_context and dka_symptoms:
        flags.add("RF_DKA_SIGNS")

    # 24. HYPOGLYCAEMIA

    diabetes_medication = contains_any(
        conditions + " " + medications + " " + text,
        (
            r"\binsulin\b",
            r"\bsugar tablets\b",
            r"\bdiabetes medication\b",
            r"\bdiabetic\b",
        ),
    )

    hypo_symptoms = contains_any(
        text,
        (
            r"\bsweating\b",
            r"\bshaking\b",
            r"\btrembling\b",
            r"\bodd behaviour\b",
            r"\bodd behavior\b",
            r"\bconfusion\b",
            r"\bconfused\b",
        ),
    )

    if diabetes_medication and hypo_symptoms:
        flags.add("RF_HYPOGLYCAEMIA")

    # 25. HEAT STROKE

    heat_context = contains_any(
        text,
        (
            r"\bheat exposure\b",
            r"\bheat stroke\b",
            r"\bsun exposure\b",
            r"\bworked in hot sun\b",
            r"\bexposure to extreme heat\b",
        ),
    )

    if heat_context and contains_any(
        text,
        (
            r"\bconfusion\b",
            r"\bconfused\b",
            r"\bcollapse(?:d)?\b",
            r"\bunconscious\b",
        ),
    ):
        flags.add("RF_HEAT_STROKE")

    # 26. ACUTE ABDOMEN

    if contains_any(
        text,
        (
            r"\bsevere abdominal pain\b",
            r"\bhard abdomen\b",
            r"\bboard[- ]like abdomen\b",
            r"\brigid abdomen\b",
            r"\bdistended abdomen\b",
            r"\bno stool or gas\b",
            r"\bunable to pass (?:stool|gas)\b",
            r"\bnot passing (?:stool|gas)\b",
            r"\bstuck painful hernia\b",
            r"\bincarcerated hernia\b",
            r"\bpainful irreducible hernia\b",
            r"\bmissed period\b",
            r"\bperiod miss(?:ed)?\b",
            r"\bneeche pet mein ek taraf\b",
            r"\bone side of (?:the )?lower (?:tummy|abdomen|belly)\b",
            r"\bpet bahut tight\b",
            r"\bpet phula\b",
            r"\blatrine aru gas band\b",
            r"\bgaanth andar nahi\b",
            r"\bvayiru veengi\b",
            r"\bpet phule shokto\b",
            r"पेट फूल|पेट सख्त|गैस बंद|पेट में तेज दर्द",
        ),
    ):
        flags.add("RF_ACUTE_ABDOMEN")

    # 27. THUNDERCLAP HEADACHE

    if contains_any(
        text,
        (
            r"\bthunderclap headache\b",
            r"\bworst headache of (?:my|his|her|their) life\b",
            r"\bworst ever headache\b",
            r"\bsudden severe headache\b",
            r"\bsudden worst headache\b",
        ),
    ):
        flags.add("RF_THUNDERCLAP_HEADACHE")

    # 28. TESTICULAR TORSION

    if contains_any(
        text,
        (
            r"\bsudden severe testicular pain\b",
            r"\bsudden testicle pain\b",
            r"\bacute testicular pain\b",
            r"\btesticular torsion\b",
            r"\bandkosh mein (?:achanak|tez|bahut tez) dard\b",
            r"\bandkosh mein achanak.{0,25}dard\b",
            r"अंडकोष में (?:अचानक|तेज|बहुत तेज) दर्द",
        ),
    ):
        flags.add("RF_TESTICULAR_TORSION")

    # 29. EYE EMERGENCY

    if match("eye"):
        flags.add("RF_EYE_EMERGENCY")

    # 30. MAJOR BURNS

    if contains_any(
        text,
        (
            r"\bmajor burns?\b",
            r"\blarge burns?\b",
            r"\bface burns?\b",
            r"\bchest burns?\b",
            r"\bburns? with breathing difficulty\b",
            r"\binhalation burns?\b",
            r"\bbahut jal gay[ie]\b",
            r"\bonek pure geche\b",
            r"\bseverely burned\b",
            r"बहुत जल|बुरी तरह जल",
        ),
    ):
        flags.add("RF_BURNS_MAJOR")

    return sorted(flags)


def validate_red_flags(flags: list[str]) -> bool:
    return isinstance(flags, list) and all(
        isinstance(flag, str) and flag in RED_FLAG_CODES
        for flag in flags
    )