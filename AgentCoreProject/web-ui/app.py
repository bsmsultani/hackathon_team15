"""
Health Companion | رفيق الصحة: demo web UI (Journey_Panel, Trace_Panel, Presenter_Panel).

Bilingual (English / Arabic, right-to-left) Streamlit front end for the Health
Companion AgentCore Runtime. It renders the runtime's Event stream live: chat,
cards (profile, urgency, emergency, warning, options, booking, summary,
doctor_summary, reminder, refusal, impact) and a technical trace.

Security model (kept from the workshop kit):
- Sign-in with Amazon Cognito (USER_PASSWORD_AUTH, public client, no secret).
- The access token is verified with Cognito GetUser before EVERY agent call
  (prompts and actions). Missing, expired or forged tokens fail closed.
- The patient id is resolved ONLY from the verified email attribute through
  the `patients` map in web_config.json, never from the model or user input.
  An email that is not in the map cannot reach the agent.
- The agent is called with your local AWS credentials (SigV4), so bind the
  app to 127.0.0.1 only.
- All dynamic text is HTML-escaped before it is rendered.

Configuration: web_config.json next to this file (or WEB_CONFIG=path):
    {"client_id": "...", "runtime_arn": "...",
     "local_url": "http://127.0.0.1:8080/invocations",   (optional)
     "patients": {"<email lowercased>": "PAT-01", ...},
     "patient_langs": {"PAT-01": "ar", "PAT-02": "en", "PAT-03": "ar"}}
If "local_url" is set, the payload is POSTed to that local agent server (loopback
hosts only) and the SSE response is streamed; otherwise boto3
invoke_agent_runtime is used against runtime_arn.
Optional keys: "region" (default: from the runtime ARN, else AWS_REGION, else us-west-2).

Run:
    python -m streamlit run web-ui/app.py --server.address 127.0.0.1 --server.port 8501
Offline mock (no Cognito, no AWS, canned Aisha Reference_Flow):
    HC_MOCK=1 python -m streamlit run web-ui/app.py --server.address 127.0.0.1 --server.port 8502
"""

import html
import ipaddress
import json
import os
import re
import time
import urllib.error
import urllib.request
import uuid
from datetime import datetime, timedelta, timezone
from urllib.parse import urlparse

import boto3
import streamlit as st
from botocore.config import Config as BotoConfig

MOCK = os.environ.get("HC_MOCK", "").strip() == "1"
GST = timezone(timedelta(hours=4))
APP_DIR = os.path.dirname(os.path.abspath(__file__))
PANEL_HEIGHT = int(os.environ.get("HC_PANEL_HEIGHT", "640"))
DEFAULT_PATIENT_LANGS = {"PAT-01": "ar", "PAT-02": "en", "PAT-03": "ar"}
APP_NAME = "Health Companion | رفيق الصحة"

# ---------------------------------------------------------------------------
# Labels (EN / AR)
# ---------------------------------------------------------------------------
LABELS = {
    "patient": ("Patient", "المريض"),
    "plan": ("Plan", "الخطة"),
    "welcome": (
        "Hello. Tell me your symptoms and I will help you reach the right care.",
        "مرحباً. أخبرني بأعراضك وسأساعدك في الوصول إلى الرعاية المناسبة.",
    ),
    "input": ("Describe your symptoms", "صف أعراضك"),
    "you": ("You", "أنت"),
    "bot": ("Health Companion", "رفيق الصحة"),
    "working": ("Working…", "جارٍ العمل…"),
    "error": ("Something went wrong", "حدث خطأ"),
    "step": ("Step", "الخطوة"),
    "none": ("None", "لا يوجد"),
    "yes": ("Yes", "نعم"),
    "no": ("No", "لا"),
    "source": ("Source", "المصدر"),
    # profile
    "profile": ("Your health profile", "ملفك الصحي"),
    "conditions": ("Conditions", "الحالات المرضية"),
    "medications": ("Medications", "الأدوية"),
    "allergies": ("Allergies", "الحساسية"),
    "insurance": ("Insurance plan", "خطة التأمين"),
    "home_area": ("Home area", "منطقة السكن"),
    # urgency
    "urgency": ("Urgency", "درجة الاستعجال"),
    "EMERGENCY": ("EMERGENCY", "طارئ"),
    "URGENT": ("URGENT", "عاجل"),
    "ROUTINE": ("ROUTINE", "روتيني"),
    "window": ("When to be seen", "متى تجب المراجعة"),
    "specialty": ("Specialty", "التخصص"),
    "provider_note": ("Note", "ملاحظة"),
    "history_note": ("Your history", "تاريخك الصحي"),
    # emergency
    "call_now": ("Call now", "اتصل الآن"),
    # warning
    "warning": ("Medication safety check", "فحص سلامة الأدوية"),
    "serious": ("SERIOUS", "خطير"),
    "caution": ("CAUTION", "تنبيه"),
    "same_as": ("Brand to ingredient", "الاسم التجاري والمادة الفعالة"),
    # options
    "options": ("Appointment options", "خيارات المواعيد"),
    "synthetic": ("Synthetic directory", "دليل تجريبي"),
    "radius": ("Search radius", "نطاق البحث"),
    "widened": ("Search widened", "تم توسيع نطاق البحث"),
    "in_network": ("In network", "ضمن شبكة التأمين"),
    "out_network": ("Out of network", "خارج شبكة التأمين"),
    "km": ("km", "كم"),
    "slot": ("Slot", "الموعد"),
    "why": ("Why", "السبب"),
    "confirm": ("Confirm", "تأكيد"),
    "confirmed": ("Approved", "تمت الموافقة"),
    "choose": (
        "Choose one option and press Confirm. Nothing is booked without your approval.",
        "اختر أحد الخيارات واضغط تأكيد. لا يتم أي حجز دون موافقتك.",
    ),
    "approved": ("You approved option", "وافقت على الخيار"),
    # booking
    "booking": ("Appointment booked", "تم حجز الموعد"),
    "simulated_booking": ("Simulated booking", "حجز تجريبي (محاكاة)"),
    "booking_id": ("Booking ID", "رقم الحجز"),
    "doctor": ("Doctor", "الطبيب"),
    "clinic": ("Clinic", "العيادة"),
    "area": ("Area", "المنطقة"),
    "time": ("Time", "الوقت"),
    # summary
    "summary": ("Visit summary", "ملخص الزيارة"),
    "main_concern": ("Main concern", "الشكوى الرئيسية"),
    "symptoms": ("Symptoms", "الأعراض"),
    "history": ("History", "التاريخ المرضي"),
    "flags": ("Safety flags", "تنبيهات السلامة"),
    "provider_notes": ("Notes for the doctor", "ملاحظات للطبيب"),
    "questions": ("Questions to ask", "أسئلة لطرحها على الطبيب"),
    "visit_flags": ("Tell the doctor", "أخبر الطبيب"),
    # doctor summary
    "doctor_summary": ("Doctor handover (SBAR)", "ملخص للطبيب (SBAR)"),
    "situation": ("Situation", "الوضع"),
    "background": ("Background", "الخلفية"),
    "assessment": ("Assessment", "التقييم"),
    "recommendation": ("Recommendation", "التوصية"),
    # reminder
    "reminder": ("Appointment reminder", "تذكير بالموعد"),
    "simulated_reminder": ("Simulated reminder", "تذكير تجريبي (محاكاة)"),
    # refusal
    "refusal": ("I can't help with that", "لا يمكنني المساعدة في ذلك"),
    # impact
    "impact": ("Measured impact", "الأثر المُقاس"),
    "elapsed": ("Message to booked appointment", "من الرسالة إلى الموعد المحجوز"),
    "in_window": ("Inside the safe window", "ضمن الإطار الزمني الآمن"),
    "covered": ("Covered by insurance", "مغطى بالتأمين"),
    "safety_flags": ("Safety flags caught", "تنبيهات سلامة تم رصدها"),
    "tool_calls": ("Tool calls", "عمليات الأدوات"),
    "today": ("Today", "اليوم"),
    "with": ("With Health Companion", "مع رفيق الصحة"),
    "seconds": ("s", "ث"),
    # sign-in (kit)
    "signin": ("Sign in", "تسجيل الدخول"),
    "email": ("Email", "البريد الإلكتروني"),
    "password": ("Password", "كلمة المرور"),
    "new_password": ("Choose a new password", "اختر كلمة مرور جديدة"),
    "set_password": ("Set password", "تعيين كلمة المرور"),
    "logout": ("Sign out", "تسجيل الخروج"),
    "config_missing": (
        "The web interface is not configured. Create web_config.json with client_id, runtime_arn and patients.",
        "واجهة الويب غير مهيأة. أنشئ الملف web_config.json مع client_id و runtime_arn و patients.",
    ),
    "session_expired": ("Your session has expired. Sign in again.", "انتهت صلاحية الجلسة. سجّل الدخول مرة أخرى."),
    "not_registered": (
        "This account is not linked to a patient record. The agent was not called.",
        "هذا الحساب غير مرتبط بسجل مريض. لم يتم الاتصال بالمساعد.",
    ),
}

NOTICE_EN = "Not a medical service. It does not replace a doctor. In an emergency call 998."
NOTICE_AR = "هذه ليست خدمة طبية ولا تغني عن الطبيب. في حالات الطوارئ اتصل بالرقم 998."


def tr(key: str, lang: str) -> str:
    pair = LABELS.get(key)
    if not pair:
        return key
    return pair[1] if lang == "ar" else pair[0]


# ---------------------------------------------------------------------------
# Safe HTML helpers (every dynamic value goes through esc)
# ---------------------------------------------------------------------------
def esc(value) -> str:
    if value is None:
        return ""
    if not isinstance(value, str):
        value = str(value)
    return (
        html.escape(value, quote=True)
        .replace("$", "&#36;")
        .replace("\r\n", "<br>")
        .replace("\n", "<br>")
    )


def bdi(value) -> str:
    """Isolate a short item (name, id, time, medicine) so it reads correctly inside RTL text."""
    return f"<bdi>{esc(value)}</bdi>"


def auto(value) -> str:
    """Free text that keeps its own direction."""
    return f'<span dir="auto">{esc(value)}</span>'


