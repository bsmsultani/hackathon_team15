"""Gulf Standard Time helpers (R33.2). GST is a fixed UTC+4 offset (no DST)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

GST = timezone(timedelta(hours=4), "GST")

_WEEKDAYS_EN = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
_WEEKDAYS_AR = ("الاثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة", "السبت", "الأحد")
_MONTHS_EN = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
_MONTHS_AR = (
    "يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو",
    "يوليو", "أغسطس", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر",
)


def gst_now() -> datetime:
    return datetime.now(GST)


def to_gst(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=GST)
    return dt.astimezone(GST)


def to_iso(dt: datetime) -> str:
    return to_gst(dt).replace(microsecond=0).isoformat()


def parse_iso(s: str) -> datetime:
    return to_gst(datetime.fromisoformat(s))


def round_up_half_hour(dt: datetime) -> datetime:
    """Round up to the next :00 or :30 (unchanged if already exactly on one)."""
    dt = to_gst(dt)
    base = dt.replace(second=0, microsecond=0)
    if dt == base and base.minute % 30 == 0:
        return base
    add = 30 - (base.minute % 30)
    return base + timedelta(minutes=add)


def _day_word(dt: datetime, lang: str, now: datetime) -> str | None:
    delta = (to_gst(dt).date() - to_gst(now).date()).days
    if delta == 0:
        return "اليوم" if lang == "ar" else "Today"
    if delta == 1:
        return "غداً" if lang == "ar" else "Tomorrow"
    return None


def fmt_slot(dt: datetime, lang: str = "en", now: datetime | None = None) -> str:
    """"Today 17:30", "Tomorrow 11:30", "Thu 10 Dec 11:30" (Arabic: "اليوم"، "غداً"، "الخميس 10 ديسمبر")."""
    dt = to_gst(dt)
    now = to_gst(now) if now else gst_now()
    hm = dt.strftime("%H:%M")
    word = _day_word(dt, lang, now)
    if word:
        return f"{word} {hm}"
    if lang == "ar":
        return f"{_WEEKDAYS_AR[dt.weekday()]} {dt.day} {_MONTHS_AR[dt.month - 1]} {hm}"
    return f"{_WEEKDAYS_EN[dt.weekday()]} {dt.day} {_MONTHS_EN[dt.month - 1]} {hm}"


def fmt_when(dt: datetime, lang: str = "en", now: datetime | None = None) -> str:
    """Phrase for a sentence: "today at 17:30", "tomorrow at 11:30", "on Thu 10 Dec at 11:30"."""
    dt = to_gst(dt)
    now = to_gst(now) if now else gst_now()
    hm = dt.strftime("%H:%M")
    word = _day_word(dt, lang, now)
    if lang == "ar":
        if word:
            return f"{word} الساعة {hm}"
        return f"يوم {_WEEKDAYS_AR[dt.weekday()]} {dt.day} {_MONTHS_AR[dt.month - 1]} الساعة {hm}"
    if word:
        return f"{word.lower()} at {hm}"
    return f"on {_WEEKDAYS_EN[dt.weekday()]} {dt.day} {_MONTHS_EN[dt.month - 1]} at {hm}"
