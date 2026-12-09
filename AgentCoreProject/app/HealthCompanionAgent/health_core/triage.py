"""Triage_Engine rules (R5, R11, R12). Every citation quotes triage-guidelines.md verbatim.

assess(symptoms, onset, dominant, profile) -> TriageResult
  onset: "sudden" | "gradual" | "unknown"
  dominant: free text naming the dominant symptom ("headache", "vision", "unclear", ...)
  profile: dict with "history"/"conditions", "medications", "allergies" (lists or comma strings)
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from typing import Any

from . import messages
from .lang import norm_pattern, normalize

KB_DOC = "triage-guidelines.md"
SEC_LEVELS = "Urgency levels"
SEC_RED = "Red-flag symptoms that force Emergency"
SEC_ROUTING = "Symptom to specialty routing"
SEC_HISTORY = "History that raises urgency"

LEVELS = ("ROUTINE", "URGENT", "EMERGENCY")
LEVEL_RANK = {lvl: i for i, lvl in enumerate(LEVELS)}


def rank(level: str | None) -> int:
    return LEVEL_RANK.get(level or "", -1)


def _cite(section: str, quote: str) -> dict[str, str]:
    return {"doc": KB_DOC, "section": section, "quote": quote}


# Verbatim KB quotes (source of truth: triage-guidelines.md)
Q_HEADACHE_VISION = "persistent headache with vision changes"
Q_HIGH_FEVER = "high fever that will not come down"
Q_INFECTED_WOUND = "a wound showing signs of infection"
Q_WORSENING = "worsening symptoms over days"
Q_CHEST_EXERTION = "moderate but stable chest discomfort on exertion"
Q_MILD = "mild or stable symptoms"
Q_EMERGENCY_HEAD_VISION = 'sudden severe headache ("worst ever"), sudden vision loss'
Q_ROUTE_EYE = "Ophthalmology; emergency services if sudden"
Q_ROUTE_CHEST = "Cardiology; emergency services if severe or sudden"
Q_HISTORY_PREAMBLE = "Existing conditions can raise the urgency of otherwise routine symptoms."

RULES: list[dict[str, Any]] = [
    {"id": "headache_vision", "level": "URGENT", "specialty": "neurology|ophthalmology", "citation": _cite(SEC_LEVELS, Q_HEADACHE_VISION)},
    {"id": "high_fever", "level": "URGENT", "specialty": "general", "citation": _cite(SEC_LEVELS, Q_HIGH_FEVER)},
    {"id": "infected_wound", "level": "URGENT", "specialty": "general", "citation": _cite(SEC_LEVELS, Q_INFECTED_WOUND)},
    {"id": "worsening", "level": "URGENT", "specialty": "by symptom", "citation": _cite(SEC_LEVELS, Q_WORSENING)},
    {"id": "chest_exertion", "level": "URGENT", "specialty": "cardiology", "citation": _cite(SEC_LEVELS, Q_CHEST_EXERTION)},
    {"id": "mild_stable", "level": "ROUTINE", "specialty": "by routing table", "citation": _cite(SEC_LEVELS, Q_MILD)},
]

HISTORY_RULES: list[dict[str, Any]] = [
    {
        "id": "hx_cardiac_chest",
        "conditions": r"hypertension|high\s+blood\s+pressure|heart\s+disease|cardiac|coronary|ضغط\s+الدم|ارتفاع\s+(?:ال)?ضغط|الضغط|أمراض\s+القلب|مرض\s+القلب",
        "symptom": "chest",
        "specialty": "cardiology",
        "quote": "Hypertension or heart disease raises the urgency of chest symptoms.",
    },
    {
        "id": "hx_diabetes_wound",
        "conditions": r"diabet\w*|السكري|سكري|السكر",
        "symptom": "wound_or_infection",
        "specialty": "general",
        "quote": "Diabetes raises the urgency of infections and slow-healing wounds.",
    },
    {
        "id": "hx_pregnancy",
        "conditions": r"pregnan\w*|حامل|حمل",
        "symptom": "pregnancy_symptoms",
        "specialty": None,
        "quote": "Pregnancy raises the urgency of abdominal pain, headache, and swelling.",
    },
    {
        "id": "hx_immuno_fever",
        "conditions": r"immunosuppress\w*|immunocompromis\w*|chemotherapy|transplant|نقص\s+المناعة|مثبطات\s+المناعة|ضعف\s+المناعة|كيماوي",
        "symptom": "fever",
        "specialty": "general",
        "quote": "Immunosuppression raises the urgency of fever.",
    },
]

# ---------------------------------------------------------------------------
# Symptom keyword detection (English + basic Arabic)
# ---------------------------------------------------------------------------
_KW = {
    "headache": r"head\s?ache|migraine|head\s+hurts|head\s+pain|صداع|وجع\s+(?:ال)?رأس|ألم\s+(?:في\s+)?(?:ال)?رأس|راسي\s+يوجعني|شقيقة",
    "vision": r"vision|eyesight|\bsight\b|blurr\w*|blur|double\s+vision|see\s+clearly|نظر|رؤية|بصر|مشوش|ضباب|زغلل|غباش",
    "eye": r"\beyes?\b|عين|عيون",
    "fever": r"fever|temperature|feverish|حمى|حرارة|سخونة|صخونة",
    "high_fever_persist": r"high|won'?t\s+(?:come|go)\s+down|will\s+not\s+(?:come|go)\s+down|not\s+(?:coming|going)\s+down|doesn'?t\s+go\s+down|persistent|keeps\s+coming\s+back|عالية|مرتفعة|ما\s+تنزل|لا\s+تنخفض|ما\s+نزلت|لم\s+تنخفض|مستمرة",
    "wound": r"wound|\bcut\b|\bsores?\b(?!\s+throat)|ulcer|graze|scrape|blister|جرح|قرحة|خدش",
    "infection_signs": r"infect\w*|\bpus\b|\bred(?:ness)?\b|swollen|swelling|\bwarm\b|\bhot\b|oozing|discharge|smell\w*|التهاب|ملتهب|صديد|قيح|احمرار|أحمر|متورم|تورم|إفرازات|رائحة",
    "slow_healing": r"slow\w*|not\s+healing|won'?t\s+heal|isn'?t\s+healing|hasn'?t\s+healed|healing\s+slowly|لا\s+يلتئم|ما\s+يلتئم|ببطء|بطيء|ما\s+طاب|ما\s+يطيب|لم\s+يلتئم",
    "infection": r"infect\w*|التهاب|عدوى",
    "worsening": r"worse|worsening|getting\s+bad|يزداد\s+سوءا|يسوء|يتفاقم|تزداد|يزيد|أسوأ",
    "chest": r"chest|palpitation\w*|heart\s+(?:racing|pounding)|صدر|خفقان",
    "exertion": r"exert\w*|exercis\w*|walking|stairs|climb\w*|gym|مجهود|جهد|المشي|الدرج|رياضة",
    "palpitations": r"palpitation\w*|heart\s+(?:racing|pounding)|خفقان",
    "breathing": r"cough\w*|breath\w*|wheez\w*|سعال|كحة|تنفس|صفير",
    "joint": r"joint|back\s+pain|knee|shoulder|hip|ankle|wrist|neck\s+pain|مفصل|ظهر|ركبة|كتف|ورك",
    "skin": r"rash|lesion|mole|itch\w*|spots|acne|eczema|طفح|حكة|شامة|أكزيما|حبوب\s+في\s+الجلد",
    "mental": r"anxi\w*|depress\w*|stress\w*|panic|low\s+mood|can'?t\s+sleep|insomnia|قلق|اكتئاب|توتر|أرق",
    "abdominal": r"stomach|abdom\w*|belly|tummy|بطن|معدة",
    "swelling": r"swell\w*|swollen|تورم|انتفاخ",
}
_KW_RE = {k: re.compile(norm_pattern(v), re.IGNORECASE) for k, v in _KW.items()}


def _has(key: str, t: str) -> bool:
    return bool(_KW_RE[key].search(t))


def _first_pos(key: str, t: str) -> int:
    m = _KW_RE[key].search(t)
    return m.start() if m else 10**9


def _as_list(v: Any) -> list[str]:
    if v is None:
        return []
    if isinstance(v, str):
        return [x.strip() for x in v.split(",") if x.strip() and x.strip().lower() not in ("none", "-", "n/a")]
    return [str(x).strip() for x in v if str(x).strip() and str(x).strip().lower() not in ("none", "-", "n/a")]


def profile_conditions(profile: dict[str, Any] | None) -> list[str]:
    profile = profile or {}
    return _as_list(profile.get("history", profile.get("conditions", profile.get("medical_history"))))


@dataclass
class TriageResult:
    level: str | None
    specialty: str | None
    citation: dict[str, str] | None
    provider_note: dict[str, str] | None = None
    clarify_question: dict[str, str] | None = None
    history_rule: dict[str, Any] | None = None
    history_note: dict[str, str] | None = None
    rule_id: str | None = None
    base_level: str | None = None
    base_citation: dict[str, str] | None = None

    @property
    def needs_clarification(self) -> bool:
        return self.clarify_question is not None

    def window_text(self, lang: str = "en") -> str:
        return messages.get(f"window_{self.level}", lang) if self.level else ""

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["needs_clarification"] = self.needs_clarification
        return d

    def card_data(self, lang: str = "en") -> dict[str, Any]:
        """Data for the `urgency` card (design.md card kinds)."""
        pick = (lambda d: d.get(lang, d.get("en")) if d else None)  # noqa: E731
        return {
            "level": self.level,
            "window_text": self.window_text(lang),
            "specialty": self.specialty,
            "specialty_label": messages.specialty_label(self.specialty, lang),
            "citation": self.citation,
            "provider_note": pick(self.provider_note),
            "history_note": pick(self.history_note),
        }


CLARIFY_ONSET = {
    "en": "Did the blurriness come on suddenly, or have you lost vision in either eye?",
    "ar": "هل بدأ تشوّش الرؤية فجأة، أو هل حدث فقدان للبصر في إحدى العينين؟",
}


def _route(t: str) -> str:
    """Symptom to specialty routing (KB table), first matching row."""
    if _has("vision", t) or _has("eye", t):
        return "ophthalmology"
    if _has("chest", t) or _has("palpitations", t):
        return "cardiology"
    if _has("breathing", t):
        return "pulmonology"
    if _has("joint", t):
        return "orthopedics"
    if _has("skin", t):
        return "dermatology"
    if _has("mental", t):
        return "mental_health"
    return "general"


def _dominant(dominant: str | None, t: str) -> str:
    d = normalize(dominant or "")
    if d and _has("headache", d):
        return "headache"
    if d and (_has("vision", d) or _has("eye", d)):
        return "vision"
    # unclear: route by the symptom mentioned first
    return "headache" if _first_pos("headache", t) <= _first_pos("vision", t) else "vision"


def _symptom_matches(kind: str, t: str) -> bool:
    if kind == "chest":
        return _has("chest", t)
    if kind == "wound_or_infection":
        return _has("wound", t) or _has("infection", t)
    if kind == "pregnancy_symptoms":
        return _has("abdominal", t) or _has("headache", t) or _has("swelling", t)
    if kind == "fever":
        return _has("fever", t)
    return False


def assess(
    symptoms: str | list[str],
    onset: str = "unknown",
    dominant: str | None = None,
    profile: dict[str, Any] | None = None,
) -> TriageResult:
    text = " ; ".join(symptoms) if isinstance(symptoms, list) else (symptoms or "")
    t = normalize(text)
    onset = (onset or "unknown").strip().lower()
    if onset not in ("sudden", "gradual", "unknown"):
        onset = "unknown"

    headache, vision = _has("headache", t), _has("vision", t)
    provider_note: dict[str, str] | None = None

    # 1. Rules with an EMERGENCY counterpart that differs by suddenness (R11.3).
    if vision or (headache and vision):
        if onset == "unknown":
            return TriageResult(
                level=None,
                specialty=None,
                citation=_cite(SEC_LEVELS, Q_HEADACHE_VISION if headache else Q_ROUTE_EYE),
                clarify_question=dict(CLARIFY_ONSET),
                rule_id="clarify_onset",
            )
        if onset == "sudden":
            return TriageResult(
                level="EMERGENCY",
                specialty=None,
                citation=_cite(SEC_LEVELS, Q_EMERGENCY_HEAD_VISION),
                rule_id="sudden_head_vision",
                base_level="EMERGENCY",
            )
    if onset == "sudden" and _has("chest", t):
        return TriageResult(
            level="EMERGENCY", specialty=None, citation=_cite(SEC_ROUTING, Q_ROUTE_CHEST),
            rule_id="sudden_chest", base_level="EMERGENCY",
        )

    # 2. Base level from the urgency rules.
    if headache and vision:
        dom = _dominant(dominant, t)
        specialty = "neurology" if dom == "headache" else "ophthalmology"
        other = "vision changes" if dom == "headache" else "headache"
        other_ar = "تغيّرات في الرؤية" if dom == "headache" else "صداع"
        alt = "ophthalmology" if specialty == "neurology" else "neurology"
        provider_note = {
            "en": f"Also reports {other}; routed by the dominant symptom ({dom}). Consider {messages.specialty_label(alt)} review if needed.",
            "ar": f"يذكر المريض أيضاً {other_ar}؛ تم التوجيه حسب العَرَض الأبرز. يمكن النظر في مراجعة {messages.specialty_label(alt, 'ar')} عند الحاجة.",
        }
        level, citation, rule_id = "URGENT", _cite(SEC_LEVELS, Q_HEADACHE_VISION), "headache_vision"
    elif _has("fever", t) and _has("high_fever_persist", t):
        level, specialty, citation, rule_id = "URGENT", "general", _cite(SEC_LEVELS, Q_HIGH_FEVER), "high_fever"
    elif _has("wound", t) and _has("infection_signs", t):
        level, specialty, citation, rule_id = "URGENT", "general", _cite(SEC_LEVELS, Q_INFECTED_WOUND), "infected_wound"
    elif _has("chest", t) and _has("exertion", t):
        level, specialty, citation, rule_id = "URGENT", "cardiology", _cite(SEC_LEVELS, Q_CHEST_EXERTION), "chest_exertion"
    elif _has("worsening", t):
        level, specialty, citation, rule_id = "URGENT", _route(t), _cite(SEC_LEVELS, Q_WORSENING), "worsening"
    else:
        level, specialty, citation, rule_id = "ROUTINE", _route(t), _cite(SEC_LEVELS, Q_MILD), "mild_stable"

    result = TriageResult(
        level=level, specialty=specialty, citation=citation, provider_note=provider_note,
        rule_id=rule_id, base_level=level, base_citation=citation,
    )

    # 3. History that raises urgency (only otherwise-routine symptoms, +1 level).
    conditions = profile_conditions(profile)
    cond_text = normalize(", ".join(conditions))
    background: list[str] = []
    already: list[tuple[str, str]] = []
    for hr in HISTORY_RULES:
        cm = re.search(norm_pattern(hr["conditions"]), cond_text, re.IGNORECASE)
        if not cm:
            continue
        cond_name = next((c for c in conditions if re.search(norm_pattern(hr["conditions"]), normalize(c), re.IGNORECASE)), cm.group(0))
        if _symptom_matches(hr["symptom"], t):
            if result.level == "ROUTINE":
                result.history_rule = {
                    "id": hr["id"], "condition": cond_name, "from": "ROUTINE", "to": "URGENT",
                    "citation": _cite(SEC_HISTORY, hr["quote"]),
                }
                result.level = "URGENT"
                result.citation = _cite(SEC_HISTORY, hr["quote"])
                if hr["specialty"] and result.specialty in (None, "general"):
                    result.specialty = hr["specialty"]
                result.history_note = {
                    "en": f"{cond_name} raises the urgency of this symptom, so the level was raised from ROUTINE to URGENT.",
                    "ar": f"تزيد حالة {cond_name} من إلحاح هذا العَرَض، لذلك رُفع المستوى من روتيني إلى عاجل.",
                }
                return result
            already.append((cond_name, hr["quote"]))
        background.append(cond_name)
    for c in conditions:
        if c not in background:
            background.append(c)
    if already:
        names = ", ".join(c for c, _ in already)
        quotes = " ".join(q for _, q in already)
        result.history_note = {
            "en": f"Background: {names}. {quotes} The level is already {result.level}, so it stays unchanged.",
            "ar": f"خلفية صحية: {names}. هذه الحالة تزيد إلحاح هذا العَرَض، والمستوى الحالي ({messages.get('level_' + str(result.level), 'ar')}) يبقى دون تغيير.",
        }
    elif background:
        joined = ", ".join(background)
        result.history_note = {
            "en": f"Background: {joined}. No history rule raises the urgency of this symptom; listed for the doctor.",
            "ar": f"خلفية صحية: {joined}. لا توجد قاعدة في التاريخ المرضي ترفع إلحاح هذا العَرَض؛ ذُكرت للطبيب.",
        }
    return result
