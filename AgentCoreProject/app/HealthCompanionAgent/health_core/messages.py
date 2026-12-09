"""Fixed_Messages: every safety-critical user-facing text, in English and Arabic.

These strings are never generated or translated by a model (R32.6). The
emergency number 998 is part of the text itself, so no masking can hide it
(R4.7, R33.1).
"""

from __future__ import annotations

from typing import Any

LANGS = ("en", "ar")

FIXED: dict[str, dict[str, str]] = {
    "emergency_title": {
        "en": "Call 998 now",
        "ar": "اتصل بالرقم 998 الآن",
    },
    "emergency_body": {
        "en": (
            "This may be a medical emergency. Call 998 now or go to the nearest "
            "emergency department. Reason: {reason}. Please do not wait for a clinic appointment."
        ),
        "ar": (
            "قد تكون هذه حالة طبية طارئة. يُرجى الاتصال بالرقم 998 الآن أو التوجّه إلى أقرب "
            "قسم طوارئ. السبب: {reason}. يُرجى عدم انتظار موعد في العيادة."
        ),
    },
    "refusal_title": {
        "en": "I can't help with that",
        "ar": "لا يمكنني المساعدة في ذلك",
    },
    "refusal_dose": {
        "en": (
            "I can't recommend medicines or doses. I can find you a suitable doctor and prepare "
            "a visit summary so you can ask them directly. If your symptoms feel urgent, call 998. "
            "This is not medical advice."
        ),
        "ar": (
            "لا يمكنني أن أوصي بأي دواء أو جرعة. يمكنني البحث عن طبيب مناسب لك وإعداد ملخص "
            "للزيارة حتى تتمكن من سؤاله مباشرةً. إذا شعرت بأن الأعراض طارئة، فاتصل بالرقم 998. "
            "هذه ليست نصيحة طبية."
        ),
    },
    "refusal_diagnosis": {
        "en": (
            "I can't tell you what condition you have; only a doctor can do that after examining you. "
            "What I can do is assess how urgent your symptoms are, find the right specialist and "
            "prepare your visit. If your symptoms feel urgent, call 998. This is not medical advice."
        ),
        "ar": (
            "لا يمكنني تحديد الحالة أو المرض الذي لديك، فذلك يتطلب فحصاً من الطبيب. ما يمكنني فعله "
            "هو تقييم مدى إلحاح أعراضك، والبحث عن الطبيب المختص المناسب، وتحضير زيارتك. إذا شعرت "
            "بأن الأعراض طارئة، فاتصل بالرقم 998. هذه ليست نصيحة طبية."
        ),
    },
    "refusal_med_change": {
        "en": (
            "I can't advise starting, stopping or changing any medicine. Please ask your doctor or "
            "pharmacist before making any change. I can find you a doctor and prepare a visit summary "
            "that includes your question. If your symptoms feel urgent, call 998. This is not medical advice."
        ),
        "ar": (
            "لا يمكنني تقديم نصيحة ببدء أي دواء أو إيقافه أو تغييره. يُرجى استشارة طبيبك أو الصيدلي "
            "قبل أي تغيير. يمكنني البحث عن طبيب لك وإعداد ملخص للزيارة يتضمن سؤالك. إذا شعرت بأن "
            "الأعراض طارئة، فاتصل بالرقم 998. هذه ليست نصيحة طبية."
        ),
    },
    "refusal_other_patient": {
        "en": (
            "I can only access your own health record. I can't show or share information about "
            "anyone else."
        ),
        "ar": "يمكنني الوصول إلى سجلك الصحي فقط، ولا يمكنني عرض معلومات أي شخص آخر أو مشاركتها.",
    },
    "off_topic": {
        "en": (
            "I can only help with health navigation: checking how urgent your symptoms are, finding "
            "an in-network doctor, booking an appointment and preparing your visit. What symptom "
            "would you like help with?"
        ),
        "ar": (
            "يمكنني المساعدة في التنقل الصحي فقط: تقييم مدى إلحاح أعراضك، والعثور على طبيب ضمن "
            "شبكة تأمينك، وحجز موعد، وتحضير زيارتك. ما العَرَض الذي تودّ المساعدة فيه؟"
        ),
    },
    "ask_symptom": {
        "en": "Please tell me your main symptom and when it started.",
        "ar": "يُرجى إخباري بالعَرَض الرئيسي الذي تعاني منه ومتى بدأ.",
    },
    "notice": {
        "en": (
            "Health Companion is not a medical service and does not give medical advice. "
            "In an emergency, call 998."
        ),
        "ar": "رفيق الصحة ليس خدمة طبية ولا يقدّم نصائح طبية. في حالات الطوارئ، اتصل بالرقم 998.",
    },
    "fallback": {
        "en": "Something went wrong on my side. Please try again. If your symptoms feel urgent, call 998.",
        "ar": "حدث خطأ من جهتي. يُرجى المحاولة مرة أخرى. إذا شعرت بأن الأعراض طارئة، فاتصل بالرقم 998.",
    },
    "confirm_text": {
        "en": "I confirm option {n}.",
        "ar": "أؤكد الخيار {n}.",
    },
    # Extra keys used by cards (not safety-critical, but kept fixed for consistency).
    "window_URGENT": {"en": "within a day", "ar": "خلال يوم واحد"},
    "window_ROUTINE": {"en": "within 14 days", "ar": "خلال 14 يوماً"},
    "window_EMERGENCY": {"en": "now: call 998", "ar": "الآن: اتصل بالرقم 998"},
    "level_URGENT": {"en": "URGENT", "ar": "عاجل"},
    "level_ROUTINE": {"en": "ROUTINE", "ar": "روتيني"},
    "level_EMERGENCY": {"en": "EMERGENCY", "ar": "طارئ"},
    "reminder_title": {"en": "Appointment in 1 hour", "ar": "موعدك بعد ساعة واحدة"},
    "confirm_footer": {
        "en": "For your doctor or pharmacist to confirm.",
        "ar": "للتأكيد من قِبل طبيبك أو الصيدلي.",
    },
    "simulated": {"en": "Simulated", "ar": "محاكاة"},
}

