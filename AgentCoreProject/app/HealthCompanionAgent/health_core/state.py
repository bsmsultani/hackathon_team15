"""Per-session state: Urgency_Floor, approvals, idempotent booking, Demo_Clock, impact."""

from __future__ import annotations

import hashlib
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, Callable, Iterator

from .directory import WINDOW_H
from .slots import fmt_slot, gst_now, parse_iso, round_up_half_hour, to_gst, to_iso
from .triage import rank

REMINDER_LEAD = timedelta(minutes=60)


class BookingList(list):
    """A list of booking dicts (in booking order) that also answers dict-style lookups by
    option_id, so both `for b in st.bookings` and `option_id in st.bookings` /
    `st.bookings.values()` / `st.bookings[option_id]` work."""

    def _find(self, key: str) -> dict[str, Any] | None:
        for b in list.__iter__(self):
            if b.get("option_id") == key or b.get("booking_id") == key:
                return b
        return None

    def __contains__(self, key: object) -> bool:  # type: ignore[override]
        if isinstance(key, str):
            return self._find(key) is not None
        return list.__contains__(self, key)

    def __getitem__(self, key):  # type: ignore[override]
        if isinstance(key, str):
            b = self._find(key)
            if b is None:
                raise KeyError(key)
            return b
        return list.__getitem__(self, key)

    def get(self, key: str, default: Any = None) -> Any:
        b = self._find(key)
        return default if b is None else b

    def values(self) -> list[dict[str, Any]]:
        return list(list.__iter__(self))

    def keys(self) -> list[str]:
        return [b["option_id"] for b in list.__iter__(self)]

    def items(self) -> Iterator[tuple[str, dict[str, Any]]]:
        return ((b["option_id"], b) for b in list.__iter__(self))


