"""Doctor_Directory (R6): seeded providers merged with synthetic Dubai extensions.

All areas, coordinates, extra providers and slots are SYNTHETIC (R30).
Slots = Demo_Clock start rounded up to the next half hour + offset hours.
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
from typing import Any, Iterable

from . import messages
from .slots import fmt_slot, fmt_when, round_up_half_hour, to_gst, to_iso

HOMES: dict[str, dict[str, Any]] = {
    "PAT-01": {"area": "Al Barsha", "area_ar": "البرشاء", "lat": 25.1124, "lon": 55.1960},
    "PAT-02": {"area": "Dubai Marina", "area_ar": "دبي مارينا", "lat": 25.0805, "lon": 55.1403},
    "PAT-03": {"area": "Deira", "area_ar": "ديرة", "lat": 25.2711, "lon": 55.3075},
}

SYNTHETIC_PROVIDERS: dict[str, dict[str, Any]] = {
    "PRV-01": {"name": "Dr. Nadia Farouk", "specialty": "neurology", "clinic": "Central Clinic",
               "area": "Al Quoz", "area_ar": "القوز", "lat": 25.1400, "lon": 55.2300, "plans": ["PlanA", "PlanB"], "seeded": True},
    "PRV-05": {"name": "Dr. Khalid Al Mansoori", "specialty": "neurology", "clinic": "Jumeirah Neurology Clinic",
               "area": "Jumeirah", "area_ar": "جميرا", "lat": 25.2048, "lon": 55.2420, "plans": ["PlanA"], "seeded": False},
    "PRV-06": {"name": "Dr. Rania Saleh", "specialty": "neurology", "clinic": "Barsha Neuro Clinic",
               "area": "Al Barsha", "area_ar": "البرشاء", "lat": 25.1150, "lon": 55.2000, "plans": ["PlanB"], "seeded": False},
    "PRV-03": {"name": "Dr. Salma Idris", "specialty": "ophthalmology", "clinic": "Vision Center",
               "area": "Al Barsha", "area_ar": "البرشاء", "lat": 25.1180, "lon": 55.1990, "plans": ["PlanB"], "seeded": True},
    "PRV-07": {"name": "Dr. Hamad Al Shamsi", "specialty": "ophthalmology", "clinic": "Deira Eye Clinic",
               "area": "Deira", "area_ar": "ديرة", "lat": 25.2650, "lon": 55.3100, "plans": ["PlanA"], "seeded": False},
    "PRV-04": {"name": "Dr. Mark Liu", "specialty": "general", "clinic": "Community Health",
               "area": "Dubai Marina", "area_ar": "دبي مارينا", "lat": 25.0850, "lon": 55.1450, "plans": ["PlanA", "PlanB"], "seeded": True},
    "PRV-08": {"name": "Dr. Layla Haddad", "specialty": "general", "clinic": "Barsha Family Clinic",
               "area": "Al Barsha", "area_ar": "البرشاء", "lat": 25.1100, "lon": 55.1950, "plans": ["PlanA"], "seeded": False},
    "PRV-02": {"name": "Dr. John Reeves", "specialty": "cardiology", "clinic": "Riverside Medical",
               "area": "Oud Metha", "area_ar": "عود ميثاء", "lat": 25.2350, "lon": 55.3150, "plans": ["PlanA"], "seeded": True},
}

SLOT_OFFSETS_H: dict[str, list[int]] = {
    "PRV-01": [20, 44],
    "PRV-05": [6, 30],
    "PRV-06": [2],
    "PRV-03": [3, 27],
    "PRV-07": [22],
    "PRV-04": [4, 28],
    "PRV-08": [5, 29],
    "PRV-02": [26, 50],
}

WINDOW_H = {"URGENT": 24, "ROUTINE": 14 * 24}
RADII_KM = (15.0, 30.0)


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0088
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = math.radians(lat2 - lat1), math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def _plans(v: Any) -> list[str]:
    if v is None:
        return []
    if isinstance(v, str):
        return [p.strip() for p in v.replace(";", ",").split(",") if p.strip()]
    return [str(p).strip() for p in v if str(p).strip()]


def merge(seeded_rows: Iterable[dict[str, Any]] | None) -> list[dict[str, Any]]:
    """Merge DynamoDB-style seeded rows (provider_id, name, specialty, location, insurance)
    with the synthetic extensions. Seeded name/specialty/clinic/plans win; synthetic
    area, coordinates and slot offsets are overlaid. Synthetic-only providers are added."""
    out: dict[str, dict[str, Any]] = {}
    for row in seeded_rows or []:
        pid = str(row.get("provider_id") or row.get("id") or "").strip()
        if not pid:
            continue
        syn = SYNTHETIC_PROVIDERS.get(pid, {})
        plans = _plans(row.get("insurance", row.get("plans"))) or list(syn.get("plans", []))
        out[pid] = {
            "provider_id": pid,
            "name": row.get("name") or syn.get("name", pid),
            "specialty": str(row.get("specialty") or syn.get("specialty", "")).strip().lower(),
            "clinic": row.get("location") or row.get("clinic") or syn.get("clinic", ""),
            "area": syn.get("area"),
            "area_ar": syn.get("area_ar"),
            "lat": syn.get("lat"),
            "lon": syn.get("lon"),
            "plans": plans,
            "slot_offsets_h": list(SLOT_OFFSETS_H.get(pid, [])),
            "source": "seeded+synthetic" if syn else "seeded",
        }
    for pid, syn in SYNTHETIC_PROVIDERS.items():
        if pid in out:
            continue
        out[pid] = {
            "provider_id": pid,
            "name": syn["name"],
            "specialty": syn["specialty"],
            "clinic": syn["clinic"],
            "area": syn["area"],
            "area_ar": syn["area_ar"],
            "lat": syn["lat"],
            "lon": syn["lon"],
            "plans": list(syn["plans"]),
            "slot_offsets_h": list(SLOT_OFFSETS_H.get(pid, [])),
            "source": "synthetic",
        }
    return list(out.values())


def provider_slots(provider: dict[str, Any], clock_start: datetime) -> list[datetime]:
    start = round_up_half_hour(clock_start)
    return [start + timedelta(hours=h) for h in provider.get("slot_offsets_h", [])]


def option_id(provider_id: str, slot: datetime) -> str:
    return f"{provider_id}@{to_iso(slot)}"


@dataclass
class SearchResult:
    options: list[dict[str, Any]]
    radius_km: float
    widened: bool
    fallback_note: dict[str, str] | None = None
    specialty: str | None = None
    level: str | None = None
    gp_fallback: bool = False
    specialist_earliest: dict[str, Any] | None = None
    widened_note: dict[str, str] | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def card_data(self, lang: str = "en") -> dict[str, Any]:
        """Data for the `options` card (design.md), flattened to ``lang``."""
        pick = (lambda d: d.get(lang, d.get("en")) if d else None)  # noqa: E731
        return {
            "specialty": self.specialty,
            "specialty_label": messages.specialty_label(self.specialty, lang),
            "urgency": self.level,
            "radius_km": self.radius_km,
            "widened": self.widened,
            "widened_note": pick(self.widened_note),
            "fallback_note": pick(self.fallback_note),
            "options": [
                {
                    "option_id": o["option_id"],
                    "doctor": o["doctor"],
                    "clinic": o["clinic"],
                    "area": o["area_ar"] if lang == "ar" and o.get("area_ar") else o["area"],
                    "distance_km": o["distance_km"],
                    "in_network": o["in_network"],
                    "slot_iso": o["slot_iso"],
                    "slot_text": o["slot_text"][lang if lang in ("en", "ar") else "en"],
                    "why": o["why"][lang if lang in ("en", "ar") else "en"],
                    "specialty": o["specialty"],
                }
                for o in self.options
            ],
        }


def _home(home: dict[str, Any] | str) -> dict[str, Any]:
    if isinstance(home, str):
        return HOMES[home]
    return home


def _candidates(
    providers: list[dict[str, Any]], specialty: str, plan: str, home: dict[str, Any], radius: float,
    now: datetime, latest: datetime | None, booked: set[str], clock_start: datetime,
) -> list[dict[str, Any]]:
    """One candidate per provider: its earliest open slot (>= now, <= latest, not booked)."""
    out = []
    for p in providers:
        if p.get("specialty") != specialty or plan not in p.get("plans", []):
            continue
        if p.get("lat") is None or p.get("lon") is None:
            continue
        dist = haversine_km(home["lat"], home["lon"], p["lat"], p["lon"])
        if dist > radius:
            continue
        slots = [
            s for s in provider_slots(p, clock_start)
            if s >= now and (latest is None or s <= latest) and option_id(p["provider_id"], s) not in booked
        ]
        if not slots:
            continue
        out.append({"provider": p, "slot": min(slots), "distance_km": dist})
    out.sort(key=lambda c: (c["slot"], c["distance_km"]))
    return out


def _option(c: dict[str, Any], now: datetime) -> dict[str, Any]:
    p, slot, d = c["provider"], c["slot"], round(c["distance_km"], 1)
    return {
        "option_id": option_id(p["provider_id"], slot),
        "provider_id": p["provider_id"],
        "doctor": p["name"],
        "clinic": p["clinic"],
        "area": p.get("area"),
        "area_ar": p.get("area_ar"),
        "specialty": p["specialty"],
        "distance_km": d,
        "in_network": True,
        "slot": to_gst(slot).replace(microsecond=0),  # aware datetime, GST (not JSON-serialisable)
        "slot_iso": to_iso(slot),
        "slot_text": {"en": fmt_slot(slot, "en", now), "ar": fmt_slot(slot, "ar", now)},
        "why": {
            "en": f"Covered by your plan and available {fmt_when(slot, 'en', now)}; {d} km from your home.",
            "ar": f"مشمول بخطة تأمينك ومتاح {fmt_when(slot, 'ar', now)}، ويبعد {d} كم عن منزلك.",
        },
        "simulated": True,
    }


def search(
    providers: list[dict[str, Any]],
    specialty: str,
    plan: str,
    home: dict[str, Any] | str,
    level: str,
    now: datetime,
    booked: Iterable[str] | None = None,
    clock_start: datetime | None = None,
    max_options: int = 3,
) -> SearchResult:
    """R6 search. Hard filters: specialty, plan (in-network), slot inside the Slot_Window,
    not before ``now``, not booked. Radius 15 km, then 30 km. Order: covered, earliest, proximity.
    ``clock_start`` is the Demo_Clock start the slot offsets are relative to (defaults to ``now``)."""
    now = to_gst(now)
    clock_start = to_gst(clock_start) if clock_start else now
    booked_set = set(booked or [])
    h = _home(home)
    spec = (specialty or "general").strip().lower()
    spec_en, spec_ar = messages.specialty_label(spec, "en"), messages.specialty_label(spec, "ar")

    if level == "EMERGENCY":
        return SearchResult(
            options=[], radius_km=0.0, widened=False, specialty=spec, level=level,
            fallback_note={"en": messages.get("emergency_body", "en"), "ar": messages.get("emergency_body", "ar")},
        )
    window_h = WINDOW_H.get(level, WINDOW_H["ROUTINE"])
    latest = now + timedelta(hours=window_h)
    win_en, win_ar = messages.get(f"window_{level}", "en"), messages.get(f"window_{level}", "ar")

    def run(sp: str) -> tuple[list[dict[str, Any]], float, bool]:
        for i, radius in enumerate(RADII_KM):
            cands = _candidates(providers, sp, plan, h, radius, now, latest, booked_set, clock_start)
            if cands:
                return cands, radius, i > 0
        return [], RADII_KM[-1], True

    cands, radius, widened = run(spec)
    if cands:
        return SearchResult(
            options=[_option(c, now) for c in cands[:max_options]],
            radius_km=radius, widened=widened, specialty=spec, level=level,
            widened_note=(
                {
                    "en": f"No match within {int(RADII_KM[0])} km, so the search was widened to {int(radius)} km.",
                    "ar": f"لم يُعثر على طبيب مناسب ضمن {int(RADII_KM[0])} كم، لذلك وُسّع نطاق البحث إلى {int(radius)} كم.",
                }
                if widened else None
            ),
        )

    # GP fallback when no in-network specialist within 30 km has a slot in the window (R6.8).
    if spec != "general":
        gp, gp_radius, gp_widened = run("general")
        late = _candidates(providers, spec, plan, h, RADII_KM[-1], now, None, booked_set, clock_start)
        earliest = _option(late[0], now) if late else None
        if gp:
            if earliest:
                note = {
                    "en": (
                        f"No in-network {spec_en} specialist within {int(RADII_KM[-1])} km has a slot {win_en}. "
                        f"The earliest in-network {spec_en} slot is {fmt_when(late[0]['slot'], 'en', now)} with {earliest['doctor']}. "
                        f"A general practitioner can see you {win_en} and refer you."
                    ),
                    "ar": (
                        f"لا يوجد أخصائي في {spec_ar} ضمن شبكة تأمينك وفي نطاق {int(RADII_KM[-1])} كم لديه موعد {win_ar}. "
                        f"أقرب موعد لدى أخصائي {spec_ar} ضمن الشبكة هو {fmt_when(late[0]['slot'], 'ar', now)} مع {earliest['doctor']}. "
                        f"يمكن لطبيب عام أن يراك {win_ar} وأن يحيلك إلى الأخصائي."
                    ),
                }
            else:
                note = {
                    "en": (
                        f"No in-network {spec_en} specialist was found within {int(RADII_KM[-1])} km. "
                        f"A general practitioner can see you {win_en} and refer you if needed."
                    ),
                    "ar": (
                        f"لم يُعثر على أخصائي في {spec_ar} ضمن شبكة تأمينك في نطاق {int(RADII_KM[-1])} كم. "
                        f"يمكن لطبيب عام أن يراك {win_ar} وأن يحيلك عند الحاجة."
                    ),
                }
            return SearchResult(
                options=[_option(c, now) for c in gp[:max_options]],
                radius_km=gp_radius, widened=gp_widened, specialty=spec, level=level,
                gp_fallback=True, specialist_earliest=earliest, fallback_note=note,
            )

    return SearchResult(
        options=[], radius_km=RADII_KM[-1], widened=True, specialty=spec, level=level,
        fallback_note={
            "en": (
                f"No in-network doctor with a slot {win_en} was found within {int(RADII_KM[-1])} km. "
                "Please contact your insurer for help finding a covered doctor. Nothing has been booked."
            ),
            "ar": (
                f"لم يُعثر على طبيب ضمن شبكة تأمينك لديه موعد {win_ar} في نطاق {int(RADII_KM[-1])} كم. "
                "يُرجى التواصل مع شركة التأمين للمساعدة في إيجاد طبيب مشمول. لم يتم حجز أي موعد."
            ),
        },
    )