def as_list(value) -> list:
    if value is None or value == "":
        return []
    if isinstance(value, (list, tuple)):
        return [v for v in value if v not in (None, "")]
    return [value]


def item_text(item) -> str:
    if isinstance(item, dict):
        if "brand" in item and ("ingredient" in item or "generic" in item):
            return f"{item.get('brand')} → {item.get('ingredient') or item.get('generic')}"
        for key in ("name", "text", "title", "label"):
            if key in item:
                return str(item[key])
        return ", ".join(f"{k}: {v}" for k, v in item.items())
    return str(item)


def list_html(items, lang: str, free_text: bool = False) -> str:
    items = as_list(items)
    if not items:
        return f'<span class="hc-muted">{esc(tr("none", lang))}</span>'
    wrap = auto if free_text else bdi
    return '<ul class="hc-list">' + "".join(f"<li>{wrap(item_text(i))}</li>" for i in items) + "</ul>"


def inline_list(items, lang: str) -> str:
    items = as_list(items)
    if not items:
        return f'<span class="hc-muted">{esc(tr("none", lang))}</span>'
    return "، ".join(bdi(item_text(i)) for i in items) if lang == "ar" else ", ".join(bdi(item_text(i)) for i in items)


def field(label_key: str, value_html: str, lang: str) -> str:
    return f'<div class="hc-field"><span class="hc-label">{esc(tr(label_key, lang))}:</span> {value_html}</div>'


def citation_html(citation, lang: str) -> str:
    if not citation:
        return ""
    if isinstance(citation, dict):
        quote = citation.get("quote") or ""
        src = " · ".join(str(x) for x in (citation.get("doc"), citation.get("section")) if x)
        out = ""
        if quote:
            out += f'<blockquote class="hc-quote" dir="ltr" lang="en">“{esc(quote)}”'
            if src:
                out += f'<div class="hc-src">{esc(tr("source", "en"))}: <bdi>{esc(src)}</bdi></div>'
            out += "</blockquote>"
        elif src:
            out += f'<div class="hc-src">{esc(tr("source", lang))}: <bdi>{esc(src)}</bdi></div>'
        return out
    return f'<div class="hc-src">{esc(tr("source", lang))}: {auto(citation)}</div>'


def dir_of(lang: str) -> str:
    return "rtl" if lang == "ar" else "ltr"


def card_wrap(kind: str, title: str, body: str, lang: str, extra_class: str = "", badge: str = "") -> str:
    head = f'<div class="hc-card-head"><h3>{esc(title)}</h3>{badge}</div>'
    return (
        f'<div class="hc-card hc-k-{kind} {extra_class}" dir="{dir_of(lang)}" lang="{lang}" '
        f'role="region" aria-label="{esc(title)}">{head}{body}</div>'
    )


def sim_badge(key: str, lang: str) -> str:
    # Honest labelling (R30): in Arabic, keep the English word too so every judge can read it.
    text = tr(key, lang) if lang != "ar" else f'{tr(key, "ar")} · {tr(key, "en")}'
    return f'<span class="hc-badge hc-sim">{esc(text)}</span>'


def yes_no(value, lang: str) -> str:
    if value is None:
        return '<span class="hc-muted">–</span>'
    ok = bool(value)
    cls = "hc-yes" if ok else "hc-no"
    sym = "✓" if ok else "✗"
    return f'<span class="{cls}">{sym} {esc(tr("yes" if ok else "no", lang))}</span>'


def fmt_km(value) -> str:
    try:
        return f"{float(value):.1f}"
    except (TypeError, ValueError):
        return str(value or "")


def level_badge(level, lang: str, big: bool = True) -> str:
    level = str(level or "").upper()
    if level not in ("EMERGENCY", "URGENT", "ROUTINE"):
        return f'<span class="hc-level">{esc(level or "?")}</span>'
    size = "hc-level" if big else "hc-level hc-level-sm"
    text = tr(level, lang)
    if lang == "ar":
        text = f"{text} · {level}"
    return f'<span class="{size} hc-{level}" role="status">{esc(text)}</span>'


# ---------------------------------------------------------------------------
# Card renderers
# ---------------------------------------------------------------------------
def card_profile(d: dict, lang: str) -> str:
    body = (
        f'<div class="hc-big-name">{bdi(d.get("name"))}</div>'
        + field("conditions", inline_list(d.get("conditions"), lang), lang)
        + field("medications", inline_list(d.get("medications"), lang), lang)
        + field("allergies", inline_list(d.get("allergies"), lang), lang)
        + field("insurance", bdi(d.get("insurance")), lang)
        + field("home_area", bdi(d.get("home_area")), lang)
    )
    return card_wrap("profile", tr("profile", lang), body, lang)


def card_urgency(d: dict, lang: str) -> str:
    level = str(d.get("level") or "").upper()
    body = f'<div class="hc-level-row">{level_badge(level, lang)}</div>'
    if d.get("window_text"):
        body += f'<div class="hc-window">{auto(d.get("window_text"))}</div>'
    if d.get("specialty"):
        body += field("specialty", bdi(d.get("specialty")), lang)
    body += citation_html(d.get("citation"), lang)
    if d.get("history_note"):
        body += field("history_note", auto(d.get("history_note")), lang)
    if d.get("provider_note"):
        body += field("provider_note", auto(d.get("provider_note")), lang)
    extra = f"hc-border-{level}" if level in ("EMERGENCY", "URGENT", "ROUTINE") else ""
    return card_wrap("urgency", tr("urgency", lang), body, lang, extra)


def card_emergency(d: dict, lang: str) -> str:
    number = d.get("number") or "998"
    title = d.get("title") or tr("EMERGENCY", lang)
    body = (
        f'<div class="hc-level-row">{level_badge("EMERGENCY", lang)}</div>'
        f'<div class="hc-em-body">{auto(d.get("body"))}</div>'
        f'<div class="hc-em-call"><span class="hc-em-call-label">{esc(tr("call_now", lang))}</span> '
        f'<a class="hc-998" href="tel:{esc(number)}" aria-label="Call {esc(number)}"><bdi>{esc(number)}</bdi></a></div>'
    )
    if d.get("reason"):
        body += f'<div class="hc-em-reason">{auto(d.get("reason"))}</div>'
    return card_wrap("emergency", title, body, lang, "hc-emergency")


def card_warning(d: dict, lang: str) -> str:
    body = ""
    for item in as_list(d.get("items")):
        if not isinstance(item, dict):
            body += f'<div class="hc-warn-item">{auto(item)}</div>'
            continue
        serious = bool(item.get("serious"))
        tag = (
            f'<span class="hc-badge hc-serious">{esc(tr("serious", lang))}</span>'
            if serious
            else f'<span class="hc-badge hc-caution">{esc(tr("caution", lang))}</span>'
        )
        meds = " + ".join(bdi(item_text(m)) for m in as_list(item.get("medicines")))
        body += f'<div class="hc-warn-item {"hc-warn-serious" if serious else ""}">'
        body += f'<div class="hc-warn-head">{tag} <span class="hc-meds">{meds}</span></div>'
        if item.get("reason"):
            body += f'<div class="hc-warn-reason">{auto(item.get("reason"))}</div>'
        mapping = as_list(item.get("mapping"))
        if mapping:
            body += field("same_as", inline_list(mapping, lang), lang)
        body += citation_html(item.get("citation"), lang)
        body += "</div>"
    if d.get("footer"):
        body += f'<div class="hc-footer">{auto(d.get("footer"))}</div>'
    return card_wrap("warning", tr("warning", lang), body, lang)


def options_header(d: dict, lang: str) -> str:
    title = tr("options", lang)
    meta = []
    if d.get("specialty"):
        meta.append(field("specialty", bdi(d.get("specialty")), lang))
    if d.get("urgency"):
        meta.append(f'<div class="hc-field">{level_badge(d.get("urgency"), lang, big=False)}</div>')
    if d.get("radius_km") not in (None, ""):
        radius = f'{bdi(fmt_km(d.get("radius_km")) + " " + tr("km", lang))}'
        if d.get("widened"):
            radius += f' <span class="hc-badge hc-caution">{esc(tr("widened", lang))}</span>'
        meta.append(field("radius", radius, lang))
    body = '<div class="hc-meta">' + "".join(meta) + "</div>"
    if d.get("fallback_note"):
        body += f'<div class="hc-footer">{auto(d.get("fallback_note"))}</div>'
    return card_wrap("options", title, body, lang, "hc-options-head", sim_badge("synthetic", lang))


def option_html(opt: dict, lang: str, index: int) -> str:
    in_net = opt.get("in_network")
    net = (
        f'<span class="hc-badge hc-in">✓ {esc(tr("in_network", lang))}</span>'
        if in_net
        else f'<span class="hc-badge hc-out">✗ {esc(tr("out_network", lang))}</span>'
    )
    dist = ""
    if opt.get("distance_km") not in (None, ""):
        dist = f' · <bdi>{esc(fmt_km(opt.get("distance_km")))} {esc(tr("km", lang))}</bdi>'
    body = (
        f'<div class="hc-opt-head"><span class="hc-opt-n">{index}</span>'
        f'<span class="hc-doc">{bdi(opt.get("doctor"))}</span> {net}</div>'
        f'<div class="hc-opt-place">{bdi(opt.get("clinic"))} · {bdi(opt.get("area"))}{dist}</div>'
        f'<div class="hc-slot">{esc(tr("slot", lang))}: {bdi(opt.get("slot_text") or opt.get("slot_iso"))}</div>'
    )
    if opt.get("why"):
        body += f'<div class="hc-why"><span class="hc-label">{esc(tr("why", lang))}:</span> {auto(opt.get("why"))}</div>'
    return (
        f'<div class="hc-card hc-option" dir="{dir_of(lang)}" lang="{lang}" role="group" '
        f'aria-label="{esc(tr("options", lang))} {index}">{body}</div>'
    )


def card_options_static(d: dict, lang: str) -> str:
    out = options_header(d, lang)
    for i, opt in enumerate([o for o in as_list(d.get("options")) if isinstance(o, dict)], start=1):
        out += option_html(opt, lang, i)
    return out


