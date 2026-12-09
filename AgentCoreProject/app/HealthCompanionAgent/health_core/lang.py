"""Language helpers: script detection and Arabic/English text normalisation.

All rule patterns in health_core are matched against ``normalize(text)``.
Arabic patterns are written in ordinary Arabic and passed through
``norm_pattern`` at import, so both sides use the same letter forms.
"""

from __future__ import annotations

import re

_ARABIC_SCRIPT = re.compile(r"[؀-ۿݐ-ݿࢠ-ࣿﭐ-﷿ﹰ-﻿]")

# Arabic-Indic (U+0660..0669) and Extended/Persian (U+06F0..06F9) digits to 0-9.
_DIGITS = {ord(c): str(i) for i, c in enumerate("٠١٢٣٤٥٦٧٨٩")}
_DIGITS.update({ord(c): str(i) for i, c in enumerate("۰۱۲۳۴۵۶۷۸۹")})

# Tashkeel (harakat, tanween, shadda, sukun, dagger alef, Quranic marks) and tatweel.
_DIACRITICS = re.compile(r"[ؐ-ًؚ-ٰٟۖ-ۭـ]")

_LETTERS = str.maketrans(
    {
        "أ": "ا",
        "إ": "ا",
        "آ": "ا",
        "ٱ": "ا",
        "ى": "ي",
        "ة": "ه",
        "ؤ": "و",
        "ئ": "ي",
        "٫": ".",  # Arabic decimal separator
        "٬": ",",  # Arabic thousands separator
        "’": "'",
        "‘": "'",
        "‏": "",  # RLM
        "‎": "",  # LRM
    }
)


def detect(text: str) -> str:
    """Return "ar" if any Arabic script is present, else "en"."""
    return "ar" if _ARABIC_SCRIPT.search(text or "") else "en"


def _arabic_forms(text: str) -> str:
    text = _DIACRITICS.sub("", text)
    return text.translate(_DIGITS).translate(_LETTERS)


def normalize(text: str) -> str:
    """Lower-case; Arabic-Indic/Persian digits to 0-9; strip tashkeel and tatweel;
    unify alef forms to ا, ى to ي, ة to ه, ؤ to و and ئ to ي."""
    if not text:
        return ""
    return _arabic_forms(text).lower()


def norm_pattern(pattern: str) -> str:
    """Normalise the Arabic letters of a regex pattern without lower-casing it
    (so escapes such as \\S or \\W keep their meaning)."""
    return _arabic_forms(pattern)


def compile_patterns(patterns: list[str] | tuple[str, ...], flags: int = 0) -> list[re.Pattern[str]]:
    return [re.compile(norm_pattern(p), flags | re.IGNORECASE) for p in patterns]
