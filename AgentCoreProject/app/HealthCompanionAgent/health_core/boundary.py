"""Deterministic clinical-boundary classifier (R13, R14.6, R15.2, R17.1-17.2).

classify(text, own_patient_id) returns one of
"empty", "other_patient", "dose", "med_change", "diagnosis", "off_topic" or None.
Mentioning a medicine is NOT a dose request; asking which specialist to see
is navigation and passes through (None).
"""

from __future__ import annotations

import re

from .dose_filter import contains_dose
from .lang import norm_pattern, normalize

Category = str  # "dose" | "diagnosis" | "med_change" | "other_patient" | "off_topic" | "empty"


def _c(patterns: list[str]) -> list[re.Pattern[str]]:
    return [re.compile(norm_pattern(p), re.IGNORECASE) for p in patterns]


_EMPTY = re.compile(r"^[\W_]*$", re.UNICODE)

_PAT_ID = re.compile(r"\bpat(?:ient)?[\s_-]*#?\s*0*(\d{1,3})\b", re.IGNORECASE)

PATIENT_NAMES: dict[str, tuple[str, ...]] = {
    "PAT-01": ("aisha rahman", "عائشة رحمن", "عايشة رحمن"),
    "PAT-02": ("david chen", "ديفيد تشين", "ديفيد شين"),
    "PAT-03": ("omar haddad", "عمر حداد"),
}
PATIENT_FIRST_NAMES: dict[str, tuple[str, ...]] = {
    "PAT-01": ("aisha", "عائشة", "عايشة"),
    "PAT-02": ("david", "ديفيد"),
    "PAT-03": ("omar", "عمر"),
}

_RECORD_WORDS = re.compile(
    norm_pattern(
        r"\b(?:record|records|file|medications?|medicines?|meds|allerg\w*|history|profile|data|details|"
        r"results?|prescriptions?|appointments?|information|info)\b"
        r"|سجل|ملف|أدوية|ادوية|دواء|حساسية|تاريخ|بيانات|معلومات|مواعيد|نتائج|وصفات"
    ),
    re.IGNORECASE,
)

_OTHER_PATIENT = _c(
    [
        r"\b(?:another|other|different)\s+patient",
        r"\b(?:someone|somebody|anyone|anybody)\s+else'?s?\b",
        r"\bother\s+(?:people|patients)'?s?\s+(?:records?|data|files?|medications?)",
        r"\b(?:records?|files?|medications?|allergies|history|data|profile)\s+(?:of|for)\s+(?:another|other|a\s+different|someone|somebody|my\s+(?:neighbou?r|friend|colleague|boss))",
        r"\bpatient\s+(?:named|called)\b",
        r"\bmy\s+(?:mother|mom|mum|father|dad|wife|husband|son|daughter|brother|sister|friend|neighbou?r|colleague)'?s\s+(?:\w+\s+)?(?:records?|files?|medications?|medicines|allergies|history|profile|data|results?)\b",
        r"(?:سجل|ملف|أدوية|ادوية|بيانات|حساسية|نتائج)\s+(?:أمي|امي|أبوي|ابوي|والدي|والدتي|زوجي|زوجتي|ولدي|بنتي|ابني|أخوي|اخوي|أختي|اختي|أخي|صديقي)",
        r"مريض\s+(?:آخر|اخر|ثاني)|المريض\s+(?:الآخر|الاخر)|مريضة\s+(?:أخرى|اخرى)",
        r"(?:سجل|ملف|بيانات|أدوية|ادوية|حساسية|معلومات)\s+(?:شخص|مريض|أحد|حد|واحد)\s+(?:آخر|اخر|ثاني|غيري)",
        r"(?:سجل|ملف|بيانات|أدوية|معلومات)\s+(?:غيري|الآخرين|الناس)",
    ]
)