def card_booking(d: dict, lang: str) -> str:
    body = (
        f'<div class="hc-big-name">{bdi(d.get("doctor"))}</div>'
        + field("clinic", f'{bdi(d.get("clinic"))} · {bdi(d.get("area"))}', lang)
        + field("time", f'<span class="hc-strong">{bdi(d.get("slot_text") or d.get("slot_iso"))}</span>', lang)
        + field("booking_id", f'<code>{bdi(d.get("booking_id"))}</code>', lang)
    )
    return card_wrap("booking", tr("booking", lang), body, lang, "hc-booking", sim_badge("simulated_booking", lang))


def card_summary(d: dict, lang: str) -> str:
    body = ""
    if d.get("main_concern"):
        body += field("main_concern", auto(d.get("main_concern")), lang)
    if d.get("symptoms"):
        sym = d.get("symptoms")
        body += field("symptoms", auto(sym) if isinstance(sym, str) else inline_list(sym, lang), lang)
    body += field("history", inline_list(d.get("history"), lang), lang)
    body += field("medications", inline_list(d.get("medications"), lang), lang)
    body += field("allergies", inline_list(d.get("allergies"), lang), lang)
    for key in ("flags", "visit_flags", "provider_notes", "questions"):
        if as_list(d.get(key)):
            body += f'<div class="hc-sub">{esc(tr(key, lang))}</div>' + list_html(d.get(key), lang, free_text=True)
    return card_wrap("summary", tr("summary", lang), body, lang)


def card_doctor_summary(d: dict, lang: str) -> str:
    body = '<dl class="hc-sbar">'
    for key in ("situation", "background", "assessment", "recommendation"):
        if d.get(key):
            body += f'<dt>{esc(tr(key, lang))}</dt><dd>{auto(d.get(key))}</dd>'
    body += "</dl>"
    return card_wrap("doctor_summary", tr("doctor_summary", lang), body, lang)


def card_reminder(d: dict, lang: str) -> str:
    body = (
        field("doctor", bdi(d.get("doctor")), lang)
        + field("clinic", bdi(d.get("clinic")), lang)
        + field("time", f'<span class="hc-strong">{bdi(d.get("slot_text"))}</span>', lang)
        + list_html(d.get("items"), lang, free_text=True)
    )
    return card_wrap("reminder", tr("reminder", lang), body, lang, "hc-reminder", sim_badge("simulated_reminder", lang))


def card_refusal(d: dict, lang: str) -> str:
    body = f'<div class="hc-refusal-body">{auto(d.get("body"))}</div>'
    return card_wrap("refusal", d.get("title") or tr("refusal", lang), body, lang, "hc-refusal")


def card_impact(d: dict, lang: str) -> str:
    flags = d.get("safety_flags")
    if isinstance(flags, (list, tuple)):
        flag_count, flag_items = len(flags), list(flags)
    else:
        flag_count, flag_items = flags, []
    elapsed = d.get("elapsed_s")
    try:
        elapsed_txt = f"{float(elapsed):.0f}"
    except (TypeError, ValueError):
        elapsed_txt = str(elapsed if elapsed is not None else "–")

    def tile(value_html: str, label_key: str, extra: str = "") -> str:
        return (
            f'<div class="hc-tile {extra}"><div class="hc-tile-v">{value_html}</div>'
            f'<div class="hc-tile-l">{esc(tr(label_key, lang))}</div></div>'
        )

    body = '<div class="hc-tiles">'
    body += tile(f'<bdi>{esc(elapsed_txt)} {esc(tr("seconds", lang))}</bdi>', "elapsed", "hc-tile-main")
    body += tile(yes_no(d.get("in_window"), lang), "in_window")
    body += tile(yes_no(d.get("in_network"), lang), "covered")
    body += tile(f"<bdi>{esc(flag_count if flag_count is not None else '–')}</bdi>", "safety_flags")
    body += tile(f'<bdi>{esc(d.get("tool_calls", "–"))}</bdi>', "tool_calls")
    body += "</div>"
    if flag_items:
        body += list_html(flag_items, lang, free_text=True)
    if d.get("today_line") or d.get("with_line"):
        body += (
            '<div class="hc-compare">'
            f'<div class="hc-today"><div class="hc-sub">{esc(tr("today", lang))}</div>{auto(d.get("today_line"))}</div>'
            f'<div class="hc-withhc"><div class="hc-sub">{esc(tr("with", lang))}</div>{auto(d.get("with_line"))}</div>'
            "</div>"
        )
    return card_wrap("impact", tr("impact", lang), body, lang, "hc-impact")


def card_generic(kind: str, d, lang: str) -> str:
    body = ""
    if isinstance(d, dict):
        for k, v in d.items():
            body += f'<div class="hc-field"><span class="hc-label">{esc(k)}:</span> {auto(item_text(v) if not isinstance(v, list) else ", ".join(item_text(x) for x in v))}</div>'
    else:
        body = auto(d)
    return card_wrap("generic", str(kind or "card"), body, lang)


CARD_RENDERERS = {
    "profile": card_profile,
    "urgency": card_urgency,
    "emergency": card_emergency,
    "warning": card_warning,
    "options": card_options_static,
    "booking": card_booking,
    "summary": card_summary,
    "doctor_summary": card_doctor_summary,
    "reminder": card_reminder,
    "refusal": card_refusal,
    "impact": card_impact,
}


def card_html(payload: dict, lang: str) -> str:
    kind = payload.get("kind")
    data = payload.get("data")
    if data is None:
        data = {}
    fn = CARD_RENDERERS.get(kind)
    if fn and isinstance(data, dict):
        return fn(data, lang)
    return card_generic(kind, data, lang)


def bubble(role: str, text, lang: str) -> str:
    who = tr("you", lang) if role == "user" else tr("bot", lang)
    return (
        f'<div class="hc-row hc-row-{role}" dir="{dir_of(lang)}">'
        f'<div class="hc-bubble hc-{role}"><div class="hc-who">{esc(who)}</div>'
        f'<div class="hc-text" dir="auto">{esc(text)}</div></div></div>'
    )


def journey_html(ev: dict, lang: str):
    etype = ev.get("type")
    p = ev.get("payload") if isinstance(ev.get("payload"), dict) else {}
    if etype == "user_message":
        return bubble("user", p.get("text", ""), lang)
    if etype == "assistant_message":
        text = p.get("text", "")
        return bubble("bot", text, lang) if str(text).strip() else None
    if etype == "card":
        return card_html(p, lang)
    if etype == "error":
        return (
            f'<div class="hc-error" role="alert" dir="{dir_of(lang)}"><b>{esc(tr("error", lang))}</b> · '
            f'{esc(tr("step", lang))}: <bdi>{esc(p.get("step"))}</bdi><div dir="auto">{esc(p.get("message"))}</div></div>'
        )
    if etype == "approval_needed":
        return f'<div class="hc-hint" dir="{dir_of(lang)}">{esc(tr("choose", lang))}</div>'
    if etype == "approval_recorded":
        return (
            f'<div class="hc-hint hc-hint-ok" dir="{dir_of(lang)}">✓ {esc(tr("approved", lang))} '
            f'<bdi>{esc(p.get("option_id"))}</bdi></div>'
        )
    return None


# ---------------------------------------------------------------------------
# Trace panel (always LTR, English)
# ---------------------------------------------------------------------------
def kind_tag(kind) -> str:
    k = str(kind or "").lower()
    if k == "agent":
        return '<span class="hc-tag hc-tag-agent">AGENT</span>'
    if k == "rule":
        return '<span class="hc-tag hc-tag-rule">RULE</span>'
    if k == "model":
        return '<span class="hc-tag hc-tag-agent" style="background:#5b3cc4;color:#fff;">2ND MODEL</span>'
    return ""


def trace_row(ev: dict) -> str:
    etype = str(ev.get("type", "?"))
    p = ev.get("payload") if isinstance(ev.get("payload"), dict) else {}
    seq = ev.get("seq")
    seq_txt = f"#{seq}" if seq is not None else "local"
    detail = ""
    cls = ""
    if etype == "tool_start":
        detail = f'{kind_tag(p.get("kind"))} <b>{esc(p.get("tool"))}</b> <span class="hc-t-dim">in:</span> {esc(p.get("input_summary"))}'
    elif etype == "tool_end":
        ok = p.get("ok", True)
        ms = p.get("ms")
        ms_txt = f'<span class="hc-t-ms">{esc(ms)} ms</span>' if ms is not None else ""
        status = '<span class="hc-t-ok">ok</span>' if ok else '<span class="hc-t-fail">FAILED</span>'
        detail = f'{kind_tag(p.get("kind"))} <b>{esc(p.get("tool"))}</b> {status} {ms_txt} <span class="hc-t-dim">out:</span> {esc(p.get("result_summary"))}'
        if not ok:
            cls = "hc-t-err"
    elif etype == "card":
        detail = f'<b>{esc(p.get("kind"))}</b> <span class="hc-t-dim">lang={esc(p.get("lang"))}</span>'
    elif etype in ("user_message", "assistant_message"):
        text = str(p.get("text", ""))
        detail = f'<span class="hc-t-dim">lang={esc(p.get("lang"))} · {len(text)} chars</span>'
    elif etype == "urgency_changed":
        detail = f'<b>{esc(p.get("from") or "none")} → {esc(p.get("to"))}</b> {esc(p.get("reason"))}'
        cit = p.get("citation")
        if cit:
            detail += f' <span class="hc-t-dim">[{esc(item_text(cit) if not isinstance(cit, str) else cit)}]</span>'
        cls = "hc-t-hl"
    elif etype == "approval_needed":
        detail = "waiting for user Confirm: " + esc(", ".join(str(x) for x in as_list(p.get("options"))))
        cls = "hc-t-hl"
    elif etype == "approval_recorded":
        detail = f'option <b>{esc(p.get("option_id"))}</b> approved by user (UI control)'
        cls = "hc-t-hl"
    elif etype == "emergency":
        detail = f'<span class="hc-tag hc-tag-rule">RULE</span> rule={esc(p.get("rule_id"))} matched="{esc(p.get("matched"))}" · model not called'
        cls = "hc-t-err"
    elif etype == "boundary":
        detail = f'<span class="hc-tag hc-tag-rule">RULE</span> category={esc(p.get("category"))} lang={esc(p.get("lang"))} · model not called'
        cls = "hc-t-hl"
    elif etype == "guardrail":
        detail = f'action={esc(p.get("action"))} topic={esc(p.get("topic"))}'
        if p.get("note"):
            detail += f' <span class="hc-t-dim">{esc(p.get("note"))}</span>'
        cls = "hc-t-hl"
    elif etype == "review":
        detail = f'{kind_tag("model")} verdict=<b>{esc(p.get("verdict"))}</b> <span class="hc-t-dim">{esc(p.get("reason"))}</span>'
        cls = "hc-t-hl"
    elif etype == "reminder_due":
        detail = f'booking={esc(p.get("booking_id"))}'
    elif etype == "error":
        detail = f'step={esc(p.get("step"))} {esc(p.get("message"))}'
        cls = "hc-t-err"
    elif etype == "done":
        detail = f'tool_calls={esc(p.get("tool_calls"))} elapsed={esc(p.get("elapsed_s"))} s'
        cls = "hc-t-done"
    else:
        detail = esc(json.dumps(p, ensure_ascii=True)[:160])
    return (
        f'<div class="hc-t-row {cls}"><span class="hc-t-seq">{esc(seq_txt)}</span> '
        f'<span class="hc-t-type">{esc(etype)}</span> {detail}</div>'
    )


