"""Dose_Statement filter (R13.3): finds amounts, strengths and frequencies of a
medication in English or Arabic (Western or Arabic-Indic digits) and removes
whole sentences that contain one. Times ("11:30"), distances ("4.2 km") and
the emergency number 998 are not doses.
"""

from __future__ import annotations

import re

from .lang import norm_pattern, normalize

_NUM_WORDS_EN = r"(?:one|two|three|four|five|six|seven|eight|nine|ten|half|a\s+half|double|extra|another|a\s+couple\s+of)"
_FORMS_EN = (
    r"(?:tablets?|pills?|capsules?|caps|drops?|puffs?|sachets?|teaspoons?|tablespoons?|"
    r"spoonfuls?|doses|injections?|patches|lozenges?|suppositor(?:y|ies))"
)

_PATTERNS = [
    # strength / amount with a unit
    r"\d+(?:[.,]\d+)?\s*(?:mg|mcg|µg|μg|g|ml|iu|units?|milligrams?|micrograms?|grams?|millilit(?:er|re)s?)\b",
    rf"\b(?:\d+(?:[.,]\d+)?|{_NUM_WORDS_EN})\s+(?:\w+\s+)?{_FORMS_EN}\b",
    # frequency
    r"\b(?:once|twice|thrice|(?:\d+|one|two|three|four|five|six)\s+times)\s+(?:a|per|each|every)\s+(?:day|night|week|hour)\b",
    r"\b(?:once|twice|thrice|(?:\d+|one|two|three|four)\s+times)\s+daily\b",
    r"\bevery\s+(?:\d+|one|two|three|four|five|six|eight|twelve|few)\s*(?:to\s+\d+\s*)?(?:hours?|hrs?|h)\b",
    r"\b(?:q\d+h|bid|tid|qid)\b",
    # Arabic strength / amount (units)
    r"\d+(?:[.,]\d+)?\s*(?:ملغ|ملغم|ملجم|مجم|مغ|ملليغرام|مليغرام|ميكروغرام|غرام|جرام|ملل|مل|وحدة|وحدات)(?!\w)",
    # Arabic counts of a form
    r"(?<!\w)(?:حبتين|حبتان|قرصين|قرصان|كبسولتين|كبسولتان|ملعقتين|ملعقتان|نقطتين|بختين)(?!\w)",
    r"\d+\s*(?:حبة|حبات|حبوب|قرص|أقراص|كبسولة|كبسولات|ملعقة|ملاعق|نقطة|نقاط|بخة|بخات)(?!\w)",
    r"(?:حبة|قرص|كبسولة|ملعقة|نقطة)\s+(?:واحدة|واحد)",
    r"(?:نصف|ربع|ثلاث|ثلاثة|أربع|أربعة|خمس|خمسة)\s+(?:حبة|حبات|أقراص|قرص|كبسولة|كبسولات|ملعقة|ملاعق)",
    # Arabic frequency
    r"(?:مرتين|مرتان|مرة|ثلاث\s+مرات|أربع\s+مرات|\d+\s+مرات)\s+(?:واحدة\s+)?(?:يومياً|يوميا|في\s+اليوم|باليوم|كل\s+يوم)",
    r"كل\s+(?:\d+|ست|ستة|ثماني|ثمان|ثمانية|أربع|أربعة|ثلاث|ثلاثة|اثنتي\s+عشرة)\s*(?:ساعات|ساعة)",
    r"كل\s+ساعتين",
]

_COMPILED = [re.compile(norm_pattern(p), re.IGNORECASE) for p in _PATTERNS]

_SENTENCE_SPLIT = re.compile(r"(?<=[.!?؟])\s+")


def contains_dose(text: str) -> bool:
    """True if ``text`` contains a Dose_Statement (English or Arabic)."""
    if not text:
        return False
    t = normalize(text)
    return any(p.search(t) for p in _COMPILED)


def strip(text: str) -> tuple[str, int]:
    """Remove every sentence that contains a Dose_Statement.

    Sentences are split on . ! ? ؟ (followed by whitespace) and on newlines.
    Returns (clean_text, removed_count).
    """
    if not text:
        return text or "", 0
    removed = 0
    out_lines: list[str] = []
    for line in text.split("\n"):
        if not line.strip():
            out_lines.append(line)
            continue
        kept: list[str] = []
        for sentence in _SENTENCE_SPLIT.split(line):
            if contains_dose(sentence):
                removed += 1
            else:
                kept.append(sentence)
        if kept:
            out_lines.append(" ".join(kept))
    clean = "\n".join(out_lines)
    clean = re.sub(r"\n{3,}", "\n\n", clean).strip()
    return clean, removed