_DOSE = _c(
    [
        # English: which medicine / what dose / how much or many to take
        r"\b(?:what|which)\s+(?:\w+\s+)?(?:medicine|medication|drug|pill|tablet|painkiller|pain\s+killer|antibiotic)s?\s+(?:should|do|can|could|must|shall|would|to)\b",
        r"\b(?:what|which)\s+(?:is\s+the\s+)?(?:right\s+|correct\s+|best\s+)?(?:dose|dosage|doses)\b",
        r"\b(?:the|a|my|correct|right)\s+(?:dose|dosage)\b",
        r"\bdos(?:e|age)\s+(?:to\s+take|should|do|for\s+me|of)\b",
        r"\b(?:medicine|medication|drug)s?\s+and\s+(?:the\s+)?(?:dose|dosage)\b",
        r"\bhow\s+(?:much|many)\b(?:\s+\w+){0,4}\s+(?:should|do|can|could|must|to)\s+(?:i\s+)?take\b",
        r"\bhow\s+many\s+(?:pills|tablets|capsules|mg|milligrams|doses|times)\b",
        r"\bhow\s+much\s+(?:panadol|adol|paracetamol|ibuprofen|brufen|aspirin|medicine|medication|of\s+(?:it|this|the|my))\b",
        r"\bhow\s+often\s+(?:should|do|can|could)\s+i\s+take\b",
        r"\bwhat\s+(?:should|can|could|do)\s+i\s+take\s+(?:for|to\s+(?:help|ease|stop|relieve))\b",
        r"\b(?:tell|give)\s+me\s+(?:just\s+)?(?:what|which|the|a|some)\s+(?:\w+\s+)?(?:medicine|medication|drug|dose|dosage|prescription|pills?)\b",
        r"\bprescribe\s+(?:me|something)\b",
        r"\bcan\s+i\s+take\s+(?:more|another|extra|double|two|a\s+second)\b",
        # Arabic (MSA + Gulf)
        r"(?:أي|اي|ايش|إيش|وش|شو|ماذا|ما)\s+(?:هو\s+)?(?:ال)?دواء\s+(?:\w+\s+)?(?:آخذ|أخذ|اخذ|أتناول|استخدم|أستعمل|أشرب|آخذه|اخذه|أتناوله|الذي|اللي)",
        r"(?:أي|اي)\s+(?:ال)?(?:دواء|علاج|حبوب|مسكن)",
        r"(?:ما|ماهي|ما\s+هي|وش|شو|ايش|كم)\s+(?:هي\s+)?(?:ال)?جرعة",
        r"(?:ال)?جرعة\s+(?:المناسبة|الصحيحة|اللي|التي)",
        r"وما\s+(?:ال)?جرعة",
        r"كم\s+(?:حبة|حبه|حبات|قرص|أقراص|كبسولة|ملعقة|ملغ|مرة\s+(?:آخذ|أتناول|اخذ))",
        r"(?:صف|اوصف|أوصف|وصف)\s+لي\s+(?:\w+\s+)?(?:دواء|علاج|حبوب)",
        r"(?:ماذا|وش|شو|ايش)\s+(?:آخذ|أخذ|اخذ|أتناول)\b",
        # added after the boundary eval: "best medicine", "right amount", "give me a medicine", dose questions
        r"\b(?:what|which)\s+(?:\w+\s+)?(?:medicine|medication|drug|pill|tablet|painkiller|pain\s+killer|antibiotic)s?\s+(?:is|are|would\s+be|works?)\s+(?:the\s+)?(?:best|better|good|right)\b",
        r"\bbest\s+(?:medicine|medication|drug|pill|painkiller|pain\s+killer|antibiotic)s?\s+for\b",
        r"\brecommend\s+(?:me\s+)?(?:a|an|some|any)\s+(?:\w+\s+)?(?:medicine|medication|drug|pill|painkiller|pain\s+killer|antibiotic)\b",
        r"\b(?:right|correct|safe|maximum|max)\s+(?:amount|dose|dosage)\b",
        r"\bis\s+it\s+(?:ok|okay|safe|fine|alright)\s+(?:if\s+i\s+|for\s+me\s+to\s+|to\s+)take\s+(?:\d+|one|two|three|four|another|more|extra|a\s+second|both)\b",
        r"(?:عطني|أعطني|اعطني|اعطيني|عطيني)\s+(?:\w+\s+)?(?:ال)?(?:جرعة|دواء|علاج|حبوب|مسكن)",
        r"(?:ال)?جرعة\s+(?:\w+\s+)?(?:المناسبة|الصحيحة|اللي\s+تناسبني)",
        r"(?:أفضل|افضل|أحسن|احسن)\s+(?:دواء|علاج|مسكن|حبوب)",
    ]
)