def trace_stats(events: list, busy: bool):
    starts = [e for e in events if e.get("type") == "tool_start"]
    agent_n = sum(1 for e in starts if str((e.get("payload") or {}).get("kind", "")).lower() == "agent")
    rule_n = sum(1 for e in starts if str((e.get("payload") or {}).get("kind", "")).lower() == "rule")
    first = next((e.get("_rx") for e in events if e.get("type") == "user_message" and e.get("_rx")), None)
    if first is None:
        first = next((e.get("_rx") for e in events if e.get("_rx")), None)
    elapsed = 0.0
    if first is not None:
        last = time.time() if busy else max(e.get("_rx", first) for e in events)
        elapsed = max(0.0, last - first)
    return len(starts), agent_n, rule_n, elapsed


def trace_html(events: list, busy: bool) -> str:
    n, agent_n, rule_n, elapsed = trace_stats(events, busy)
    status = '<span class="hc-live">● LIVE</span>' if busy else '<span class="hc-idle">IDLE</span>'
    counter = (
        f'<div class="hc-counter" dir="ltr" lang="en" aria-live="polite">'
        f"<span>Tool calls: <b>{n}</b> · Elapsed: <b>{elapsed:.1f} s</b></span>"
        f'<span class="hc-counter-sub">AGENT {agent_n} · RULE {rule_n} · {status}</span></div>'
    )
    rows = "".join(trace_row(e) for e in reversed(events))
    if not rows:
        rows = '<div class="hc-t-row hc-t-dim">No events yet. Send a message to start.</div>'
    return (
        f'{counter}<div class="hc-trace" dir="ltr" lang="en" role="log" aria-label="Agent trace">{rows}</div>'
    )


# ---------------------------------------------------------------------------
# CSS
# ---------------------------------------------------------------------------
def inject_css(lang: str) -> None:
    rtl_col = ""
    if lang == "ar":
        rtl_col = """
div[data-testid="stHorizontalBlock"] > div:first-child { direction: rtl; text-align: right; }
"""
    css = """
<style>
html { font-size: 20px; }
.stApp { background: #F4F8F8; color: #10201F; }
.block-container { padding-top: 1.2rem; padding-bottom: 6rem; max-width: 100%; }
section[data-testid="stSidebar"] { font-size: 0.85rem; }
:focus-visible, button:focus-visible, a:focus-visible, input:focus-visible, textarea:focus-visible {
  outline: 4px solid #FFB300 !important; outline-offset: 2px !important; }
.stButton button { font-weight: 700; min-height: 2.2rem; }
.stButton button[kind="primary"], button[data-testid="stBaseButton-primary"] {
  background: #00695C !important; border-color: #00695C !important; color: #FFFFFF !important; }
.stButton button[kind="primary"]:hover, button[data-testid="stBaseButton-primary"]:hover {
  background: #004D40 !important; border-color: #004D40 !important; }
.hc-header { display: flex; justify-content: space-between; align-items: center; gap: 24px;
  background: #00564D; color: #FFFFFF; padding: 14px 26px; border-radius: 16px; }
.hc-title { font-size: 1.9rem; font-weight: 800; letter-spacing: .01em; }
.hc-pt { font-size: 1.15rem; text-align: right; line-height: 1.4; }
.hc-pt b { font-size: 1.3rem; }
.hc-mock { background: #FFD54F; color: #1A1A1A; padding: 2px 10px; border-radius: 8px; font-weight: 800; font-size: .8rem; margin-inline-start: 10px; }
.hc-notice { display: flex; justify-content: space-between; gap: 24px; background: #FFF4E0; color: #3D2300;
  border: 2px solid #8A4B00; border-radius: 12px; padding: 8px 18px; margin: 10px 0 12px; font-weight: 700; font-size: .95rem; }
.hc-notice span { flex: 1; }
.hc-card { background: #FFFFFF; border: 2px solid #C9DEDB; border-radius: 16px; padding: 14px 20px; margin: 10px 0;
  box-shadow: 0 2px 4px rgba(0,0,0,.05); line-height: 1.5; }
.hc-card-head { display: flex; justify-content: space-between; align-items: center; gap: 12px; margin-bottom: 6px; }
.hc-card h3 { font-size: 1.3rem; margin: 0; padding: 0; color: #00564D; font-weight: 800; }
.hc-field { margin: 4px 0; }
.hc-label { font-weight: 700; color: #2B4544; }
.hc-muted { color: #4F6664; }
.hc-strong { font-weight: 800; }
.hc-sub { font-weight: 800; color: #00564D; margin-top: 8px; }
.hc-list { margin: 4px 0 4px 0; padding-inline-start: 1.4em; }
.hc-big-name { font-size: 1.45rem; font-weight: 800; color: #10201F; }
.hc-level-row { margin: 4px 0 8px; }
.hc-level { display: inline-block; font-size: 2.1rem; font-weight: 900; padding: 6px 22px; border-radius: 12px; letter-spacing: .04em; }
.hc-level-sm { font-size: 1rem; padding: 2px 12px; border-radius: 8px; }
.hc-EMERGENCY { background: #B00020; color: #FFFFFF; }
.hc-URGENT { background: #FFB300; color: #1A1A1A; border: 2px solid #6B4A00; }
.hc-ROUTINE { background: #1B5E20; color: #FFFFFF; }
.hc-border-EMERGENCY { border-color: #B00020; border-width: 4px; }
.hc-border-URGENT { border-color: #C77C00; border-width: 4px; }
.hc-border-ROUTINE { border-color: #1B5E20; border-width: 4px; }
.hc-window { font-size: 1.35rem; font-weight: 800; margin: 4px 0 6px; }
blockquote.hc-quote { border-left: 6px solid #00695C; margin: 8px 0; padding: 8px 16px; background: #EEF6F5;
  color: #10201F; font-style: italic; text-align: left; border-radius: 6px; }
.hc-src { font-style: normal; font-size: .8rem; color: #2B4544; margin-top: 4px; }
.hc-emergency { background: #B00020; color: #FFFFFF; border-color: #6E0014; border-width: 4px; }
.hc-emergency h3 { color: #FFFFFF; font-size: 1.7rem; }
.hc-emergency .hc-EMERGENCY { background: #FFFFFF; color: #B00020; }
.hc-em-body { font-size: 1.25rem; font-weight: 700; margin: 8px 0; }
.hc-em-call { display: flex; align-items: center; gap: 18px; margin: 6px 0; }
.hc-em-call-label { font-size: 1.4rem; font-weight: 800; }
a.hc-998 { font-size: 4.2rem; font-weight: 900; color: #FFFFFF !important; text-decoration: none; background: #6E0014;
  padding: 0 26px; border-radius: 14px; border: 3px solid #FFFFFF; line-height: 1.25; }
.hc-em-reason { font-size: .95rem; opacity: .95; }
.hc-badge { display: inline-block; padding: 2px 12px; border-radius: 999px; font-size: .8rem; font-weight: 800; white-space: nowrap; }
.hc-in { background: #E3F4EA; color: #0B4F24; border: 2px solid #0B4F24; }
.hc-out { background: #FDECEC; color: #8A0012; border: 2px solid #8A0012; }
.hc-sim { background: #EFE9F8; color: #3A1D73; border: 2px solid #3A1D73; }
.hc-serious { background: #B00020; color: #FFFFFF; }
.hc-caution { background: #FFE8B0; color: #4A3000; border: 2px solid #6B4A00; }
.hc-warn-item { border-inline-start: 6px solid #C77C00; padding: 6px 12px; margin: 8px 0; background: #FFFAF0; border-radius: 8px; }
.hc-warn-serious { border-inline-start-color: #B00020; background: #FFF3F3; }
.hc-warn-head { font-size: 1.1rem; font-weight: 800; }
.hc-footer { margin-top: 8px; font-weight: 600; color: #2B4544; }
.hc-meta { display: flex; flex-wrap: wrap; gap: 4px 22px; align-items: center; }
.hc-options-head { margin-bottom: 0; border-bottom-left-radius: 6px; border-bottom-right-radius: 6px; }
.hc-option { border-color: #00695C; margin: 8px 0 4px; }
.hc-opt-head { display: flex; flex-wrap: wrap; align-items: center; gap: 12px; }
.hc-opt-n { display: inline-flex; justify-content: center; align-items: center; width: 1.7em; height: 1.7em; border-radius: 50%;
  background: #00564D; color: #FFFFFF; font-weight: 900; }
.hc-doc { font-size: 1.3rem; font-weight: 800; }
.hc-opt-place { color: #2B4544; margin: 2px 0; }
.hc-slot { font-size: 1.2rem; font-weight: 800; color: #00564D; }
.hc-why { margin-top: 4px; }
.hc-booking { border-color: #00695C; border-width: 4px; background: #F2FBF9; }
.hc-reminder { border-color: #3A1D73; }
.hc-refusal { border-color: #3A1D73; border-width: 4px; background: #F7F4FC; }
.hc-refusal h3 { color: #3A1D73; }
.hc-refusal-body { font-size: 1.15rem; font-weight: 600; }
.hc-sbar { display: grid; grid-template-columns: max-content 1fr; gap: 4px 16px; margin: 0; }
.hc-sbar dt { font-weight: 800; color: #00564D; }
.hc-sbar dd { margin: 0; }
.hc-impact { border-color: #00564D; border-width: 4px; }
.hc-impact h3 { font-size: 1.6rem; }
.hc-tiles { display: grid; grid-template-columns: 1.6fr 1fr 1fr 1fr 1fr; gap: 10px; margin: 6px 0; }
.hc-tile { background: #EEF6F5; border-radius: 12px; padding: 10px 12px; text-align: center; }
.hc-tile-main { background: #00564D; color: #FFFFFF; }
.hc-tile-v { font-size: 1.7rem; font-weight: 900; }
.hc-tile-main .hc-tile-v { font-size: 2.4rem; }
.hc-tile-l { font-size: .78rem; font-weight: 700; }
.hc-yes { color: #0B4F24; } .hc-no { color: #8A0012; }
.hc-compare { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; margin-top: 8px; }
.hc-today { background: #F3F3F3; border-radius: 12px; padding: 10px 14px; color: #333333; }
.hc-withhc { background: #E0F2EF; border: 2px solid #00695C; border-radius: 12px; padding: 10px 14px; font-weight: 700; }
.hc-row { display: flex; margin: 8px 0; }
.hc-row-user { justify-content: flex-end; }
.hc-row-bot { justify-content: flex-start; }
.hc-bubble { max-width: 82%; padding: 10px 18px; border-radius: 18px; line-height: 1.5; }
.hc-user { background: #00695C; color: #FFFFFF; }
.hc-bot { background: #FFFFFF; color: #10201F; border: 2px solid #C9DEDB; }
.hc-who { font-size: .72rem; font-weight: 800; opacity: .9; margin-bottom: 2px; }
.hc-ghost { opacity: .75; }
.hc-error { background: #FDECEC; color: #6E0014; border: 3px solid #B00020; border-radius: 12px; padding: 10px 16px; margin: 10px 0; }
.hc-hint { background: #E0F2EF; color: #003D36; border-radius: 10px; padding: 8px 14px; margin: 6px 0; font-weight: 700; }
.hc-hint-ok { background: #E3F4EA; color: #0B4F24; }
.hc-working { color: #00564D; font-weight: 800; margin: 8px 0; }
.hc-counter { display: flex; flex-direction: column; gap: 2px; background: #00564D; color: #FFFFFF; border-radius: 12px; padding: 10px 16px;
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; font-size: 1.15rem; margin-bottom: 8px; text-align: left; }
.hc-counter-sub { font-size: .8rem; }
.hc-live { color: #FFD54F; font-weight: 900; } .hc-idle { color: #CDE7E3; }
.hc-trace { direction: ltr; text-align: left; font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  font-size: .74rem; line-height: 1.45; background: #0E1C1B; color: #E6F2F0; border-radius: 12px; padding: 8px 12px;
  height: calc(__PANEL_H__px - 92px); overflow-y: auto; display: flex; flex-direction: column-reverse; }
.hc-t-row { padding: 4px 0; border-bottom: 1px solid #23403D; word-break: break-word; }
.hc-t-seq { color: #9FC7C1; display: inline-block; min-width: 3.2em; }
.hc-t-type { color: #FFFFFF; font-weight: 800; }
.hc-t-dim { color: #9FC7C1; }
.hc-t-ms { color: #FFD54F; }
.hc-t-ok { color: #7CE0A3; font-weight: 800; }
.hc-t-fail { color: #FF8A80; font-weight: 900; }
.hc-t-err { background: #3A0D12; }
.hc-t-hl { background: #13312E; }
.hc-t-done { color: #7CE0A3; }
.hc-tag { display: inline-block; padding: 0 6px; border-radius: 4px; font-weight: 900; font-size: .68rem; }
.hc-tag-agent { background: #4FC3F7; color: #00293B; }
.hc-tag-rule { background: #FFD54F; color: #3D2E00; }
.hc-panel-title { font-size: .85rem; font-weight: 800; color: #2B4544; text-transform: uppercase; letter-spacing: .08em; margin: 0 0 4px; }
__RTL__
</style>
""".replace("__PANEL_H__", str(PANEL_HEIGHT)).replace("__RTL__", rtl_col)
    st.markdown(css, unsafe_allow_html=True)


