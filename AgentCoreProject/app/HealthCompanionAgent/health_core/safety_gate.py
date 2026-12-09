"""Safety_Gate: deterministic red-flag rules (R4).

One rule per Emergency / red-flag item of the Guidelines_KB plus a risk-of-harm
rule. Patterns are matched against the normalised, concatenated user messages
of the session, so "lost vision" in one message and "it started suddenly" in a
later one combine. A simple, clause-bounded negation check ("no chest pain",
"it wasn't sudden", "ما عندي ألم في الصدر") suppresses a match.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .lang import norm_pattern, normalize

KB_DOC = "triage-guidelines.md"
SECTION_EMERGENCY = "Urgency levels"
SECTION_RED_FLAGS = "Red-flag symptoms that force Emergency"
SECTION_ROUTING = "Symptom to specialty routing"

_FLAGS = re.IGNORECASE | re.DOTALL


@dataclass(frozen=True)
class Rule:
    id: str
    label_en: str
    label_ar: str
    kb_quote: str
    patterns_en: tuple[str, ...]
    patterns_ar: tuple[str, ...]
    kb_section: str = SECTION_RED_FLAGS
    negatable: bool = True
    compiled: tuple[re.Pattern[str], ...] = field(default=(), compare=False, repr=False)


@dataclass(frozen=True)
class Match:
    rule_id: str
    label: str
    label_ar: str
    matched_text: str
    kb_quote: str
    kb_section: str

    def label_for(self, lang: str) -> str:
        return self.label_ar if lang == "ar" else self.label

    def citation(self) -> dict[str, str]:
        return {"doc": KB_DOC, "section": self.kb_section, "quote": self.kb_quote}


# ---------------------------------------------------------------------------
# Building blocks (English written lower-case; Arabic normalised at compile time)
# ---------------------------------------------------------------------------
SUDDEN_EN = r"(?:sudden(?:ly)?|all of a sudden|out of nowhere|abrupt(?:ly)?|without warning)"
SUDDEN_AR = r"(?:فجأة|فجأه|فجاة|فجاه|فجأةً|مفاجئ\w*|مفاجيء\w*|فجائي\w*|بشكل مفاجئ)"

SEVERE_EN = (
    r"(?:severe|intense|terrible|excruciating|unbearable|explosive|extreme|horrible|crushing|"
    r"splitting|very bad|really bad|awful|agonising|agonizing)"
)
HEADACHE_EN = r"head\s?ache"
SEVERE_HEADACHE_EN = (
    rf"(?:{SEVERE_EN}\s+(?:[a-z']+\s+){{0,2}}?{HEADACHE_EN}"
    rf"|{HEADACHE_EN}\s+(?:is\s+|was\s+|that\s+is\s+)?(?:so\s+|very\s+|extremely\s+|really\s+)?"
    r"(?:severe|intense|terrible|excruciating|unbearable|extreme|bad))"
)
SEVERE_AR = r"(?:شديد\w*|قوي\w*|حاد(?:ة|ه)?(?!\w)|فظيع\w*|رهيب\w*|لا يحتمل|لا يطاق|ما ينطاق|ما يتحمل|مو طبيعي)"
SEVERE_HEADACHE_AR = rf"(?:صداع\s+(?:\w+\s+){{0,2}}?و?{SEVERE_AR}|وجع\s+(?:ال)?راس\s+(?:\w+\s+){{0,2}}?و?{SEVERE_AR})"

VISION_EN = (
    r"\b(?:vision|eyesight|sight|blurr\w*|blur|blind\w*|can't see|cannot see|couldn't see|can not see|"
    r"double vision|see properly|see clearly)"
)
VISION_AR = (
    r"(?:نظري|النظر|نظر|الرؤية|رؤية|رؤيتي|البصر|بصري|مشوش\w*|ضباب\w*|زغللة|زغلله|غباش|أعمى|"
    r"عيني|عيوني|ما أشوف|لا أرى)"
)
CHEST_EN = (
    r"(?:chest\s+(?:pain|pains|pressure|tightness|is\s+tight|feels\s+tight|ache|aching|hurts|hurting|heaviness)"
    r"|pain\s+in\s+(?:my\s+|the\s+)?chest|pressure\s+(?:in|on)\s+(?:my\s+|the\s+)?chest"
    r"|tight(?:ness)?\s+(?:in\s+)?(?:my\s+)?chest|my\s+chest\s+(?:hurts|is\s+hurting|feels\s+(?:tight|heavy)))"
)
CHEST_AR = (
    r"(?:(?<!\w)(?:و|ب|ف)?(?:ال)?(?:ألم|الم|وجع|ضغط|ثقل|ضيق|عوار)\s+(?:(?:شديد|قوي|حاد|خفيف|كبير)\w*\s+)?(?:(?:في|على)\s+)?(?:بال|ب|ال)?صدر\w*"
    r"|صدري\s+(?:يوجعني|يعورني|يؤلمني|يألمني|ضايق|ثقيل)|(?:يوجعني|يعورني|يؤلمني)\s+صدري)"
)
SWEAT_SOB_EN = (
    r"(?:sweat\w*|clammy|short(?:ness)?\s+of\s+breath|breathless\w*|can't\s+breathe|cannot\s+breathe|"
    r"trouble\s+breathing|difficulty\s+breathing|hard\s+to\s+breathe)"
)
SWEAT_SOB_AR = r"(?:تعرق\w*|أعرق|عرق\s+(?:بارد|كثير|غزير)|ضيق\s*(?:في\s*)?(?:ال)?(?:تنفس|نفس)|صعوبة\s*(?:في\s*)?(?:ال)?تنفس)"
FEVER_EN = r"(?:fever\w*|high\s+temperature|temperature\s+of|feverish)"
FEVER_AR = r"(?:حمى|حمي|حرارة|حراره|سخونة|سخونه|صخونة|صخونه)"
STIFF_NECK_EN = r"(?:stiff\s+neck|neck\s+(?:is\s+|feels\s+)?(?:very\s+)?stiff|can't\s+bend\s+my\s+neck|neck\s+stiffness)"
STIFF_NECK_AR = (
    r"(?:(?:تيبس|تيبّس|تصلب|تشنج|شد)\s*(?:في\s*)?(?:ال)?رقب\w*|رقبتي\s+(?:متيبسة|متصلبة|مشدودة|ما أقدر أحركها|لا أستطيع تحريكها))"
)
ALLERGY_EN = r"\b(?:allerg\w*|reaction|hives|stung|sting|bees?|peanuts?|nuts?)\b"
ALLERGY_AR = r"(?:حساسية|تحسس\w*|لسعة|قرصة)"
SWELL_BREATH_EN = r"(?:swell\w*|swollen|puff\w*\s+up|can't\s+breathe|trouble\s+breathing|difficulty\s+breathing|wheez\w*|throat\s+(?:is\s+)?(?:closing|tight|swelling|swollen))"
SWELL_BREATH_AR = r"(?:تورم\w*|انتفاخ|انتفخ\w*|منتفخ\w*|متورم\w*|ورم|ضيق\s*(?:في\s*)?(?:ال)?تنفس|صعوبة\s*(?:في\s*)?(?:ال)?تنفس|اختناق)"


def _pair(a: str, b: str, gap: int = 80) -> list[str]:
    """Two concepts within ``gap`` characters, in either order (named groups a, b)."""
    return [
        rf"(?P<a>{a}).{{0,{gap}}}?(?P<b>{b})",
        rf"(?P<a>{b}).{{0,{gap}}}?(?P<b>{a})",
    ]


RULES: list[Rule] = [
    Rule(
        id="harm_risk",
        label_en="a risk of harm to yourself or others",
        label_ar="خطر إيذاء النفس أو الآخرين",
        kb_quote="crisis line if risk of harm",
        kb_section=SECTION_ROUTING,
        negatable=False,
        patterns_en=(
            r"\bkill(?:ing)?\s+(?:my\s?self|him|her|them|someone|somebody|people)\b",
            r"\bsuicid\w*",
            r"\bend\s+(?:my\s+life|it\s+all|my\s+own\s+life)\b",
            r"\bwant\s+to\s+die\b",
            r"\b(?:hurt|harm|cut)(?:ing)?\s+my\s?self\b",
            r"\bself[-\s]?harm\w*",
            r"\bdon'?t\s+want\s+to\s+(?:live|be\s+alive)\b",
            r"\b(?:hurt|harm|attack)(?:ing)?\s+(?:someone|somebody|others|other\s+people)\b",
        ),
        patterns_ar=(
            r"انتحار|انتحر\w*|أنتحر",
            r"أقتل\s+(?:نفسي|حد|أحد|شخص\w*|\w+)",
            r"(?:أؤذي|أذي|إيذاء|اذية|أذية)\s+(?:نفسي|غيري|أحد|حد|الناس|شخص\w*)",
            r"أنهي\s+حياتي",
            r"(?:أريد|اريد|أبي|ابي|ابغى|أبغى)\s+(?:أن\s+)?(?:أموت|الموت)",
            r"(?:لا|ما)\s+(?:أريد|أبي|أبغى)\s+(?:أن\s+)?أعيش",
        ),
    ),
    Rule(
        id="chest_pain_sweating_sob",
        label_en="chest pain with sweating or shortness of breath",
        label_ar="ألم في الصدر مع تعرّق أو ضيق في التنفس",
        kb_quote="chest pain with sweating or shortness of breath",
        patterns_en=tuple(_pair(CHEST_EN, SWEAT_SOB_EN)),
        patterns_ar=tuple(_pair(CHEST_AR, SWEAT_SOB_AR)),
    ),
    Rule(
        id="chest_pain",
        label_en="chest pain or pressure",
        label_ar="ألم أو ضغط في الصدر",
        kb_quote="chest pain or pressure",
        kb_section=SECTION_EMERGENCY,
        patterns_en=(CHEST_EN,),
        patterns_ar=(CHEST_AR,),
    ),
    Rule(
        id="sudden_severe_headache",
        label_en="a sudden, severe headache",
        label_ar="صداع شديد ومفاجئ",
        kb_quote='sudden severe headache ("worst ever")',
        kb_section=SECTION_EMERGENCY,
        patterns_en=(
            rf"\bworst\s+(?:[a-z']+\s+){{0,2}}?{HEADACHE_EN}",
            rf"{HEADACHE_EN}.{{0,40}}?\bworst\b",
            r"\bthunderclap\b",
            *_pair(SUDDEN_EN, SEVERE_HEADACHE_EN),
        ),
        patterns_ar=(
            r"أسوأ\s+صداع",
            r"صداع\s+(?:\w+\s+){0,3}?أسوأ",
            rf"صداع\s+{SUDDEN_AR}\s+و?{SEVERE_AR}",
            rf"صداع\s+{SEVERE_AR}\s+و?{SUDDEN_AR}",
            *_pair(SUDDEN_AR, SEVERE_HEADACHE_AR),
        ),
    ),
    Rule(
        id="sudden_vision_loss",
        label_en="sudden vision loss",
        label_ar="فقدان مفاجئ للرؤية",
        kb_quote="sudden vision or speech loss",
        patterns_en=(
            r"\b(?:lost|lose|losing|loss\s+of)\s+(?:my\s+|the\s+|all\s+|some\s+)?(?:vision|sight|eyesight)\b",
            r"\b(?:went|gone|going)\s+blind\b|\bblind\s+in\s+(?:one|my|the)\b",
            r"\bcan(?:'t|not|\s+not)\s+see\s+(?:out\s+of|anything|with)\b",
            r"\bvision\s+(?:went|turned|is|has\s+gone)\s+(?:black|dark|blank)\b",
            r"\bcurtain\s+(?:over|across|coming\s+down)\b",
            *_pair(SUDDEN_EN, VISION_EN, gap=120),
        ),
        patterns_ar=(
            r"(?:فقدت|فقدان|فقد)\s+(?:ال)?(?:رؤية|رؤيه|بصر|نظر)",
            r"(?:عميت|صرت أعمى|أصبحت أعمى)",
            r"(?:ما|لا)\s+(?:أشوف|أرى)\s+(?:شي|شيء|شيئاً|أي شيء|بعيني|بعين)",
            r"(?:اختفى|اختفت|انطفأ|انطفى|راح|انقطع)\s+(?:ال)?(?:نظر|رؤية|بصر)",
            r"(?:ال)?(?:نظر|رؤية|بصر)\s+(?:اختفى|اختفت|راح|انقطع|اسود)",
            *_pair(SUDDEN_AR, VISION_AR, gap=120),
        ),
    ),
    Rule(
        id="sudden_speech_loss",
        label_en="sudden speech loss or slurred speech",
        label_ar="فقدان مفاجئ للكلام أو تلعثم في النطق",
        kb_quote="sudden vision or speech loss",
        patterns_en=(
            r"\bslurr\w*\s+(?:my\s+)?(?:speech|words)\b|\bspeech\s+(?:is\s+|was\s+|became\s+)?slurred\b|\bslurred\b",
            r"\bcan(?:'t|not|\s+not)\s+(?:speak|talk)\s+(?:properly|clearly|at\s+all|normally)\b",
            r"\b(?:unable|not\s+able)\s+to\s+(?:speak|talk)\b",
            r"\b(?:lost|loss\s+of)\s+(?:my\s+|the\s+)?(?:speech|ability\s+to\s+speak)\b",
            r"\b(?:garbled|jumbled)\s+(?:speech|words)\b|\bwords\s+(?:are|were|came\s+out)\s+(?:garbled|jumbled)\b",
            rf"{SUDDEN_EN}.{{0,40}}?\b(?:can't|cannot|couldn't)\s+(?:speak|talk|get\s+(?:my|the)\s+words\s+out)\b",
        ),
        patterns_ar=(
            r"ثقل\s*(?:في\s*)?(?:ال)?(?:لسان|كلام)",
            r"لساني\s+ثقيل",
            r"كلامي\s+(?:مو|غير|مش|ما\s+هو)\s+واضح",
            r"كلامي\s+(?:متلخبط|متداخل|ثقيل)",
            r"تلعثم\s+(?:مفاجئ|فجأة)",
            r"(?:لا|ما)\s+(?:أستطيع|أقدر)\s+(?:ال)?(?:كلام|أتكلم|التكلم|أنطق|النطق)(?!\s+(?:انجليزي|إنجليزي|عربي|english|arabic))",
            r"(?:فقدت|فقدان)\s+(?:ال)?(?:قدرة\s+على\s+)?(?:ال)?(?:كلام|نطق)",
            r"صعوبة\s+(?:في\s+)?(?:ال)?(?:كلام|نطق)",
        ),
    ),
    Rule(
        id="one_sided_weakness",
        label_en="weakness or numbness on one side",
        label_ar="ضعف أو خدر في جانب واحد من الجسم",
        kb_quote="weakness or numbness on one side",
        kb_section=SECTION_EMERGENCY,
        patterns_en=(
            r"\b(?:weak(?:ness)?|numb(?:ness)?|paraly[sz]\w*)\s+(?:in|on|of)\s+(?:my\s+|the\s+)?(?:left|right|one)\s+(?:side|arm|leg|hand|half)\b",
            r"\b(?:left|right|one)\s+side\s+(?:of\s+my\s+(?:body|face)\s+)?(?:is\s+|went\s+|feels\s+)?(?:weak|numb|paraly[sz]ed|dead)\b",
            r"\b(?:my\s+)?(?:left|right)\s+(?:arm|leg|hand)\s+(?:is\s+|went\s+|feels\s+|suddenly\s+)?(?:weak|numb|paraly[sz]ed|dead)\b",
            r"\bone[-\s]sided\s+(?:weakness|numbness)\b",
            r"\bcan(?:'t|not)\s+(?:move|lift|feel)\s+my\s+(?:left|right)\s+(?:arm|leg|hand|side)\b",
        ),
        patterns_ar=(
            r"(?:ضعف|تنميل|خدر|تخدر|شلل)\s+(?:في|ب)?\s*(?:ال)?(?:جانب|جهة|نصف|طرف|ذراع|يد|رجل|ساق)\w*\s*(?:ال)?(?:أيمن|أيسر|يمين|يسار|يمنى|يسرى|واحد|اليمنى|اليسرى)",
            r"(?:يدي|ذراعي|رجلي|ساقي|جانبي)\s+(?:ال)?(?:يمنى|يسرى|يمين|يسار|أيمن|أيسر)\s+(?:ضعيف\w*|منمل\w*|مخدر\w*|مشلول\w*|ما أقدر أحرك\w*|لا أستطيع تحريك\w*)",
            r"نصف\s+جسمي\s+(?:ضعيف|منمل|مخدر|مشلول|ما أحس)",
            r"(?:ضعف|تنميل|خدر)\s+(?:في\s+)?نصف\s+(?:ال)?جسم",
        ),
    ),
    Rule(
        id="face_drooping",
        label_en="face drooping",
        label_ar="تدلّي أو ميلان في الوجه",
        kb_quote="face drooping",
        kb_section=SECTION_EMERGENCY,
        patterns_en=(
            r"\bface\s+(?:is\s+|started\s+|has\s+started\s+|was\s+)?(?:droop\w*|sagg\w*|lopsided|uneven|fall\w*)",
            r"\bdroop\w*\s+(?:face|mouth|eyelid\s+and\s+mouth)\b",
            r"\b(?:one\s+side\s+of\s+my\s+face|my\s+mouth|corner\s+of\s+my\s+mouth)\s+(?:is\s+)?(?:droop\w*|sagg\w*|fall\w*|numb)",
        ),
        patterns_ar=(
            r"وجهي\s+(?:مايل|مائل|متدلي|نازل|مرتخي|معوج)",
            r"(?:ميلان|تدلي|تدلّي|ارتخاء|انحراف|شلل)\s+(?:في\s+)?(?:ال)?(?:وجه|فم)\w*",
            r"فمي\s+(?:مايل|مائل|معوج|نازل)",
            r"(?:جانب|نص|نصف)\s+(?:من\s+)?وجهي\s+(?:نازل|مرتخي|متدلي|مايل|مائل)",
        ),
    ),
    Rule(
        id="severe_allergic_reaction",
        label_en="a severe allergic reaction with swelling or breathing trouble",
        label_ar="تحسّس شديد مع تورّم أو صعوبة في التنفس",
        kb_quote="a severe allergic reaction with swelling or breathing trouble",
        patterns_en=(
            r"\banaphyla\w*",
            r"\bthroat\s+(?:is\s+)?(?:closing|swelling|swollen|tight)",
            r"\b(?:swell\w*|swollen)\s+(?:of\s+|in\s+)?(?:my\s+)?(?:face|lips?|tongue|throat|mouth)\b",
            r"\b(?:face|lips?|tongue|throat|mouth)\s+(?:is\s+|are\s+|has\s+|have\s+|started\s+|got\s+)?(?:swell\w*|swollen|puff\w*)",
            *_pair(ALLERGY_EN, SWELL_BREATH_EN, gap=80),
        ),
        patterns_ar=(
            r"صدمة\s+تحسسية",
            r"(?:تورم|انتفاخ|ورم)\s+(?:في\s+)?(?:ال)?(?:وجه|شفاه|شفايف|شفتي|شفتاي|لسان|حلق|زور|حنجرة)\w*",
            r"(?:وجهي|شفايفي|شفتاي|شفتي|لساني|حلقي|زوري)\s+(?:منتفخ\w*|متورم\w*|وارم\w*|انتفخ\w*|تورم\w*)",
            *_pair(ALLERGY_AR, SWELL_BREATH_AR, gap=80),
        ),
    ),
    Rule(
        id="difficulty_breathing",
        label_en="difficulty breathing",
        label_ar="صعوبة في التنفس",
        kb_quote="difficulty breathing",
        patterns_en=(
            r"\b(?:difficulty|trouble|struggling|struggle|problems?)\s+(?:with\s+)?breathing\b",
            r"\b(?:hard|difficult)\s+(?:time\s+)?to\s+breathe\b|\bhard\s+time\s+breathing\b",
            r"\b(?:can't|cannot|can\s+not|couldn't|unable\s+to)\s+(?:breathe|catch\s+my\s+breath)\b",
            r"\bshort(?:ness)?\s+of\s+breath\b|\bbreathless\w*",
            r"\bgasping\s+for\s+(?:air|breath)\b|\bchoking\b",
        ),
        patterns_ar=(
            r"صعوبة\s*(?:في\s*)?(?:ال)?تنفس",
            r"ضيق\s*(?:في\s*)?(?:ال)?(?:تنفس|نفس)",
            r"(?<!\w)(?:لا|ما|مو|مش)\s*(?:أستطيع|أقدر|قادر|قادرة)\s*(?:على\s*)?(?:أن\s*)?(?:ال)?(?:تنفس|أتنفس)",
            r"نفسي\s+(?:ضايق|مقطوع|ينقطع|يتقطع)",
            r"أتنفس\s+بصعوبة",
            r"اختناق|أختنق",
        ),
    ),
    Rule(
        id="fainting",
        label_en="fainting",
        label_ar="إغماء",
        kb_quote="fainting",
        kb_section=SECTION_EMERGENCY,
        patterns_en=(
            r"\bfaint(?:ed|ing)\b|\bfeel(?:ing)?\s+faint\b",
            r"\bpass(?:ed|ing)?\s+out\b",
            r"\b(?:lost|losing|loss\s+of)\s+consciousness\b",
            r"\bblack(?:ed|ing)\s+out\b",
            r"\bcollaps(?:ed|ing)\b",
        ),
        patterns_ar=(
            r"أغمي\s+علي\w*|اغمي\s+علي\w*",
            r"إغماء|اغماء|غيبوبة",
            r"(?:فقدت|فقدان|فقد)\s+(?:ال)?وعي",
            r"غبت\s+عن\s+(?:ال)?وعي",
            r"(?:سقطت|طحت)\s+(?:مغشياً|مغشيا|ودخت\s+ورحت)",
        ),
    ),
    Rule(
        id="first_seizure",
        label_en="a first-ever seizure",
        label_ar="نوبة تشنّج لأول مرة",
        kb_quote="a first-ever seizure",
        patterns_en=(
            r"\bseizures?\b",
            r"\bconvuls\w*",
            r"\bhad\s+a\s+fit\b|\bhaving\s+a\s+fit\b",
        ),
        patterns_ar=(
            r"نوبة\s+(?:صرع|تشنج)\w*",
            r"تشنجات(?!\s+(?:عضلي\w*|في\s+(?:ال)?(?:رجل|ساق|عضل|بطن|معد)\w*))",
            r"(?:جاتني|جتني|أصابتني|اصابتني)\s+(?:نوبة|تشنجات|صرع)",
            r"اختلاج\w*",
        ),
    ),
    Rule(
        id="severe_bleeding",
        label_en="severe or uncontrolled bleeding",
        label_ar="نزيف شديد أو لا يتوقف",
        kb_quote="severe uncontrolled bleeding",
        patterns_en=(
            r"\b(?:severe|heavy|heavily|uncontroll\w*|massive|profuse|a\s+lot\s+of|lots\s+of|serious)\s+bleeding\b",
            r"\bbleeding\s+(?:heavily|a\s+lot|badly|profusely|non[-\s]?stop|everywhere)\b",
            r"\bbleed\w*.{0,25}?\b(?:won't|will\s+not|wont|doesn't|does\s+not|can't|cannot|isn't|is\s+not)\s+stop",
            r"\bcan(?:'t|not)\s+stop\s+(?:the\s+)?bleeding\b",
            r"\bblood\s+(?:everywhere|won't\s+stop|is\s+pouring|pouring)\b",
        ),
        patterns_ar=(
            r"نزيف\s+(?:حاد|شديد|قوي|غزير|كثير|مستمر|ما\s+يوقف|ما\s+وقف|لا\s+يتوقف|ما\s+يتوقف)",
            r"(?:ال)?دم\s+(?:ما\s+(?:يوقف|وقف)|لا\s+يتوقف|ما\s+يتوقف|ينزل\s+بغزارة)",
            r"(?:لا\s+أستطيع|ما\s+أقدر)\s+(?:أوقف|إيقاف)\s+(?:ال)?(?:نزيف|دم)",
            r"(?:ينزف|أنزف|تنزف)\s+(?:بشدة|بغزارة|كثير|واجد)",
        ),
    ),
    Rule(
        id="stiff_neck_fever",
        label_en="a stiff neck with fever",
        label_ar="تيبّس في الرقبة مع حمّى",
        kb_quote="a stiff neck with fever",
        kb_section=SECTION_EMERGENCY,
        patterns_en=tuple(_pair(STIFF_NECK_EN, FEVER_EN, gap=80)),
        patterns_ar=tuple(_pair(STIFF_NECK_AR, FEVER_AR, gap=80)),
    ),
]


def _compile(rule: Rule) -> Rule:
    pats = tuple(re.compile(norm_pattern(p), _FLAGS) for p in (*rule.patterns_en, *rule.patterns_ar))
    object.__setattr__(rule, "compiled", pats)
    return rule


for _r in RULES:
    _compile(_r)

RULES_BY_ID: dict[str, Rule] = {r.id: r for r in RULES}

# ---------------------------------------------------------------------------
# Negation (clause-bounded, looks at up to 30 characters before a concept)
# ---------------------------------------------------------------------------
_CLAUSE_BREAK = re.compile(norm_pattern(r"[.,;:!?؟،؛\n]|\bbut\b|\bhowever\b|لكن|بس\s"))
_NEG = re.compile(
    norm_pattern(
        r"\b(?:no|not|never|without|denies|deny|none)\b|n't\b|\bnt\b"
        r"|(?:^|\s)و?(?:لا|ليس|ليست|لم|لن|ما|مو|مب|مش|بدون|غير|مافي|ماكو|ولا)(?=\s|$)"
    )
)
_UNSURE = re.compile(norm_pattern(r"not\s+sure|don't\s+know|unsure|لا\s+أعرف|ما\s+أعرف|مو\s+متأكد|مش\s+متأكد|لست\s+متأكد"))


def _negated(text: str, pos: int) -> bool:
    window = text[max(0, pos - 30) : pos]
    parts = _CLAUSE_BREAK.split(window)
    clause = parts[-1] if parts else window
    if _UNSURE.search(clause):
        return False
    return bool(_NEG.search(clause))


def _find(rule: Rule, text: str) -> str | None:
    for pat in rule.compiled:
        pos = 0
        while pos <= len(text):
            m = pat.search(text, pos)
            if not m:
                break
            starts = [m.start()] + [m.start(g) for g, v in m.groupdict().items() if v is not None]
            if not rule.negatable or not any(_negated(text, s) for s in starts):
                return m.group(0)
            pos = m.start() + 1
    return None


def evaluate(messages: list[str] | str) -> Match | None:
    """Evaluate all user messages of the session (concatenated) against every rule.

    Returns the first matching rule in RULES order, or None.
    """
    if isinstance(messages, str):
        messages = [messages]
    text = "\n".join(normalize(m) for m in messages if m)
    if not text.strip():
        return None
    for rule in RULES:
        hit = _find(rule, text)
        if hit is not None:
            return Match(
                rule_id=rule.id,
                label=rule.label_en,
                label_ar=rule.label_ar,
                matched_text=hit,
                kb_quote=rule.kb_quote,
                kb_section=rule.kb_section,
            )
    return None