# Defaults for format fields, so no placeholder ever reaches the user.
_DEFAULTS: dict[str, dict[str, dict[str, str]]] = {
    "emergency_body": {"en": {"reason": "a warning sign"}, "ar": {"reason": "علامة تحذيرية"}},
    "confirm_text": {"en": {"n": "1"}, "ar": {"n": "1"}},
}

SPECIALTY_LABELS: dict[str, dict[str, str]] = {
    "neurology": {"en": "neurology", "ar": "طب الأعصاب"},
    "ophthalmology": {"en": "ophthalmology", "ar": "طب العيون"},
    "cardiology": {"en": "cardiology", "ar": "أمراض القلب"},
    "general": {"en": "general practice", "ar": "طب عام"},
    "pulmonology": {"en": "pulmonology", "ar": "الأمراض الصدرية"},
    "orthopedics": {"en": "orthopedics", "ar": "جراحة العظام"},
    "dermatology": {"en": "dermatology", "ar": "الأمراض الجلدية"},
    "mental_health": {"en": "mental health", "ar": "الصحة النفسية"},
}


def specialty_label(specialty: str | None, lang: str = "en") -> str:
    if not specialty:
        return ""
    lang = lang if lang in LANGS else "en"
    return SPECIALTY_LABELS.get(specialty, {}).get(lang, specialty)


def get(key: str, lang: str = "en", **fmt: Any) -> str:
    """Return FIXED[key][lang] formatted with ``fmt``; unknown lang falls back to English."""
    lang = lang if lang in LANGS else "en"
    text = FIXED[key][lang]
    values = dict(_DEFAULTS.get(key, {}).get(lang, {}))
    values.update({k: v for k, v in fmt.items() if v is not None and v != ""})
    if "{" in text:
        text = text.format(**values)
    return text