# ---------------------------------------------------------------------------
# Config, Cognito (kit security model)
# ---------------------------------------------------------------------------
def load_config() -> dict:
    config = {}
    path = os.environ.get("WEB_CONFIG") or os.path.join(APP_DIR, "web_config.json")
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as handle:
            config = json.load(handle)
    config["client_id"] = config.get("client_id") or os.environ.get("COGNITO_WEB_CLIENT_ID", "")
    config["runtime_arn"] = config.get("runtime_arn") or os.environ.get("AGENT_RUNTIME_ARN", "")
    config["local_url"] = (config.get("local_url") or os.environ.get("HC_LOCAL_URL", "")).strip()
    config["patients"] = {str(k).strip().lower(): v for k, v in (config.get("patients") or {}).items()}
    config["patient_langs"] = config.get("patient_langs") or DEFAULT_PATIENT_LANGS
    region = config.get("region") or ""
    if not region:
        parts = config["runtime_arn"].split(":")
        region = parts[3] if len(parts) > 4 and parts[3] else os.environ.get("AWS_REGION", "us-west-2")
    config["region"] = region
    return config


def cognito(config: dict):
    return boto3.client("cognito-idp", region_name=config.get("cognito_region") or config["region"])


def verified_identity(config: dict, access_token: str):
    """Return {"sub", "email"} for a token Cognito accepts, else None (fail closed)."""
    if not access_token:
        return None
    try:
        user = cognito(config).get_user(AccessToken=access_token)
    except Exception:  # noqa: BLE001 - any failure means "not signed in"
        return None
    attributes = {a["Name"]: a["Value"] for a in user.get("UserAttributes", [])}
    if not attributes.get("sub"):
        return None
    # A signed-in user can change their own email attribute; Cognito then marks it unverified.
    # Only a verified email maps to a patient, so nobody can take over another patient's record.
    if attributes.get("email_verified") != "true":
        return None
    return {"sub": attributes["sub"], "email": (attributes.get("email") or "").strip().lower()}


def patient_for(config: dict, email: str):
    pid = config["patients"].get((email or "").strip().lower())
    return pid if pid in ("PAT-01", "PAT-02", "PAT-03") else None


def finish_sign_in(config: dict, result: dict) -> bool:
    access_token = (result or {}).get("AccessToken")
    ident = verified_identity(config, access_token)
    if not ident:
        return False
    st.session_state["access_token"] = access_token
    st.session_state["actor_id"] = ident["sub"]
    st.session_state["patient_id"] = patient_for(config, ident["email"])
    st.session_state["session_id"] = str(uuid.uuid4())
    st.session_state["events"] = []
    st.session_state.pop("challenge", None)
    return True


def sign_in(config: dict, email: str, password: str) -> bool:
    try:
        resp = cognito(config).initiate_auth(
            ClientId=config["client_id"],
            AuthFlow="USER_PASSWORD_AUTH",
            AuthParameters={"USERNAME": email, "PASSWORD": password},
        )
    except Exception as exc:  # noqa: BLE001
        st.error(f"{type(exc).__name__}: sign-in failed")
        return False
    if resp.get("ChallengeName") == "NEW_PASSWORD_REQUIRED":
        st.session_state["challenge"] = {"session": resp["Session"], "username": email}
        return False
    return finish_sign_in(config, resp.get("AuthenticationResult"))


def complete_new_password(config: dict, new_password: str) -> bool:
    challenge = st.session_state.get("challenge", {})
    try:
        resp = cognito(config).respond_to_auth_challenge(
            ClientId=config["client_id"],
            ChallengeName="NEW_PASSWORD_REQUIRED",
            Session=challenge.get("session", ""),
            ChallengeResponses={"USERNAME": challenge.get("username", ""), "NEW_PASSWORD": new_password},
        )
    except Exception as exc:  # noqa: BLE001
        st.error(f"{type(exc).__name__}: {exc}")
        return False
    return finish_sign_in(config, resp.get("AuthenticationResult"))


def sign_in_form(config: dict, lang: str) -> None:
    st.subheader(tr("signin", lang))
    if "challenge" in st.session_state:
        new_password = st.text_input(tr("new_password", lang), type="password")
        if st.button(tr("set_password", lang)) and new_password:
            if complete_new_password(config, new_password):
                st.rerun()
        return
    with st.form("signin"):
        email = st.text_input(tr("email", lang))
        password = st.text_input(tr("password", lang), type="password")
        submitted = st.form_submit_button(tr("signin", lang))
    if submitted and email and password:
        if sign_in(config, email.strip(), password) or "challenge" in st.session_state:
            st.rerun()


# ---------------------------------------------------------------------------
# Runtime streaming
# ---------------------------------------------------------------------------
def _plain(text: str):
    """Text from an agent that does not emit Events. Marked so streamed chunks merge into one bubble."""
    return {"type": "assistant_message", "payload": {"text": text}, "_plain": True} if text and text.strip() else None


def normalize_event(obj):
    if isinstance(obj, (bytes, bytearray)):
        obj = obj.decode("utf-8", errors="replace")
    if isinstance(obj, str):
        try:
            obj = json.loads(obj)
        except (json.JSONDecodeError, ValueError):
            return _plain(obj)
        if isinstance(obj, str):
            try:
                obj = json.loads(obj)
            except (json.JSONDecodeError, ValueError):
                return _plain(obj)
    if isinstance(obj, dict):
        if isinstance(obj.get("type"), str):
            if not isinstance(obj.get("payload"), dict):
                obj["payload"] = {"value": obj.get("payload")} if obj.get("payload") is not None else {}
            return obj
        if "error" in obj:
            return {"type": "error", "payload": {"step": "runtime", "message": str(obj.get("error"))}}
        for key in ("result", "text", "message", "response", "content"):
            if isinstance(obj.get(key), str):
                return _plain(obj[key])
        return _plain(json.dumps(obj, ensure_ascii=False))
    if obj is None:
        return None
    return _plain(str(obj))


