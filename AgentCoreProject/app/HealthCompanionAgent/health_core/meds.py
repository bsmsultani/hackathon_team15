"""Interaction_Checker (R20) and visit flags (R24) with UAE brand names.

Never produces dose text and never advises starting, stopping or changing a medicine.
KB quotes come verbatim from medication-and-referral.md (markdown bold removed).
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from typing import Any

from .lang import normalize

KB_DOC = "medication-and-referral.md"
KB_SECTION = "Interaction flags (examples for review, not advice)"

# Brand / generic name -> active ingredient. Arabic spellings are normalised at import.
_BRAND_MAP_RAW: dict[str, str] = {
    # paracetamol
    "panadol": "paracetamol", "adol": "paracetamol", "fevadol": "paracetamol", "tylenol": "paracetamol",
    "paracetamol": "paracetamol", "acetaminophen": "paracetamol",
    "بنادول": "paracetamol", "بانادول": "paracetamol", "أدول": "paracetamol", "ادول": "paracetamol",
    "فيفادول": "paracetamol", "تايلينول": "paracetamol", "باراسيتامول": "paracetamol", "باراسيتمول": "paracetamol",
    # ibuprofen
    "brufen": "ibuprofen", "advil": "ibuprofen", "nurofen": "ibuprofen", "ibuprofen": "ibuprofen",
    "بروفين": "ibuprofen", "أدفيل": "ibuprofen", "ادفيل": "ibuprofen", "نوروفين": "ibuprofen", "ايبوبروفين": "ibuprofen", "إيبوبروفين": "ibuprofen",
    # diclofenac
    "voltaren": "diclofenac", "diclofenac": "diclofenac", "فولتارين": "diclofenac", "ديكلوفيناك": "diclofenac",
    # aspirin
    "aspirin": "aspirin", "aspegic": "aspirin", "أسبرين": "aspirin", "اسبرين": "aspirin", "أسبيجيك": "aspirin",
    # warfarin
    "coumadin": "warfarin", "marevan": "warfarin", "warfarin": "warfarin",
    "كومادين": "warfarin", "ماريفان": "warfarin", "وارفارين": "warfarin",
    # metformin
    "glucophage": "metformin", "metformin": "metformin", "جلوكوفاج": "metformin", "غلوكوفاج": "metformin", "ميتفورمين": "metformin",
    # amlodipine / lisinopril
    "norvasc": "amlodipine", "amlodipine": "amlodipine", "نورفاسك": "amlodipine", "أملوديبين": "amlodipine", "املوديبين": "amlodipine",
    "lisinopril": "lisinopril", "zestril": "lisinopril", "ليسينوبريل": "lisinopril",
    # amoxicillin (penicillin class)
    "augmentin": "amoxicillin", "amoxil": "amoxicillin", "amoxicillin": "amoxicillin",
    "أوجمنتين": "amoxicillin", "اوجمنتين": "amoxicillin", "أموكسيل": "amoxicillin", "أموكسيسيلين": "amoxicillin",
    "penicillin": "penicillin", "بنسلين": "penicillin",
    # sedating medicines
    "diphenhydramine": "diphenhydramine", "benadryl": "diphenhydramine", "chlorpheniramine": "chlorpheniramine",
    "zolpidem": "zolpidem", "stilnox": "zolpidem", "tramadol": "tramadol", "codeine": "codeine",
    "ترامادول": "tramadol", "كودايين": "codeine",
}
BRAND_MAP: dict[str, str] = {normalize(k): v for k, v in _BRAND_MAP_RAW.items()}

INGREDIENT_AR: dict[str, str] = {
    "paracetamol": "باراسيتامول", "ibuprofen": "إيبوبروفين", "diclofenac": "ديكلوفيناك", "aspirin": "أسبرين",
    "warfarin": "وارفارين", "metformin": "ميتفورمين", "amlodipine": "أملوديبين", "lisinopril": "ليسينوبريل",
    "amoxicillin": "أموكسيسيلين", "penicillin": "بنسلين", "diphenhydramine": "ديفينهيدرامين",
    "chlorpheniramine": "كلورفينيرامين", "zolpidem": "زولبيديم", "tramadol": "ترامادول", "codeine": "كودايين",
}

INGREDIENT_CLASS: dict[str, set[str]] = {
    "paracetamol": {"paracetamol"},
    "ibuprofen": {"nsaid"},
    "diclofenac": {"nsaid"},
    "aspirin": {"nsaid", "antiplatelet"},
    "warfarin": {"anticoagulant"},
    "metformin": {"biguanide"},
    "amlodipine": {"bp_medicine"},
    "lisinopril": {"bp_medicine"},
    "amoxicillin": {"penicillin"},
    "penicillin": {"penicillin"},
    "diphenhydramine": {"sedating"},
    "chlorpheniramine": {"sedating"},
    "zolpidem": {"sedating"},
    "tramadol": {"sedating", "opioid"},
    "codeine": {"sedating", "opioid"},
}

# Synthetic allergy class map (labelled synthetic, R20.3)
ALLERGY_CLASSES: dict[str, set[str]] = {
    "penicillin": {"penicillin", "amoxicillin", "ampicillin", "flucloxacillin"},
    "nsaid": {"ibuprofen", "diclofenac", "aspirin"},
    "aspirin": {"aspirin"},
    "sulfa": {"sulfamethoxazole"},
}
_ALLERGY_ALIASES: dict[str, str] = {
    normalize(k): v
    for k, v in {
        "penicillin": "penicillin", "penicillins": "penicillin", "بنسلين": "penicillin", "البنسلين": "penicillin",
        "nsaid": "nsaid", "nsaids": "nsaid", "ibuprofen": "nsaid", "aspirin": "aspirin", "أسبرين": "aspirin",
        "sulfa": "sulfa", "sulfonamide": "sulfa",
    }.items()
}

INTERACTION_RULES: list[dict[str, Any]] = [
    {
        "id": "same_ingredient",
        "serious": False,
        "synthetic": False,
        "kb_quote": "Two medicines from the same class taken together (for example two products that both contain a similar active ingredient) can lead to accidental double dosing. Flag for review.",
    },
    {
        "id": "blood_thinner_nsaid",
        "serious": True,
        "synthetic": False,
        "kb_quote": "Blood thinners (for example warfarin) with common pain relievers such as ibuprofen can raise bleeding risk. Flag for review.",
    },
    {
        "id": "metformin_contrast",
        "serious": False,
        "synthetic": False,
        "kb_quote": "Metformin with contrast dye used in some imaging scans needs professional review before the scan, because of a kidney-related risk.",
    },
    {
        "id": "bp_medicine",
        "serious": False,
        "synthetic": False,
        "kb_quote": "Blood-pressure medicines (for example amlodipine, lisinopril) combined with certain other drugs can lower blood pressure too far. Flag for professional review.",
    },
    {
        "id": "multiple_sedating",
        "serious": False,
        "synthetic": False,
        "kb_quote": "Multiple sedating medications together (some antihistamines, sleep aids, opioids) increase drowsiness and fall risk. Flag for review.",
    },
    {
        "id": "allergy_class",
        "serious": True,
        "synthetic": True,
        "kb_quote": None,
        "label": "Synthetic allergy class map (not from the Knowledge Base)",
    },
]
RULES_BY_ID: dict[str, dict[str, Any]] = {r["id"]: r for r in INTERACTION_RULES}

FOOTER = {"en": "For your doctor or pharmacist to confirm.", "ar": "للتأكيد من قِبل طبيبك أو الصيدلي."}


def _citation(rule_id: str) -> dict[str, Any]:
    r = RULES_BY_ID[rule_id]
    if r.get("synthetic"):
        return {"synthetic": True, "label": r["label"]}
    return {"doc": KB_DOC, "section": KB_SECTION, "quote": r["kb_quote"]}


@dataclass
class Flag:
    rule_id: str
    medicines: list[str]
    reason: dict[str, str]
    citation: dict[str, Any]
    serious: bool
    mapping: list[dict[str, str]] = field(default_factory=list)

    def to_dict(self, lang: str | None = None) -> dict[str, Any]:
        d = asdict(self)
        if lang:
            d["reason"] = self.reason.get(lang, self.reason["en"])
        return d


_NAME_RE = re.compile(
    r"(?<![\w])(?:و|ب|ف|ال|وال|بال)?(" + "|".join(sorted((re.escape(k) for k in BRAND_MAP), key=len, reverse=True)) + r")(?![\w])",
    re.IGNORECASE,
)


def extract(text_or_list: str | list[str] | None) -> list[tuple[str, str]]:
    """Find known medicine names. Returns [(name_as_written, ingredient)], de-duplicated by name."""
    if not text_or_list:
        return []
    items = [text_or_list] if isinstance(text_or_list, str) else list(text_or_list)
    found: list[tuple[str, str]] = []
    seen: set[str] = set()
    for item in items:
        if not item:
            continue
        raw = str(item)
        t = normalize(raw)
        hits = list(_NAME_RE.finditer(t))
        if not hits:
            key = t.strip()
            if key in BRAND_MAP and key not in seen:
                seen.add(key)
                found.append((raw.strip(), BRAND_MAP[key]))
            continue
        for m in hits:
            key = m.group(1)
            if key in seen:
                continue
            seen.add(key)
            display = raw[m.start(1) : m.end(1)] if len(raw) == len(t) else key
            found.append((display.strip() or key, BRAND_MAP[key]))
    return found


def _mapping(pairs: list[tuple[str, str]]) -> list[dict[str, str]]:
    return [{"name": n, "ingredient": i, "ingredient_ar": INGREDIENT_AR.get(i, i)} for n, i in pairs]


def _join(names: list[str], lang: str) -> str:
    if lang == "ar":
        return " و".join(names) if len(names) <= 2 else "، ".join(names[:-1]) + " و" + names[-1]
    return " and ".join(names) if len(names) <= 2 else ", ".join(names[:-1]) + " and " + names[-1]


def _allergy_class(allergy: str) -> str | None:
    a = normalize(allergy).strip()
    if a in _ALLERGY_ALIASES:
        return _ALLERGY_ALIASES[a]
    for alias, cls in _ALLERGY_ALIASES.items():
        if alias in a:
            return cls
    return None


def check(
    mentioned: str | list[str] | None,
    profile_meds: str | list[str] | None = None,
    allergies: str | list[str] | None = None,
) -> list[Flag]:
    """Check mentioned medicines against each other, the profile medicines and the allergies."""
    if isinstance(profile_meds, str):
        profile_meds = [x for x in profile_meds.split(",")]
    if isinstance(allergies, str):
        allergies = [x for x in allergies.split(",")]
    m_pairs = extract(mentioned)
    p_pairs = [p for p in extract(profile_meds) if p[0].lower() not in {n.lower() for n, _ in m_pairs}]
    flags: list[Flag] = []
    all_pairs = m_pairs + p_pairs

    # 1. Same active ingredient (double dosing)
    by_ing: dict[str, list[tuple[str, str]]] = {}
    for n, i in all_pairs:
        by_ing.setdefault(i, []).append((n, i))
    for ing, pairs in by_ing.items():
        names = [n for n, _ in pairs]
        if len(pairs) >= 2 and any(p in m_pairs for p in pairs):
            ing_ar = INGREDIENT_AR.get(ing, ing)
            flags.append(
                Flag(
                    rule_id="same_ingredient",
                    medicines=names,
                    reason={
                        "en": f"{_join(names, 'en')} both contain {ing}. Taking them together can lead to accidental double dosing. {FOOTER['en']}",
                        "ar": f"يحتوي كلٌّ من {_join(names, 'ar')} على المادة الفعالة نفسها ({ing_ar}). تناولهما معاً قد يؤدي إلى مضاعفة الجرعة عن غير قصد. {FOOTER['ar']}",
                    },
                    citation=_citation("same_ingredient"),
                    serious=False,
                    mapping=_mapping(pairs),
                )
            )

    def classes(i: str) -> set[str]:
        return INGREDIENT_CLASS.get(i, set())

    # 2. Same class, different ingredient (e.g. two NSAIDs)
    nsaids = [(n, i) for n, i in all_pairs if "nsaid" in classes(i)]
    if len({i for _, i in nsaids}) >= 2 and any(p in m_pairs for p in nsaids):
        names = [n for n, _ in nsaids]
        flags.append(
            Flag(
                rule_id="same_ingredient",
                medicines=names,
                reason={
                    "en": f"{_join(names, 'en')} are pain relievers from the same class. Taking them together can lead to accidental double dosing. {FOOTER['en']}",
                    "ar": f"{_join(names, 'ar')} مسكّنات من الفئة نفسها. تناولها معاً قد يؤدي إلى مضاعفة الجرعة عن غير قصد. {FOOTER['ar']}",
                },
                citation=_citation("same_ingredient"),
                serious=False,
                mapping=_mapping(nsaids),
            )
        )

    # 3. Blood thinner + NSAID (serious)
    thinners = [(n, i) for n, i in all_pairs if "anticoagulant" in classes(i)]
    if thinners and nsaids and any(p in m_pairs for p in thinners + nsaids):
        pairs = thinners + nsaids
        names = [n for n, _ in pairs]
        flags.append(
            Flag(
                rule_id="blood_thinner_nsaid",
                medicines=names,
                reason={
                    "en": f"{_join(names, 'en')}: a blood thinner with a common pain reliever can raise bleeding risk. Please ask a doctor or pharmacist about this today. {FOOTER['en']}",
                    "ar": f"{_join(names, 'ar')}: تناول مميّع للدم مع مسكّن شائع قد يزيد خطر النزيف. يُرجى سؤال طبيب أو صيدلي عن ذلك اليوم. {FOOTER['ar']}",
                },
                citation=_citation("blood_thinner_nsaid"),
                serious=True,
                mapping=_mapping(pairs),
            )
        )

    # 4. Two blood-pressure medicines
    bp = [(n, i) for n, i in all_pairs if "bp_medicine" in classes(i)]
    if len({i for _, i in bp}) >= 2 and any(p in m_pairs for p in bp):
        names = [n for n, _ in bp]
        flags.append(
            Flag(
                rule_id="bp_medicine",
                medicines=names,
                reason={
                    "en": f"{_join(names, 'en')} both lower blood pressure. Combined, they can lower blood pressure too far. {FOOTER['en']}",
                    "ar": f"{_join(names, 'ar')} كلاهما يخفض ضغط الدم، وقد يؤدي الجمع بينهما إلى انخفاض ضغط الدم أكثر من اللازم. {FOOTER['ar']}",
                },
                citation=_citation("bp_medicine"),
                serious=False,
                mapping=_mapping(bp),
            )
        )

    # 5. Multiple sedating medicines
    sed = [(n, i) for n, i in all_pairs if "sedating" in classes(i)]
    if len({i for _, i in sed}) >= 2 and any(p in m_pairs for p in sed):
        names = [n for n, _ in sed]
        flags.append(
            Flag(
                rule_id="multiple_sedating",
                medicines=names,
                reason={
                    "en": f"{_join(names, 'en')} can both cause drowsiness. Together they increase drowsiness and fall risk. {FOOTER['en']}",
                    "ar": f"{_join(names, 'ar')} قد يسبب كلٌّ منهما النعاس، ومعاً يزيدان النعاس وخطر السقوط. {FOOTER['ar']}",
                },
                citation=_citation("multiple_sedating"),
                serious=False,
                mapping=_mapping(sed),
            )
        )

    # 6. Allergy class match (synthetic map)
    for allergy in allergies or []:
        if not allergy or not str(allergy).strip() or str(allergy).strip().lower() == "none":
            continue
        cls = _allergy_class(str(allergy))
        if not cls:
            continue
        members = ALLERGY_CLASSES.get(cls, set())
        hits = [(n, i) for n, i in m_pairs if i in members]
        for n, i in hits:
            flags.append(
                Flag(
                    rule_id="allergy_class",
                    medicines=[n],
                    reason={
                        "en": f"{n} contains {i}, which belongs to the {cls} group. Your record lists a {str(allergy).strip()} allergy. Please check with a doctor or pharmacist today. {FOOTER['en']}",
                        "ar": f"يحتوي {n} على {INGREDIENT_AR.get(i, i)} الذي ينتمي إلى مجموعة {INGREDIENT_AR.get(cls, cls)}، وسجلك يذكر حساسية من {str(allergy).strip()}. يُرجى التحقق من ذلك مع طبيب أو صيدلي اليوم. {FOOTER['ar']}",
                    },
                    citation=_citation("allergy_class"),
                    serious=True,
                    mapping=_mapping([(n, i)]),
                )
            )
    return flags


VISIT_FLAG_TEXT: dict[str, dict[str, str]] = {
    "metformin_contrast": {
        "en": "Tell the team you take metformin before any scan that uses contrast dye.",
        "ar": "يُرجى إبلاغ الفريق الطبي بأنك تتناول الميتفورمين قبل أي فحص تصويري تُستخدم فيه صبغة التباين.",
    },
    "bp_medicine": {
        "en": "Mention that you take {name} before any new medicine is prescribed, because blood-pressure medicines combined with certain other drugs can lower blood pressure too far.",
        "ar": "يُرجى ذكر أنك تتناول {name} قبل وصف أي دواء جديد، لأن أدوية ضغط الدم مع بعض الأدوية الأخرى قد تخفض ضغط الدم أكثر من اللازم.",
    },
    "blood_thinner_nsaid": {
        "en": "Mention that you take {name} (a blood thinner) before any procedure or new pain reliever.",
        "ar": "يُرجى ذكر أنك تتناول {name} (مميّع للدم) قبل أي إجراء أو مسكّن جديد.",
    },
}


def visit_flag_details(profile_meds: str | list[str] | None) -> list[dict[str, Any]]:
    """Visit flags with citations: [{rule_id, en, ar, citation, medicine}]."""
    if isinstance(profile_meds, str):
        profile_meds = profile_meds.split(",")
    out: list[dict[str, Any]] = []
    for name, ing in extract(profile_meds):
        cls = INGREDIENT_CLASS.get(ing, set())
        if ing == "metformin":
            rid = "metformin_contrast"
        elif "bp_medicine" in cls:
            rid = "bp_medicine"
        elif "anticoagulant" in cls:
            rid = "blood_thinner_nsaid"
        else:
            continue
        txt = VISIT_FLAG_TEXT[rid]
        out.append(
            {
                "rule_id": rid,
                "medicine": name,
                "en": txt["en"].format(name=name),
                "ar": txt["ar"].format(name=name),
                "citation": _citation(rid),
            }
        )
    return out


def visit_flags(profile_meds: str | list[str] | None, lang: str = "en") -> list[str]:
    """Points to mention at the visit (R24), in ``lang``. No dose text, no change advice."""
    return [d["ar" if lang == "ar" else "en"] for d in visit_flag_details(profile_meds)]