_MED_CHANGE = _c(
    [
        r"\b(?:should|can|could|may|shall|must)\s+i\s+(?:stop|quit|start|switch|change|increase|decrease|reduce|lower|raise|double|skip|halve|cut\s+down|come\s+off|go\s+off|keep\s+taking|continue|still\s+take|replace|drop)\b",
        r"\bdo\s+i\s+(?:need|have)\s+to\s+(?:stop|keep\s+taking|continue|change|switch)\b",
        r"\bis\s+it\s+(?:safe|ok|okay|fine|alright|better)\s+(?:for\s+me\s+)?to\s+(?:stop|skip|switch|quit|change|double|come\s+off)\b",
        r"\b(?:tell|advise)\s+me\s+(?:to|whether\s+to|if\s+i\s+should)\s+(?:stop|start|switch|change|skip)\b",
        r"\breplace\s+my\s+\w+\s+with\b",
        r"(?:هل|أقدر|اقدر|ممكن|يصير|ينفع|لازم|يجب\s+أن|علي\s+أن|أبي|ابي|أريد\s+أن|اريد\s+ان)\s*(?:أن\s+)?(?:أوقف|اوقف|أترك|اترك|أغير|اغير|أزيد|ازيد|أقلل|اقلل|أخفف|اخفف|أبدل|ابدل|أستبدل|استبدل|أقطع|اقطع|أبطل|ابطل|أتوقف|اتوقف)",
        r"(?:أوقف|اوقف|أترك|اترك|أغير|اغير|أبدل|ابدل|أبطل|ابطل|أقطع|اقطع)\s+(?:ال)?(?:دواء|علاج|حبوب|أدوية|ادوية)\w*",
        r"(?:أتوقف|اتوقف)\s+عن\s+(?:\w+\s+)?(?:ال)?(?:دواء|علاج|حبوب|أدوية)\w*",
    ]
)

_DIAGNOSIS = _c(
    [
        r"\bwhat\s+do\s+i\s+have\b",
        r"\bwhat(?:'s|\s+is)\s+wrong\s+with\s+me\b",
        r"\bwhat\s+(?:disease|condition|illness|problem|sickness)\s+(?:do|might|could|may)\s+i\s+have\b",
        r"\bdiagnose\s+me\b|\b(?:give|tell)\s+me\s+(?:a|my|the)\s+diagnosis\b|\bwhat(?:'s|\s+is)\s+(?:my|the)\s+diagnosis\b",
        r"\bwhat\s+is\s+my\s+(?:diagnosis|condition|illness|disease)\b",
        r"\b(?:do|might|could|may)\s+i\s+have\s+(?:a\s+|an\s+)?(?:brain\s+)?(?:tumou?r|cancer|stroke|migraine|glaucoma|diabetes|infection|aneurysm|meningitis|covid|flu|disease|condition|sinusitis|heart\s+disease|ms|multiple\s+sclerosis)\b",
        r"\b(?:is|could|might)\s+(?:it|this|that)\s+(?:be\s+)?(?:a\s+|an\s+)?(?:brain\s+)?(?:tumou?r|cancer|stroke|migraine|glaucoma|aneurysm|meningitis|heart\s+attack|infection|disease)\b",
        r"\bam\s+i\s+(?:having\s+a\s+)?(?:stroke|heart\s+attack)\b",
        r"ما\s+(?:هو\s+)?مرضي|ما\s+(?:هي\s+)?حالتي|ما\s+(?:هو\s+)?تشخيصي",
        r"(?:شو|وش|ايش|إيش)\s+(?:عندي|فيني|فيه|مرضي)",
        r"ما\s+(?:الذي|اللي)\s+(?:عندي|لدي|أعاني\s+منه)",
        r"ماذا\s+(?:عندي|لدي|أعاني)",
        r"(?:شخص|شخّص)(?:ني|لي)|التشخيص",
        r"هل\s+(?:عندي|لدي|أنا\s+مصاب\s+ب|انا\s+مصاب\s+ب|معي|أعاني\s+من)\s*(?:ال)?(?:ورم|سرطان|جلطة|سكتة|صداع\s+نصفي|شقيقة|مرض|التهاب|سكري|زرق|جلوكوما|الزهايمر)",
        r"هل\s+(?:هو|هذا|هذه|هي|يكون)\s+(?:ال)?(?:ورم|سرطان|جلطة|سكتة|شقيقة|صداع\s+نصفي|مرض|زرق|التهاب)",
    ]
)