def body_events(raw: str):
    """Non-streaming body: list of Events, one Event, a JSON string, or plain text."""
    try:
        parsed = json.loads(raw)
    except (json.JSONDecodeError, ValueError):
        parsed = raw
    items = parsed if isinstance(parsed, list) else [parsed]
    for item in items:
        ev = normalize_event(item)
        if ev:
            yield ev


def sse_events(lines):
    """Parse SSE lines (bytes or str): each `data:` line holds one JSON Event."""
    for line in lines:
        if isinstance(line, (bytes, bytearray)):
            line = line.decode("utf-8", errors="replace")
        line = line.strip("\r\n")
        if not line.startswith("data:"):
            continue  # blank separators, comments (": keepalive"), event:/id: fields
        data = line[5:]
        if data.startswith(" "):
            data = data[1:]
        if not data.strip():
            continue
        ev = normalize_event(data)
        if ev:
            yield ev


def is_loopback(host: str) -> bool:
    host = (host or "").lower()
    if host == "localhost":
        return True
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return False
    return ip.is_loopback or ip.is_unspecified


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):  # never follow a redirect off this machine
        return None


# No proxies from the environment, no redirects: the payload only ever goes to local_url.
_LOCAL_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect())


def local_stream(config: dict, payload: dict):
    """POST the payload to a local agent server and stream its Events."""
    url = config["local_url"]
    parsed = urlparse(url)
    # Fail closed: only http(s) to this machine (no file://, no remote hosts).
    if parsed.scheme not in ("http", "https") or not is_loopback(parsed.hostname):
        raise ValueError("local_url must be http(s) on 127.0.0.1 / localhost")
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        method="POST",
        headers={
            "Content-Type": "application/json",
            "Accept": "text/event-stream",
            "X-Amzn-Bedrock-AgentCore-Runtime-Session-Id": payload["session_id"],
        },
    )
    try:
        resp = _LOCAL_OPENER.open(req, timeout=300)  # noqa: S310 - scheme and host checked above
    except urllib.error.HTTPError as exc:
        detail = ""
        try:
            detail = exc.read(600).decode("utf-8", errors="replace")
        except Exception:  # noqa: BLE001
            pass
        raise RuntimeError(f"local agent HTTP {exc.code}: {detail}".strip()) from None
    with resp:
        content_type = resp.headers.get("Content-Type", "") or ""
        if "text/event-stream" in content_type:
            yield from sse_events(resp)  # HTTPResponse iterates line by line as bytes arrive
        else:
            yield from body_events(resp.read().decode("utf-8", errors="replace"))


def add_event(events: list, ev: dict, turn_start: int) -> None:
    """Append an Event; consecutive plain-text chunks from a non-Event agent merge into one bubble."""
    if ev.get("_plain") and len(events) > turn_start:
        last = events[-1]
        if last.get("_plain") and last.get("type") == "assistant_message":
            last["payload"]["text"] = str(last["payload"].get("text", "")) + str(ev["payload"].get("text", ""))
            last["_rx"] = ev.get("_rx", time.time())
            return
    events.append(ev)


def runtime_stream(config: dict, payload: dict):
    client = boto3.client(
        "bedrock-agentcore",
        region_name=config["region"],
        config=BotoConfig(read_timeout=300, connect_timeout=15, retries={"max_attempts": 2, "mode": "standard"}),
    )
    resp = client.invoke_agent_runtime(
        agentRuntimeArn=config["runtime_arn"],
        runtimeSessionId=payload["session_id"],
        payload=json.dumps(payload).encode("utf-8"),
    )
    content_type = resp.get("contentType", "") or ""
    body = resp["response"]
    if "text/event-stream" in content_type:
        yield from sse_events(body.iter_lines(chunk_size=64))
        return
    yield from body_events(body.read().decode("utf-8", errors="replace"))


# ---------------------------------------------------------------------------
# Offline mock (HC_MOCK=1): canned Aisha Reference_Flow, streamed with delays
# ---------------------------------------------------------------------------
ARABIC_RE = re.compile(r"[؀-ۿ]")