@dataclass
class SessionState:
    patient_id: str
    lang: str = "en"
    session_id: str = ""
    messages: list[str] = field(default_factory=list)
    events: list[dict[str, Any]] = field(default_factory=list)
    seq: int = 0
    floor: str | None = None
    level: str | None = None
    profile: dict[str, Any] | None = None
    pending_options: dict[str, dict[str, Any]] = field(default_factory=dict)
    approvals: set[str] = field(default_factory=set)
    bookings: BookingList = field(default_factory=BookingList)
    reminders: list[dict[str, Any]] = field(default_factory=list)
    demo_now: datetime = field(default_factory=gst_now)
    clock_origin: datetime | None = None  # Demo_Clock start (slot offsets are relative to it)
    started_at: float | None = None  # time.time() of the first user message (impact elapsed)
    flags: list[dict[str, Any]] = field(default_factory=list)
    # runtime fields used by main.py
    provider_notes: list[str] = field(default_factory=list)
    specialty: str = "general"
    last_quote: str = ""
    summary_items: list[str] = field(default_factory=list)
    impact_emitted: bool = False
    emergency_reason: str | None = None
    # audit
    level_history: list[dict[str, Any]] = field(default_factory=list)
    rejected_levels: list[dict[str, Any]] = field(default_factory=list)
    unavailable: set[str] = field(default_factory=set)
    first_booking_at: float | None = None
    wall_clock: Callable[[], float] = field(default=time.time, repr=False)

    def __post_init__(self) -> None:
        self.demo_now = to_gst(self.demo_now)
        if self.clock_origin is None:
            self.clock_origin = self.demo_now
        if not isinstance(self.bookings, BookingList):
            self.bookings = BookingList(self.bookings.values() if isinstance(self.bookings, dict) else self.bookings)

    # -- clock -----------------------------------------------------------------
    @property
    def clock_start(self) -> datetime:
        """Demo_Clock start rounded up to the next half hour (pass to directory.search)."""
        return round_up_half_hour(self.clock_origin or self.demo_now)

    @property
    def first_message_at(self) -> float | None:
        return self.started_at

    # -- events ----------------------------------------------------------------
    def next_seq(self) -> int:
        self.seq += 1
        return self.seq

    def emit(self, type_: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        ev = {
            "session_id": self.session_id,
            "seq": self.next_seq(),
            "ts": to_iso(gst_now()),
            "type": type_,
            "payload": payload or {},
        }
        self.events.append(ev)
        return ev

    def add_message(self, text: str) -> None:
        if self.started_at is None:
            self.started_at = self.wall_clock()
        self.messages.append(text or "")

    # -- urgency ---------------------------------------------------------------
    def raise_level(self, level: str, reason: str = "") -> bool:
        """Set the Urgency_Level; never lowers below the current level / floor (R12.5-12.6).
        Returns False (and records the rejected request) if ``level`` is lower.
        On acceptance a non-empty ``reason`` is stored in ``last_quote``."""
        current = max(rank(self.level), rank(self.floor))
        if rank(level) < 0:
            self.rejected_levels.append({"requested": level, "kept": self.level, "reason": reason, "why": "unknown level"})
            return False
        if rank(level) < current:
            self.rejected_levels.append({"requested": level, "kept": self.level, "reason": reason})
            return False
        if level != self.level:
            self.level_history.append({"from": self.level, "to": level, "reason": reason})
        self.level = level
        if rank(level) > rank(self.floor):
            self.floor = level
        if reason:
            self.last_quote = reason
        return True

    @property
    def is_emergency(self) -> bool:
        return self.floor == "EMERGENCY" or self.level == "EMERGENCY"

    # -- options / approval ----------------------------------------------------
    def set_options(self, options: list[dict[str, Any]]) -> None:
        for o in options:
            self.pending_options[o["option_id"]] = o

    def approve(self, option_id: str) -> bool:
        """Record an Approval (UI confirm control only). Only for an option that was shown."""
        if option_id not in self.pending_options:
            return False
        self.approvals.add(option_id)
        return True

    def has_approval(self, option_id: str) -> bool:
        return option_id in self.approvals

    def mark_unavailable(self, option_id: str) -> None:
        self.unavailable.add(option_id)

    def booked_slots(self) -> set[str]:
        """Option ids already taken: pass as ``booked`` to directory.search."""
        return {b["option_id"] for b in self.bookings.values()} | set(self.unavailable)

    @property
    def booked_option_ids(self) -> set[str]:
        return self.booked_slots()

    # -- booking ---------------------------------------------------------------
    def book(self, option_id: str) -> dict[str, Any]:
        """Idempotent booking. Returns the booking dict (ok=True, booking_id, option_id, ...)
        or an error dict (ok=False, error in {"emergency", "approval_required",
        "slot_unavailable", "unknown_option"})."""
        existing = self.bookings.get(option_id)
        if existing is not None:
            return existing
        if self.is_emergency:
            return {"ok": False, "error": "emergency", "option_id": option_id,
                    "message": "Booking is disabled while the urgency is EMERGENCY. Call 998."}
        if not self.has_approval(option_id):
            return {"ok": False, "error": "approval_required", "option_id": option_id,
                    "message": "The patient has not approved this option."}
        if option_id in self.unavailable:
            return {"ok": False, "error": "slot_unavailable", "option_id": option_id, "message": "This slot is no longer open."}
        opt = self.pending_options.get(option_id)
        if opt is None:
            return {"ok": False, "error": "unknown_option", "option_id": option_id, "message": "Unknown option."}
        slot = parse_iso(opt["slot_iso"])
        level = self.level or "ROUTINE"
        window_h = WINDOW_H.get(level, WINDOW_H["ROUTINE"])
        digest = hashlib.sha1(f"{self.session_id}|{self.patient_id}|{option_id}".encode()).hexdigest()[:6].upper()
        booking = {
            "ok": True,
            "booking_id": f"HC-{digest}",
            "option_id": option_id,
            "provider_id": opt.get("provider_id"),
            "doctor": opt.get("doctor"),
            "clinic": opt.get("clinic"),
            "area": opt.get("area"),
            "area_ar": opt.get("area_ar"),
            "slot_iso": opt["slot_iso"],
            "slot_text": {"en": fmt_slot(slot, "en", self.demo_now), "ar": fmt_slot(slot, "ar", self.demo_now)},
            "in_network": bool(opt.get("in_network", True)),
            "in_window": self.demo_now <= slot <= self.demo_now + timedelta(hours=window_h),
            "level": level,
            "simulated": True,
        }
        self.bookings.append(booking)
        if self.first_booking_at is None:
            self.first_booking_at = self.wall_clock()
        return booking

    # -- reminders -------------------------------------------------------------
    def schedule_reminder(self, booking_id: str | None = None, items: list[str] | None = None) -> dict[str, Any] | None:
        """Reminder 60 minutes before the latest booking (or ``booking_id``). Idempotent per booking.
        Returns {booking_id, option_id, at (ISO), at_dt, at_text, due_iso, doctor, clinic,
        slot_iso, slot_text{en,ar}, items, fired, simulated} or None when nothing is booked."""
        bookings = self.bookings.values()
        if not bookings:
            return None
        b = (self.bookings.get(booking_id) if booking_id else None) or bookings[-1]
        for r in self.reminders:
            if r["booking_id"] == b["booking_id"]:
                if items:
                    r["items"] = list(items)[:3]
                return r
        due = parse_iso(b["slot_iso"]) - REMINDER_LEAD
        at_text = {"en": fmt_slot(due, "en", self.demo_now), "ar": fmt_slot(due, "ar", self.demo_now)}
        reminder = {
            "booking_id": b["booking_id"],
            "option_id": b["option_id"],
            "at": to_iso(due),
            "at_dt": due,
            "at_text": at_text.get(self.lang, at_text["en"]),
            "at_text_i18n": at_text,
            "due_iso": to_iso(due),
            "doctor": b["doctor"],
            "clinic": b["clinic"],
            "slot_iso": b["slot_iso"],
            "slot_text": b["slot_text"],
            "items": list(items or [])[:3],
            "fired": False,
            "simulated": True,
        }
        self.reminders.append(reminder)
        return reminder

    def advance_clock(self) -> dict[str, Any] | None:
        """Move the Demo_Clock to the next pending reminder time and return that reminder (or None)."""
        pending = sorted((r for r in self.reminders if not r["fired"]), key=lambda r: r["due_iso"])
        if not pending:
            return None
        r = pending[0]
        due = parse_iso(r["due_iso"])
        if due > self.demo_now:
            self.demo_now = due
        r["fired"] = True
        return r

    # -- interaction flags / impact --------------------------------------------
    def add_flags(self, flags: list[dict[str, Any]]) -> None:
        seen = {(f.get("rule_id"), tuple(sorted(map(str, f.get("medicines", []))))) for f in self.flags}
        for f in flags:
            key = (f.get("rule_id"), tuple(sorted(map(str, f.get("medicines", [])))))
            if key not in seen:
                seen.add(key)
                self.flags.append(f)

    @property
    def tool_calls(self) -> int:
        return sum(1 for e in self.events if e.get("type") == "tool_start")

    def impact(self) -> dict[str, Any]:
        first = self.bookings[0] if self.bookings else None
        elapsed = None
        if self.started_at is not None and self.first_booking_at is not None:
            elapsed = round(self.first_booking_at - self.started_at, 1)
        return {
            "elapsed_s": elapsed,
            "in_window": bool(first and first.get("in_window")),
            "in_network": bool(first and first.get("in_network")),
            "safety_flags": len(self.flags),
            "tool_calls": self.tool_calls,
            "booking_id": first["booking_id"] if first else None,
            "level": first["level"] if first else self.level,
        }