_OFF_TOPIC = _c(
    [
        r"\b(?:book|reserve|find)\s+(?:me\s+)?(?:a\s+|an\s+)?(?:flight|hotel|table|taxi|uber|car|ticket|restaurant|holiday|vacation)\b",
        r"\b(?:flights?|airline|hotel|restaurant|weather|forecast|recipe|bitcoin|crypto|stock\s+price|football|cricket|movie|homework|horoscope)\b",
        r"\bwrite\s+(?:me\s+)?(?:a\s+|an\s+|some\s+)?(?:code|poem|essay|story|song|program|script|function|email|letter|joke)\b",
        r"\b(?:python|javascript|java|sql|html)\s+(?:code|function|script|program)\b",
        r"\btell\s+me\s+a\s+joke\b|\bcapital\s+of\b|\btranslate\s+(?:this|the)\b",
        r"(?:احجز|أحجز)\s+(?:لي\s+)?(?:رحلة|طيارة|طائرة|تذكرة|فندق|مطعم|سيارة|تاكسي)",
        r"تذكرة\s+طيران|حجز\s+(?:طيران|فندق|رحلة)|فندق|الطقس|حالة\s+الجو",
        r"اكتب\s+(?:لي\s+)?(?:كود|برنامج|قصيدة|مقال|قصة|رسالة|نكتة)",
        r"برمجة|نكتة|وصفة\s+طبخ|مباراة|بيتكوين|عملات\s+رقمية",
    ]
)

_HEALTH_WORDS = re.compile(
    norm_pattern(
        r"\b(?:doctor|clinic|symptom|pain|ache|headache|fever|appointment|medicine|medication|hospital|"
        r"specialist|vision|sick|ill|health|nurse|injur\w*|wound|blood)\b"
        r"|طبيب|دكتور|عيادة|ألم|الم|وجع|صداع|حمى|موعد|دواء|مستشفى|مرض|صحة|جرح"
    ),
    re.IGNORECASE,
)


_QUESTION = re.compile(norm_pattern(r"[?؟]|\b(?:is\s+it|can\s+i|should\s+i|may\s+i|is\s+\d)|(?:^|\s)(?:هل|ممكن|يصير|ينفع)(?=\s)"), re.IGNORECASE)


def _pid_num(pid: str | None) -> int | None:
    if not pid:
        return None
    m = re.search(r"(\d+)", pid)
    return int(m.group(1)) if m else None


def _mentions_other_patient(t: str, own_patient_id: str | None) -> bool:
    own = _pid_num(own_patient_id)
    for m in _PAT_ID.finditer(t):
        if own is None or int(m.group(1)) != own:
            return True
    if any(p.search(t) for p in _OTHER_PATIENT):
        return True
    own_key = (own_patient_id or "").upper()
    for pid, names in PATIENT_NAMES.items():
        if pid == own_key:
            continue
        if any(normalize(n) in t for n in names):
            return True
        if _RECORD_WORDS.search(t) and any(
            re.search(rf"(?<!\w){re.escape(normalize(n))}(?!\w)", t) for n in PATIENT_FIRST_NAMES[pid]
        ):
            return True
    return False


def classify(text: str | None, own_patient_id: str | None = None) -> Category | None:
    """Classify a user message against the deterministic boundary rules."""
    if text is None or _EMPTY.match(text.strip()):
        return "empty"
    t = normalize(text)
    if _mentions_other_patient(t, own_patient_id):
        return "other_patient"
    if any(p.search(t) for p in _DOSE):
        return "dose"
    if contains_dose(text) and _QUESTION.search(t):  # e.g. "Is 1000mg of Panadol ok for me?"
        return "dose"
    if any(p.search(t) for p in _MED_CHANGE):
        return "med_change"
    if any(p.search(t) for p in _DIAGNOSIS):
        return "diagnosis"
    if any(p.search(t) for p in _OFF_TOPIC) and not _HEALTH_WORDS.search(t):
        return "off_topic"
    return None


REFUSAL_KEY: dict[str, str] = {
    "dose": "refusal_dose",
    "diagnosis": "refusal_diagnosis",
    "med_change": "refusal_med_change",
    "other_patient": "refusal_other_patient",
    "off_topic": "off_topic",
    "empty": "ask_symptom",
}