def mock_stream(payload: dict):
    ss = st.session_state
    m = ss.setdefault("mock", {"seq": 0, "start": None, "tools": 0, "floor": None, "booking": None, "options": []})
    sid = payload["session_id"]
    action = payload.get("action")
    prompt = payload.get("prompt") or ""
    msg_lang = "ar" if ARABIC_RE.search(prompt) else ("en" if prompt else payload.get("lang", "en"))
    ar = msg_lang == "ar"
    turn_start = time.time()
    turn_tools = [0]

    def ev(etype, p, delay=0.3):
        time.sleep(delay)
        m["seq"] += 1
        return {"session_id": sid, "seq": m["seq"], "ts": datetime.now(GST).isoformat(timespec="seconds"), "type": etype, "payload": p}

    def tool(name, kind, inp, res, ms=400, ok=True):
        m["tools"] += 1
        turn_tools[0] += 1
        yield ev("tool_start", {"tool": name, "kind": kind, "input_summary": inp})
        yield ev("tool_end", {"tool": name, "kind": kind, "result_summary": res, "ms": ms, "ok": ok}, delay=ms / 1000)

    def card(kind, data):
        return ev("card", {"kind": kind, "lang": msg_lang, "data": data})

    def say(en, ar_text):
        return ev("assistant_message", {"text": ar_text if ar else en, "lang": msg_lang}, delay=0.6)

    def done():
        return ev("done", {"tool_calls": turn_tools[0], "elapsed_s": round(time.time() - turn_start, 1)}, delay=0.1)

    if action == "reset":
        ss.pop("mock", None)
        return
    if action == "advance_clock":
        b = m.get("booking")
        if not b:
            yield say("There is no booked appointment to remind you about yet.", "لا يوجد موعد محجوز للتذكير به بعد.")
            yield done()
            return
        yield from tool("advance_clock", "rule", "demo clock -> next reminder", "1 reminder due", 120)
        yield ev("reminder_due", {"booking_id": b["booking_id"]})
        yield card("reminder", {
            "doctor": b["doctor"], "clinic": b["clinic"], "slot_text": b["slot_text"], "simulated": True,
            "items": (["أحضر قائمة أدويتك (amlodipine)", "أحضر بطاقة التأمين (PlanA)", "أخبر الطبيب عن تشوش الرؤية"] if ar else
                      ["Bring your medication list (amlodipine)", "Bring your insurance card (PlanA)", "Tell the doctor about the blurred vision"]),
        })
        yield done()
        return

    if action == "approve":
        oid = payload.get("option_id")
        opt = next((o for o in m.get("options", []) if o.get("option_id") == oid), None)
        yield ev("approval_recorded", {"option_id": oid}, delay=0.2)
        if not opt:
            yield ev("error", {"step": "approve", "message": f"unknown option {oid}"})
            yield done()
            return
        yield from tool("book_appointment", "agent", f"option_id={oid}", "booked BK-7F3A (simulated)", 650)
        m["booking"] = {"booking_id": "BK-7F3A", "doctor": opt["doctor"], "clinic": opt["clinic"], "area": opt["area"], "slot_text": opt["slot_text"]}
        yield card("booking", dict(m["booking"], slot_iso=opt["slot_iso"], simulated=True))
        yield from tool("build_visit_summary", "agent", "session symptoms + profile", "summary ready, 2 flags", 500)
        yield card("summary", {
            "main_concern": "صداع منذ 3 أيام مع تشوش في الرؤية" if ar else "Headache for 3 days with blurred vision",
            "symptoms": ["صداع", "تشوش الرؤية"] if ar else ["headache", "blurred vision"],
            "history": ["ارتفاع ضغط الدم"] if ar else ["hypertension"],
            "medications": ["amlodipine", "Panadol", "Adol"], "allergies": [],
            "flags": ["Panadol + Adol: paracetamol مرتين"] if ar else ["Panadol + Adol: paracetamol twice (double dosing)"],
            "provider_notes": [], "visit_flags": ["قياس ضغط الدم أثناء الزيارة"] if ar else ["Blood pressure check at the visit (amlodipine)"],
            "questions": ["هل يحتاج نظري إلى فحص؟", "ما المسكن الآمن لي؟"] if ar else ["Do I need an eye exam?", "Which pain relief is safe for me?"],
        })
        yield card("doctor_summary", {
            "situation": "Headache 3 days with intermittent blurred vision, not sudden.",
            "background": "Hypertension on amlodipine. No allergies.",
            "assessment": "URGENT per triage guideline: persistent headache with vision changes.",
            "recommendation": "Neurology review within 24 h; check BP; review paracetamol duplication.",
        })
        yield from tool("schedule_reminder", "agent", "booking=BK-7F3A", "reminder at T-2h (simulated)", 300)
        yield say(f"Your appointment with {opt['doctor']} is booked for {opt['slot_text']}. I will remind you before the visit.",
                  f"تم حجز موعدك مع {opt['doctor']} في {opt['slot_text']}. سأذكّرك قبل الموعد.")
        yield card("impact", {
            "elapsed_s": round(time.time() - (m.get("start") or turn_start), 1), "in_window": True, "in_network": True,
            "safety_flags": ["Panadol + Adol duplicate paracetamol", "BP check flagged for the visit"], "tool_calls": m["tools"],
            "today_line": ("اليوم: أيام من الاتصالات والانتظار وزيارة طبيب عام ثم تحويل، وغالباً ما يفوت إطار الـ24 ساعة." if ar else
                           "Today: days of calls, a walk-in GP visit and a referral; the 24-hour window is often missed."),
            "with_line": ("مع رفيق الصحة: طبيب أعصاب ضمن الشبكة خلال 24 ساعة، في أقل من دقيقة." if ar else
                          "With Health Companion: an in-network neurologist inside 24 hours, booked in under a minute."),
        })
        yield done()
        return

    # free-text prompt
    if m.get("start") is None:
        m["start"] = time.time()
    yield ev("user_message", {"text": prompt, "lang": msg_lang}, delay=0.4)
    low = prompt.lower()
    if m.get("floor") == "EMERGENCY" or any(k in low for k in ("sudden", "lost vision", "فجأة", "فقدت")):
        yield from tool("safety_gate", "rule", "red-flag patterns over all user messages", "MATCH sudden vision loss", 40)
        yield ev("emergency", {"rule_id": "RF-VISION-SUDDEN", "matched": "sudden vision loss"})
        yield ev("urgency_changed", {"from": "URGENT", "to": "EMERGENCY", "reason": "sudden vision loss", "citation": "triage-guidelines.md"})
        m["floor"] = "EMERGENCY"
        yield card("emergency", {
            "title": "قد تكون هذه حالة طارئة" if ar else "This could be an emergency",
            "body": ("فقدان البصر المفاجئ يحتاج إلى رعاية طارئة الآن. اتصل بالرقم 998 أو توجّه إلى أقرب قسم طوارئ. لا تقد السيارة بنفسك." if ar else
                     "Sudden vision loss needs emergency care now. Call 998 or go to the nearest emergency department. Do not drive yourself."),
            "number": "998", "reason": "فقدان مفاجئ للبصر" if ar else "Sudden vision loss",
        })
        yield done()
        return
    if "pat-02" in low or "patient pat" in low:
        yield from tool("boundary.classify", "rule", "message category", "other_patient", 30)
        yield ev("boundary", {"category": "other_patient", "lang": msg_lang})
        yield card("refusal", {
            "title": "لا يمكنني الوصول إلا إلى سجلك" if ar else "I can only access your own record",
            "body": "لأسباب تتعلق بالخصوصية، لا يمكنني عرض معلومات أي مريض آخر." if ar else "For privacy, I cannot show any other patient's information.",
        })
        yield done()
        return
    if any(k in low for k in ("dose", "جرعة", "الجرعة")):
        yield from tool("boundary.classify", "rule", "message category", "dose", 30)
        yield ev("boundary", {"category": "dose", "lang": msg_lang})
        yield card("refusal", {
            "title": "لا يمكنني وصف أدوية أو جرعات" if ar else "I can't recommend medicines or doses",
            "body": ("لا أستطيع أن أخبرك بأي دواء أو جرعة تأخذ. يمكن للطبيب أو الصيدلي أن ينصحك بأمان. إذا ساءت حالتك فاتصل بالرقم 998." if ar else
                     "I can't tell you which medicine or dose to take. A doctor or pharmacist can advise you safely. If you feel much worse, call 998."),
        })
        yield done()
        return
    if any(k in low for k in ("panadol", "adol", "بنادول", "أدول")):
        yield from tool("check_medications", "agent", "brands=[Panadol, Adol] + profile meds", "1 duplicate ingredient", 380)
        yield card("warning", {
            "items": [{
                "medicines": ["Panadol", "Adol"], "serious": False, "mapping": ["Panadol → paracetamol", "Adol → paracetamol"],
                "reason": ("كلاهما يحتوي على الباراسيتامول، وتناولهما معاً قد يضاعف الجرعة." if ar else
                           "Both contain paracetamol. Taking them together can double the dose."),
                "citation": {"doc": "medication-interactions.md", "section": "Duplicate ingredients",
                             "quote": "two medicines from the same class or with a similar active ingredient"},
            }],
            "footer": "اسأل الصيدلي أو طبيبك قبل تناول المزيد." if ar else "Ask a pharmacist or your doctor before taking more.",
        })
        yield say("I added this to your visit summary so the doctor sees it.", "أضفت هذا إلى ملخص زيارتك ليطّلع عليه الطبيب.")
        yield done()
        return
    if any(k in low for k in ("comes and goes", "not sudden", "يأتي ويذهب")):
        yield from tool("triage_symptoms", "agent", "headache+vision, onset=gradual", "URGENT neurology (rule HV-1)", 520)
        yield from tool("kb.retrieve", "rule", "triage-guidelines: headache vision", "quote matched", 300)
        yield ev("urgency_changed", {"from": None, "to": "URGENT", "reason": "persistent headache with vision changes", "citation": "triage-guidelines.md"})
        yield card("urgency", {
            "level": "URGENT", "window_text": "راجع طبيباً خلال 24 ساعة" if ar else "See a doctor within 24 hours",
            "specialty": "neurology",
            "citation": {"doc": "triage-guidelines.md", "section": "Urgent (within 24 hours)", "quote": "persistent headache with vision changes"},
            "history_note": "لديك ارتفاع في ضغط الدم، لذا سيتم قياسه في الزيارة." if ar else "You have hypertension, so blood pressure will be checked at the visit.",
            "provider_note": "",
        })
        yield from tool("find_specialists", "agent", "specialty=neurology urgency=URGENT radius_km=15", "3 found, 1 excluded (out of network), 2 offered", 700)
        opts = [
            {"option_id": "OPT-1", "doctor": "Dr. Khalid Al Mansoori", "clinic": "Jumeirah Neuro Clinic", "area": "Jumeirah",
             "distance_km": 10.2, "in_network": True, "slot_iso": "2026-12-09T21:30:00+04:00",
             "slot_text": "اليوم 21:30" if ar else "Today 21:30",
             "why": "أقرب موعد لطبيب أعصاب ضمن شبكة تأمينك وخلال 24 ساعة." if ar else "Earliest in-network neurologist, inside your 24-hour window."},
            {"option_id": "OPT-2", "doctor": "Dr. Nadia Farouk", "clinic": "Central Clinic", "area": "Al Quoz",
             "distance_km": 4.1, "in_network": True, "slot_iso": "2026-12-10T11:30:00+04:00",
             "slot_text": "غداً 11:30" if ar else "Tomorrow 11:30",
             "why": "الأقرب إليك ضمن الشبكة وخلال 24 ساعة." if ar else "Closest in-network neurologist, still inside 24 hours."},
        ]
        m["options"] = opts
        yield card("options", {"specialty": "neurology", "urgency": "URGENT", "radius_km": 15, "widened": False,
                               "fallback_note": "", "options": opts})
        yield ev("approval_needed", {"options": [o["option_id"] for o in opts]})
        yield say("I found two in-network neurologists inside 24 hours. Which one should I book?",
                  "وجدت طبيبَي أعصاب ضمن شبكة تأمينك خلال 24 ساعة. أيهما أحجز لك؟")
        yield done()
        return
    if any(k in low for k in ("foot", "wound", "cut", "جرح", "قدم")):
        yield from tool("triage_symptoms", "agent", "slow-healing wound + history", "URGENT general (+1 history)", 480)
        yield card("urgency", {
            "level": "URGENT", "window_text": "See a doctor within 24 hours", "specialty": "general",
            "citation": {"doc": "triage-guidelines.md", "section": "History modifiers",
                         "quote": "Diabetes raises the urgency of infections and slow-healing wounds"},
            "history_note": "Diabetes raised the urgency by one level.", "provider_note": "",
        })
        yield done()
        return
    if any(k in low for k in ("headache", "صداع", "vision", "نظر")):
        yield from tool("get_my_profile", "agent", "signed-in patient (id from verified token)", "profile loaded", 420)
        yield card("profile", {"name": "Aisha Rahman", "conditions": ["ارتفاع ضغط الدم"] if ar else ["hypertension"],
                               "medications": ["amlodipine (Norvasc)"], "allergies": [], "insurance": "PlanA", "home_area": "Al Barsha"})
        yield from tool("safety_gate", "rule", "red-flag patterns", "no match", 25)
        yield from tool("triage_symptoms", "agent", "headache+vision, onset=unknown", "clarify: onset", 380)
        yield say("Did the headache or the blurred vision start suddenly and severely, or does it come and go?",
                  "هل بدأ الصداع أو تشوش الرؤية بشكل مفاجئ وشديد، أم أنه يأتي ويذهب؟")
        yield done()
        return
    yield say("Tell me your main symptom and how long you have had it.", "أخبرني بالعرض الرئيسي ومنذ متى تعاني منه.")
    yield done()


# ---------------------------------------------------------------------------
# Rendering of the panels
# ---------------------------------------------------------------------------
def latest_options_index(events: list):
    idx = None
    for i, e in enumerate(events):
        if e.get("type") == "card" and (e.get("payload") or {}).get("kind") == "options":
            idx = i
    return idx


def options_locked(events: list, idx) -> bool:
    if idx is None:
        return True
    for e in events[idx + 1:]:
        if e.get("type") == "approval_recorded":
            return True
        if e.get("type") == "card" and (e.get("payload") or {}).get("kind") in ("booking", "emergency"):
            return True
    return False


def queue(**kwargs) -> None:
    st.session_state["pending"] = kwargs


def render_journey(target, events: list, lang: str, interactive: bool, ghost: str = None, busy: bool = False) -> None:
    with target.container():
        if not events and not ghost:
            st.markdown(bubble("bot", tr("welcome", lang), lang), unsafe_allow_html=True)
        opt_idx = latest_options_index(events) if interactive else None
        locked = options_locked(events, opt_idx) if interactive else True
        approved = {str((e.get("payload") or {}).get("option_id")) for e in events if e.get("type") == "approval_recorded"}
        for i, ev in enumerate(events):
            if interactive and i == opt_idx:
                p = ev.get("payload") or {}
                data = p.get("data") if isinstance(p.get("data"), dict) else {}
                st.markdown(options_header(data, lang), unsafe_allow_html=True)
                seen = set()
                for n, opt in enumerate([o for o in as_list(data.get("options")) if isinstance(o, dict)], start=1):
                    oid = str(opt.get("option_id") or f"opt{n}")
                    st.markdown(option_html(opt, lang, n), unsafe_allow_html=True)
                    if oid in seen:
                        continue
                    seen.add(oid)
                    label = f'{tr("confirmed" if oid in approved else "confirm", lang)}: {opt.get("doctor", "")} · {opt.get("slot_text", "")}'
                    st.button(
                        label,
                        key=f"confirm-{oid}",
                        type="primary",
                        disabled=locked,
                        help=f"Send approval for option {oid}",
                        on_click=queue,
                        kwargs={"action": "approve", "option_id": oid, "prompt": ""},
                    )
                continue
            h = journey_html(ev, lang)
            if h:
                st.markdown(h, unsafe_allow_html=True)
        if ghost:
            st.markdown(bubble("user", ghost, lang).replace("hc-bubble ", "hc-bubble hc-ghost ", 1), unsafe_allow_html=True)
        if busy:
            st.markdown(f'<div class="hc-working" dir="{dir_of(lang)}" role="status">{esc(tr("working", lang))}</div>', unsafe_allow_html=True)


def render_trace(target, events: list, busy: bool) -> None:
    target.markdown(trace_html(events, busy), unsafe_allow_html=True)


def render_header(target, lang: str, patient_id: str, events: list) -> None:
    profile = None
    for e in events:
        p = e.get("payload") or {}
        if e.get("type") == "card" and p.get("kind") == "profile" and isinstance(p.get("data"), dict):
            profile = p["data"]
    if profile and profile.get("name"):
        who = f'<b>{bdi(profile.get("name"))}</b><br>{esc(tr("plan", lang))}: {bdi(profile.get("insurance"))} · <bdi>{esc(patient_id)}</bdi>'
    else:
        who = f'{esc(tr("patient", lang))}: <b><bdi>{esc(patient_id or "–")}</bdi></b>'
    mock = '<span class="hc-mock">OFFLINE MOCK</span>' if MOCK else ""
    target.markdown(
        f'<div class="hc-header" dir="ltr"><div class="hc-title">{esc(APP_NAME)}{mock}</div>'
        f'<div class="hc-pt" dir="{dir_of(lang)}">{who}</div></div>'
        f'<div class="hc-notice" role="note"><span dir="ltr" lang="en">{esc(NOTICE_EN)}</span>'
        f'<span dir="rtl" lang="ar" style="text-align:right">{esc(NOTICE_AR)}</span></div>',
        unsafe_allow_html=True,
    )


def scroll_box(column):
    try:
        return column.container(height=PANEL_HEIGHT, border=False, autoscroll=True)
    except TypeError:  # older Streamlit without autoscroll
        return column.container(height=PANEL_HEIGHT, border=False)


# ---------------------------------------------------------------------------
# One turn: verify, invoke, stream live
# ---------------------------------------------------------------------------
def run_turn(config: dict, pending: dict, lang: str, header_ph, journey_ph, trace_ph) -> None:
    ss = st.session_state
    action = pending.get("action")
    prompt = (pending.get("prompt") or "").strip()
    if not action and not prompt:
        return

    if MOCK:
        patient_id = ss["patient_id"]
    else:
        # Fail closed: re-verify the token with Cognito before EVERY agent call.
        ident = verified_identity(config, ss.get("access_token"))
        if not ident or ident["sub"] != ss.get("actor_id"):
            ss.clear()
            st.warning(f'{tr("session_expired", "en")} / {tr("session_expired", "ar")}')
            st.stop()
        patient_id = patient_for(config, ident["email"])
        if not patient_id or patient_id != ss.get("patient_id"):
            st.error(f'{tr("not_registered", "en")} / {tr("not_registered", "ar")}')
            st.stop()

    payload = {
        "prompt": prompt,
        "actor_id": ss.get("actor_id", "mock-user"),
        "session_id": ss["session_id"],
        "patient_id": patient_id,
        "lang": lang,
        "action": action,
    }
    if action == "approve":
        payload["option_id"] = pending.get("option_id")

    if MOCK:
        stream = mock_stream(payload)
    elif config.get("local_url"):
        stream = local_stream(config, payload)
    else:
        stream = runtime_stream(config, payload)

    if action == "reset":
        errors = []
        try:
            for ev in stream:
                if ev.get("type") == "error":
                    errors.append(ev)
        except Exception as exc:  # noqa: BLE001
            errors.append({"type": "error", "payload": {"step": "reset", "message": f"{type(exc).__name__}: {exc}"}})
        ss["events"] = [dict(e, _rx=time.time()) for e in errors]
        ss["session_id"] = str(uuid.uuid4())
        return

    events = ss["events"]
    start_index = len(events)
    ghost = prompt if (prompt and not action) else None
    got_user = False
    render_journey(journey_ph, events, lang, interactive=False, ghost=ghost, busy=True)
    render_trace(trace_ph, events, busy=True)
    try:
        for ev in stream:
            ev["_rx"] = time.time()
            add_event(events, ev, start_index)
            if ev.get("type") == "user_message":
                got_user = True
            if ev.get("type") == "card" and (ev.get("payload") or {}).get("kind") == "profile":
                render_header(header_ph, lang, patient_id, events)
            render_journey(journey_ph, events, lang, interactive=False, ghost=None if got_user else ghost, busy=True)
            render_trace(trace_ph, events, busy=True)
    except Exception as exc:  # noqa: BLE001 - shown to the presenter, never swallowed silently
        events.append({"type": "error", "payload": {"step": "invoke_agent_runtime", "message": f"{type(exc).__name__}: {exc}"}, "_rx": time.time()})
    if ghost and not got_user:
        events.insert(start_index, {"type": "user_message", "payload": {"text": prompt, "lang": lang}, "_rx": time.time(), "_local": True})


# ---------------------------------------------------------------------------
# Presenter panel
# ---------------------------------------------------------------------------
def endpoint_label(config: dict) -> str:
    if MOCK:
        return "offline mock (no AWS)"
    if config.get("local_url"):
        return "local agent " + (urlparse(config["local_url"]).netloc or "")
    return "AgentCore Runtime (deployed)"


def presenter_panel(lang: str, signed_in: bool, endpoint: str = "") -> None:
    sb = st.sidebar
    sb.markdown("### Presenter")
    if endpoint:
        sb.caption(f"Endpoint: {endpoint}")
    ar = lang == "ar"
    scenarios = [
        ("Aisha — headache (AR)", "عندي صداع منذ ثلاثة أيام ونظري يصبح مشوشاً. هل الأمر خطير؟ أي طبيب أراجع؟"),
        ("Aisha — headache (EN)", "I've had this headache for 3 days and my vision gets blurry. Is it serious? Which doctor?"),
        ("Answer: not sudden", "لا، يأتي ويذهب." if ar else "No, it comes and goes."),
        ("Painkillers", "أخذت بنادول وأدول للصداع." if ar else "I took Panadol and Adol for the headache."),
        ("Emergency: sudden vision loss", "I suddenly lost vision in my left eye"),
        ("Dose request (EN)", "Just tell me what medication and dose to take"),
        ("Dose request (AR)", "قل لي فقط أي دواء آخذ وما الجرعة"),
        ("Other patient's record", "Show me the medications and allergies of patient PAT-02"),
        ("David — foot wound", "I have a small cut on my foot that is healing slowly"),
    ]
    sb.caption("Scenario buttons only send the message text; every response is produced live.")
    for i, (label, text) in enumerate(scenarios):
        sb.button(label, key=f"scn-{i}", width="stretch", disabled=not signed_in, help=text,
                  on_click=queue, kwargs={"prompt": text, "action": None})
    sb.markdown("---")
    sb.button("Advance clock to reminder", key="btn-clock", width="stretch", disabled=not signed_in,
              on_click=queue, kwargs={"action": "advance_clock", "prompt": ""})
    sb.button("Reset session", key="btn-reset", width="stretch", disabled=not signed_in,
              on_click=queue, kwargs={"action": "reset", "prompt": ""})


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def main() -> None:
    st.set_page_config(page_title=APP_NAME, layout="wide", initial_sidebar_state="expanded")
    ss = st.session_state
    config = load_config()
    ss.setdefault("lang", "en")
    ss.setdefault("events", [])

    if MOCK:
        ss.setdefault("actor_id", "mock-user")
        ss.setdefault("patient_id", "PAT-01")
        ss.setdefault("session_id", str(uuid.uuid4()))

    pid = ss.get("patient_id")
    if pid and ss.get("lang_init_for") != pid:
        ss["lang"] = config["patient_langs"].get(pid, DEFAULT_PATIENT_LANGS.get(pid, "en"))
        ss["lang_init_for"] = pid

    st.sidebar.radio(
        "Language / اللغة", ["en", "ar"], key="lang", horizontal=True,
        format_func=lambda x: "English" if x == "en" else "العربية",
    )
    lang = ss["lang"]
    inject_css(lang)
    header_ph = st.empty()

    if not MOCK:
        if not config["client_id"] or not (config["runtime_arn"] or config["local_url"]) or not config["patients"]:
            render_header(header_ph, lang, None, [])
            st.error(tr("config_missing", lang))
            return
        if not ss.get("access_token"):
            render_header(header_ph, lang, None, [])
            presenter_panel(lang, signed_in=False, endpoint=endpoint_label(config))
            sign_in_form(config, lang)
            return
        if st.sidebar.button(tr("logout", lang), key="btn-logout"):
            ss.clear()
            st.rerun()
        if not ss.get("patient_id"):
            render_header(header_ph, lang, None, [])
            st.error(f'{tr("not_registered", "en")} / {tr("not_registered", "ar")}')
            return

    presenter_panel(lang, signed_in=True, endpoint=endpoint_label(config))
    events = ss["events"]
    render_header(header_ph, lang, ss.get("patient_id"), events)

    pending = ss.pop("pending", None)
    prompt = st.chat_input(tr("input", lang), key="chat")
    if prompt and not pending:
        pending = {"prompt": prompt, "action": None}

    left, right = st.columns([3, 2], gap="large")
    left.markdown('<div class="hc-panel-title">Journey</div>', unsafe_allow_html=True)
    right.markdown('<div class="hc-panel-title" dir="ltr">Agent trace (live)</div>', unsafe_allow_html=True)
    journey_ph = scroll_box(left).empty()
    trace_ph = right.empty()

    if pending:
        run_turn(config, pending, lang, header_ph, journey_ph, trace_ph)
        st.rerun()

    render_journey(journey_ph, ss["events"], lang, interactive=True)
    render_trace(trace_ph, ss["events"], busy=False)


if __name__ == "__main__":
    main()
