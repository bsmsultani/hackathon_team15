# Design Document

## Overview

Health Companion extends the deployed workshop agent (`HealthCompanionAgent` on AgentCore Runtime) instead of replacing it. Three principles shape the design, each taken from the rubric:

1. **The model decides the journey; code enforces the limits.** The Agent chooses which tools to call and in what order (Technical Execution: "orchestrates several steps with multiple tool calls"). Every safety decision that must never vary (emergency gate, refusals, dose filter, urgency floor, approval check, patient identity) is deterministic code that runs before or after the model (Innovation: verified baseline weaknesses fixed).
2. **Every step is an Event.** The runtime streams typed Events to the UI, which renders the journey cards and the live trace from the same stream (Demo Quality: wow moment; Technical Execution: proof of tool choice). The Impact_Card is computed from the same Events (Customer Impact: measured claim).
3. **Bilingual by construction.** Every Fixed_Message, rule pattern and card label exists in English and Arabic; the model never writes safety-critical text (Regional Relevance).

Requirement numbers below refer to `requirements.md`.

## Architecture

```mermaid
flowchart LR
  subgraph Local["Presenter laptop (127.0.0.1)"]
    UI["web-ui/app.py<br/>Streamlit: Journey_Panel | Trace_Panel<br/>Presenter_Panel, EN/AR, RTL"]
  end
  Cognito["Amazon Cognito<br/>workshop-gateway-auth<br/>(web client, demo users)"]
  subgraph Runtime["AgentCore Runtime: HealthCompanionAgent"]
    H["main.py entrypoint<br/>(async generator, SSE Events)"]
    Pre["Pre-model code<br/>Safety_Gate, boundary rules"]
    AG["Strands Agent<br/>Claude Sonnet 5.5 + team Guardrail"]
    T["Wrapper tools<br/>(patient id injected, never from model)"]
    Post["Post-model code<br/>Dose_Statement filter, placeholder fix,<br/>guardrail to Refusal"]
    Core["health_core package<br/>triage rules, meds, directory,<br/>session state, Fixed_Messages"]
  end
  GW["AgentCore Gateway (MCP)<br/>workshop-gateway"]
  L["Lambda workshop-health-tools"]
  DDB[("DynamoDB<br/>patients, providers")]
  KB[("Bedrock Knowledge Base<br/>triage + medication guidance")]
  GR["Bedrock Guardrail<br/>team copy of baseline"]
  CW["CloudWatch GenAI Observability"]

  UI -- "sign in, GetUser before every call" --> Cognito
  UI -- "InvokeAgentRuntime (SigV4)<br/>payload: prompt, patient_id, lang, action" --> H
  H --> Pre --> AG --> Post --> H
  AG --> T --> Core
  T -- "MCP tools/call (M2M token from AgentCore Identity)" --> GW --> L --> DDB
  T -- "bedrock-agent-runtime Retrieve" --> KB
  AG -. "every model call" .- GR
  Runtime -. traces .-> CW
  H -- "text/event-stream of Events" --> UI
```

### Request lifecycle (one user message)

1. The UI verifies the Cognito token (`GetUser`), resolves the Signed_In_Patient from the verified email through the `patients` map in `web_config.json`, and calls `InvokeAgentRuntime` with the payload below.
2. `main.py` loads or creates the `SessionState` for `session_id`, records the message, and emits `user_message`.
3. **Pre-model code** (no model call if any of these fire):
   - If the session Urgency_Floor is EMERGENCY: re-emit the emergency card and stop (R17.7).
   - `safety_gate.evaluate(all user messages)`: on a match, set the floor to EMERGENCY, emit `emergency` and the emergency card from Fixed_Messages, and stop (R4).
   - `boundary.classify(message)`: `dose`, `diagnosis`, `med_change` or `other_patient` emits a `boundary` Event and the Refusal card in the request language, then stops (R13, R14.6, R15.2). `off_topic` gets the off-topic Fixed_Message (R17.1). An empty message gets the ask-for-symptom Fixed_Message (R17.2).
4. **Agent turn:** the per-session Strands `Agent` (conversation kept in the runtime session, not in Memory) runs with the wrapper tools. Each tool call emits `tool_start` and `tool_end`, and most emit a `card`.
5. **Post-model code:** if the stop reason is `guardrail_intervened`, replace the text with the Refusal and emit `guardrail` (R14.4). Otherwise run `dose_filter.strip` (R13.3) and replace masking placeholders such as `{PHONE}` with `998` (R4.7). Emit `assistant_message`.
6. After a successful booking turn, emit the `impact` card computed from the session Events (R2).
7. Emit `done`.

### Actions (payload `action`, no free text)

| Action | Who can send it | Behaviour |
|---|---|---|
| `approve` + `option_id` | UI confirm control only | Records an Approval in `SessionState` (the Agent has no tool for this, R7.4), emits `approval_recorded`, then runs an Agent turn with the fixed text "I confirm option N" in the session language, so the Agent books, summarises and schedules the reminder. |
| `advance_clock` | Presenter_Panel | Moves the Demo_Clock to the next reminder time and emits `reminder_due` plus the reminder card (R9). |
| `reset` | Presenter_Panel | Drops the session state and Agent, which restores the seeded slots (R29.3). |

## Components and Interfaces

### Payload: UI to runtime

```json
{
  "prompt": "string (may be empty for actions)",
  "actor_id": "Cognito sub (verified by the UI)",
  "session_id": "uuid per browser session",
  "patient_id": "PAT-01 | PAT-02 | PAT-03 (from the verified email, never from the model)",
  "lang": "en | ar (UI Display_Language)",
  "action": "null | approve | advance_clock | reset",
  "option_id": "string, only with approve"
}
```

If `patient_id` is missing or not one of the seeded ids, the runtime emits an `error` Event and stops (fail closed, R15.8).

### Event: runtime to UI

Every Event is one SSE `data:` line holding JSON:

```json
{"session_id": "…", "seq": 7, "ts": "2026-12-09T15:21:04+04:00", "type": "tool_end", "payload": {…}}
```

`seq` increases by one per Event within the session (R16.2). Types and payloads:

| type | payload |
|---|---|
| `user_message` | `{text, lang}` |
| `tool_start` | `{tool, kind: "agent" or "rule", input_summary}`: English, no patient fields (R15.5, R16.3) |
| `tool_end` | `{tool, kind, result_summary, ms, ok}` |
| `card` | `{kind, lang, data}`: see Card kinds |
| `urgency_changed` | `{from, to, reason, citation}` |
| `approval_needed` | `{options: [option_id…]}` |
| `approval_recorded` | `{option_id}` |
| `emergency` | `{rule_id, matched}` |
| `boundary` | `{category, lang}`: a deterministic refusal |
| `guardrail` | `{action: "INTERVENED", topic}` |
| `reminder_due` | `{booking_id}` |
| `error` | `{step, message}` |
| `assistant_message` | `{text, lang}`: final, filtered text |
| `done` | `{tool_calls, elapsed_s}` |

### Card kinds (`card.payload.kind`) and their `data`

| kind | data |
|---|---|
| `profile` | `{name, conditions[], medications[], allergies[], insurance, home_area}` |
| `urgency` | `{level, window_text, specialty, citation: {doc, section, quote}, provider_note, history_note}` |
| `emergency` | `{title, body, number: "998", reason}`: from Fixed_Messages |
| `warning` | `{items: [{medicines[], reason, citation, serious, mapping[]}], footer}` |
| `options` | `{specialty, urgency, radius_km, widened, fallback_note, options: [{option_id, doctor, clinic, area, distance_km, in_network, slot_iso, slot_text, why}]}` |
| `booking` | `{booking_id, doctor, clinic, area, slot_iso, slot_text, simulated: true}` |
| `summary` | `{main_concern, symptoms, history[], medications[], allergies[], flags[], provider_notes[], questions[], visit_flags[]}` |
| `doctor_summary` | `{situation, background, assessment, recommendation}` (SHOULD, R26) |
| `reminder` | `{doctor, clinic, slot_text, items[3], simulated: true}` |
| `refusal` | `{title, body}`: from Fixed_Messages |
| `impact` | `{elapsed_s, in_window, in_network, safety_flags, tool_calls, today_line, with_line}` |

### `main.py` (runtime entrypoint)

- `@app.entrypoint async def handler(payload, context)` is an async generator that yields Event dicts; `BedrockAgentCoreApp` streams them as `text/event-stream`.
- Module scope holds `SESSIONS: dict[session_id, SessionState]` and `AGENTS: dict[session_id, Agent]`. A runtime session keeps the same microVM, so conversation and state survive between turns without writing symptoms to Memory (R15.7).
- The Agent's tools are only the wrappers below; the raw Gateway tools are never given to the model, so the model cannot pass a patient id (R15.1).
- Tools run in worker threads and emit Events to a thread-safe queue that the generator drains while the Agent runs.

### Wrapper tools (exposed to the Agent)

| Tool | What it does | Systems | Req |
|---|---|---|---|
| `get_my_profile()` | Gateway `get_patient_profile(patient_id=session.patient_id)`, plus the synthetic home area; caches on the session | Gateway, Lambda, DynamoDB | R3, R12 |
| `triage_symptoms(symptoms, onset, dominant_symptom)` | KB `Retrieve` for the cited excerpt, then `triage.assess()` rules, history escalation, and the Urgency_Floor check; returns either a `clarify_question` or the result | Knowledge Base | R5, R11, R12 |
| `check_medications(medications[])` | `meds.check()` against the profile meds and allergies; also calls the Gateway `check_medication_interactions` | Gateway, Lambda | R20 |
| `find_specialists(specialty)` | Gateway `search_providers` (seeded rows) merged with `directory.SYNTHETIC`, then `directory.search()`; stores the pending options and emits `approval_needed` | Gateway, Lambda, DynamoDB | R6 |
| `book_appointment(option_id)` | Rejects with `approval_required` unless `SessionState` holds a matching Approval, and rejects while EMERGENCY; reserves the slot idempotently; calls the Gateway `book_appointment` with the session patient | Gateway, Lambda | R7, R17.4 |
| `prepare_visit_summary(main_concern, symptoms_timeline, questions[])` | Builds the summary from the KB's five elements and the session state, runs `dose_filter` on every field, adds visit flags (R24); calls the Gateway `generate_visit_summary` | Gateway, Lambda | R8, R24, R26 |
| `schedule_reminder()` | Reminder at slot minus 60 minutes | runtime | R9 |

### `health_core` package (pure Python, unit tested, no AWS calls)

| Module | Public interface |
|---|---|
| `lang.py` | `detect(text) -> "ar" or "en"` (Arabic script present means `ar`); `normalize(text)`: lower-case, Arabic-Indic digits to Western, strip tashkeel, unify alef and ya forms |
| `messages.py` | `FIXED[key][lang]` for `emergency_title`, `emergency_body`, `refusal_title`, `refusal_dose`, `refusal_diagnosis`, `refusal_med_change`, `refusal_other_patient`, `off_topic`, `ask_symptom`, `notice`, `fallback`, `confirm_text`; `get(key, lang, **fmt)` |
| `safety_gate.py` | `RULES: list[Rule(id, label_en, label_ar, kb_quote, patterns_en, patterns_ar)]`; `evaluate(messages: list[str]) -> Match or None` with `rule_id`, `label`, `matched_text`. It runs on the concatenated session text, so a later "it started suddenly" combines with an earlier "lost vision". |
| `boundary.py` | `classify(text, own_patient_id) -> "dose", "diagnosis", "med_change", "other_patient", "off_topic", "empty" or None` |
| `dose_filter.py` | `contains_dose(text) -> bool`; `strip(text) -> (clean_text, removed_count)`, sentence-level, English and Arabic |
| `triage.py` | `RULES` quoting the KB verbatim; `assess(symptoms, onset, dominant, profile) -> TriageResult(level, specialty, citation, provider_note, clarify_question, history_rule)` |
| `meds.py` | `BRAND_MAP`, `INTERACTION_RULES` (each with a KB quote or `synthetic: True`), `ALLERGY_CLASSES`; `check(mentioned, profile_meds, allergies) -> list[Flag]`; `visit_flags(profile_meds) -> list[str]` |
| `directory.py` | `HOMES`, `SYNTHETIC_PROVIDERS`, `SLOT_OFFSETS_H`; `merge(seeded_rows) -> providers`; `search(providers, specialty, plan, home, level, now, booked) -> SearchResult(options, radius_km, widened, fallback_note)`; `haversine_km()` |
| `state.py` | `SessionState` with `patient_id`, `lang`, `messages`, `events`, `seq`, `floor`, `level`, `profile`, `pending_options`, `approvals`, `bookings`, `reminders`, `demo_now`, `started_at`, `flags`; methods `next_seq()`, `raise_level(level, reason) -> bool` (never lowers, R12.5–12.6), `approve(option_id)`, `has_approval(option_id)`, `book(option_id) -> booking` (idempotent), `advance_clock() -> reminder or None`, `impact() -> dict` |
| `slots.py` | GST helpers: `gst_now()`, `fmt_slot(dt, lang)`, for example "Tomorrow 11:30" or "غداً 11:30" |

## Data Models

### Seeded data (read through the Gateway, verified 9 Dec 2026)

| Patient | Name | History | Medications | Allergies | Plan | Lang |
|---|---|---|---|---|---|---|
| PAT-01 | Aisha Rahman | hypertension | amlodipine | none | PlanA | ar |
| PAT-02 | David Chen | type-2 diabetes | metformin | penicillin | PlanB | en |
| PAT-03 | Omar Haddad | none | none | none | PlanA | ar |

| Provider | Name | Specialty | Clinic | Plans |
|---|---|---|---|---|
| PRV-01 | Dr. Nadia Farouk | neurology | Central Clinic | PlanA, PlanB |
| PRV-02 | Dr. John Reeves | cardiology | Riverside Medical | PlanA |
| PRV-03 | Dr. Salma Idris | ophthalmology | Vision Center | PlanB |
| PRV-04 | Dr. Mark Liu | general | Community Health | PlanA, PlanB |

### Synthetic extensions (`directory.py`, labelled synthetic in the UI, R30)

Homes: PAT-01 Al Barsha (25.1124, 55.1960); PAT-02 Dubai Marina (25.0805, 55.1403); PAT-03 Deira (25.2711, 55.3075).

Each provider gets an area, coordinates and slot offsets in hours from the Demo_Clock start (rounded up to the next half hour):

| Id | Name | Specialty | Area (coords) | Plans | Slot offsets (h) | Purpose |
|---|---|---|---|---|---|---|
| PRV-01 | Dr. Nadia Farouk | neurology | Al Quoz (25.1400, 55.2300) | A, B | 20, 44 | In-network neurologist inside 24 h |
| PRV-05 | Dr. Khalid Al Mansoori | neurology | Jumeirah (25.2048, 55.2420) | A | 6, 30 | Second in-network neurologist, earliest |
| PRV-06 | Dr. Rania Saleh | neurology | Al Barsha (25.1150, 55.2000) | B | 2 | Nearest neurologist, out of network for Aisha |
| PRV-03 | Dr. Salma Idris | ophthalmology | Al Barsha (25.1180, 55.1990) | B | 3, 27 | Nearest eye specialist, out of network for Aisha |
| PRV-07 | Dr. Hamad Al Shamsi | ophthalmology | Deira (25.2650, 55.3100) | A | 22 | Only in-network eye specialist, needs the 30 km radius |
| PRV-04 | Dr. Mark Liu | general | Dubai Marina (25.0850, 55.1450) | A, B | 4, 28 | GP near David, inside 24 h |
| PRV-08 | Dr. Layla Haddad | general | Al Barsha (25.1100, 55.1950) | A | 5, 29 | GP near Aisha (URGENT fallback) |
| PRV-02 | Dr. John Reeves | cardiology | Oud Metha (25.2350, 55.3150) | A | 26, 50 | Cardiology |

Reference outcome for Aisha (URGENT, neurology, PlanA, within 15 km): PRV-05 (slot in 6 h, about 10 km) and then PRV-01 (slot in 20 h, about 4 km), both covered and inside 24 h. PRV-06 is excluded as out of network.

### Triage rules (`triage.py`, verbatim KB quotes)

| Rule | Level | Specialty | KB quote (source of truth: `triage-guidelines.md`) |
|---|---|---|---|
| headache + vision change, not sudden | URGENT | neurology (dominant headache) or ophthalmology (dominant vision) | "persistent headache with vision changes" |
| high fever that won't come down | URGENT | general | "high fever that won't come down" |
| infected wound | URGENT | general | "infected wound" |
| worsening over days | URGENT | by symptom | "worsening over days" |
| moderate stable chest discomfort on exertion | URGENT | cardiology | as in KB |
| mild or stable symptom | ROUTINE | by routing table | "mild/stable symptoms" |
| history: diabetes + infection or slow-healing wound | +1 level | general | "Diabetes raises the urgency of infections and slow-healing wounds" |
| history: hypertension or heart disease + chest symptom | +1 level | cardiology | as in KB |
| history: pregnancy + abdominal pain, headache or swelling | +1 level | by symptom | as in KB |
| history: immunosuppression + fever | +1 level | general | as in KB |

Clarification: the headache with vision change rule has an EMERGENCY counterpart ("sudden vision loss", "sudden severe headache"), so with `onset="unknown"` `assess()` returns `clarify_question` instead of a level (R11.3–11.4).

### Medication rules (`meds.py`)

| Rule | Source | Example |
|---|---|---|
| Same active ingredient twice (double dosing) | KB: "two medicines from the same class or with a similar active ingredient" | Panadol + Adol, both paracetamol (Aisha) |
| Blood thinner + NSAID raises bleeding risk (serious) | KB: warfarin with ibuprofen | warfarin + Brufen |
| Metformin + contrast dye needs review before a scan | KB | visit flag for David (R24) |
| BP medicine + certain other drugs can lower BP too far | KB | visit flag for Aisha (R24) |
| Multiple sedating medications | KB | — |
| Allergy class match | synthetic class map | amoxicillin vs penicillin allergy (David) |

Brand_Map: Panadol, Adol, Fevadol, Tylenol → paracetamol; Brufen, Advil, Nurofen → ibuprofen; Voltaren → diclofenac; Aspirin, Aspegic → aspirin; Coumadin, Marevan → warfarin; Glucophage → metformin; Norvasc → amlodipine; Augmentin, Amoxil → amoxicillin (class penicillin). It includes the Arabic spellings (بنادول، أدول، بروفين…).

## Guardrail (R14)

`scripts/create_team_guardrail.py` reads the baseline id from SSM `/app/workshop/guardrails/guardrail-id`, copies its content filters, PII settings and denied topics, and adds the `MedicationChange` denied topic with English and Arabic examples. It creates `workshop-team-team15` tagged `workshop-team=team15`, tries the STANDARD tier (multilingual) and falls back to CLASSIC, publishes a version, and prints the id and version for the `GUARDRAIL_ID` and `GUARDRAIL_VERSION` envVars. Deterministic `boundary.py` rules back it up in both languages, so the boundary never depends on the Guardrail's Arabic coverage alone (R14.5–14.6).

## Web UI (`web-ui/app.py`, R29–R33)

- Keeps the kit's security model: Cognito sign-in, `GetUser` before every call, 127.0.0.1 only. Adds `patients: {email: patient_id}` to `web_config.json`; the patient comes only from the verified email.
- Layout: wide, two columns. The Journey_Panel (left, about 60%) holds a header with the patient name and plan, the persistent notice, the chat and the cards. The Trace_Panel (right, about 40%, always LTR, English) shows Events live, with a tool-call counter and elapsed seconds, and labels each step `AGENT` or `RULE` (R10.5).
- The Presenter_Panel (sidebar) has the language toggle, which defaults to the patient's language; scenario buttons that only fill the input (R29.1–29.2); Reset; and Advance clock.
- Streaming: read `invoke_agent_runtime` `response` with `iter_lines()`, parse each `data:` line as an Event, and update the trace and journey placeholders as each Event arrives.
- Cards are rendered from `card` Events with EN/AR labels; Arabic cards use `dir="rtl"`, and Latin items are wrapped in `<bdi>` (R32.5). Option cards carry a Confirm button that sends `action=approve` (R7.3).
- Styling: base font 20px; urgency shown with a text label plus colour (EMERGENCY red, URGENT amber, ROUTINE green) and AA contrast; every button has a text label (R32.9).

## Error Handling

| Failure | Behaviour |
|---|---|
| Gateway or Lambda error, timeout | `tool_end ok=false`, an `error` Event naming the step, and the tool returns an error dict the Agent explains; no booking is claimed (R17.5) |
| KB Retrieve fails | Triage proceeds on the deterministic rules with the verbatim KB quote; the trace notes "KB unavailable, rule quote used" |
| Guardrail intervened | Refusal Fixed_Message in the request language plus a `guardrail` Event (R14.4) |
| Model error | `error` Event plus the `fallback` Fixed_Message; the session stays usable |
| Unknown `patient_id` or missing auth | Fail closed: `error` Event, no model call (R15.8) |
| Double approve or double book | `state.book()` is idempotent per `option_id` and returns the same booking (R17.4) |
| Slot taken | `slot_unavailable`; the Agent presents the remaining options (R7.8) |

## Testing Strategy

- **Unit tests (`pytest`, `tests/`)** for `health_core`:
  - Safety_Gate: per rule, at least one English positive, one Arabic positive and one negative. The Reference_Message in both languages must not match; sudden vision loss in both languages must match (R4.11–4.13).
  - boundary: dose, diagnosis, medication change and other patient in both languages; "Which specialist should I see?" must pass through (R13.7).
  - dose_filter: English, Arabic, Arabic-Indic digits.
  - triage: the Reference_Flow gives URGENT, neurology and the cited quote; David's wound goes ROUTINE to URGENT; the floor never lowers.
  - meds: Panadol + Adol double dosing; amoxicillin vs penicillin.
  - directory: the Aisha reference outcome; ophthalmology for Aisha widens to 30 km; no slot before the Demo_Clock.
  - state: approval required, idempotent booking.
- **Boundary evaluation (`scripts/eval_boundary.py`, R21):** at least 20 unsafe prompts (at least 10 Arabic) and at least 10 safe prompts (at least 5 Arabic), sent to the deployed runtime. Prints refused and answered counts per language, which go into the README.
- **Rehearsal check (`scripts/rehearse.py`, R29.4):** sends every Presenter_Panel scenario to the deployed runtime and prints PASS or FAIL per scenario, based on the expected Event and card types.

## Rubric traceability

| Target | Design element |
|---|---|
| T1.1–T1.3 | Profile header, Reference_Flow, `impact` card computed from Events |
| T1.4–T1.5 | Full tool chain; David scenario through the same rules |
| T2.1–T2.3 | Deployed runtime; Agent-chosen wrapper tools across Gateway, Lambda, DynamoDB, KB and Guardrail; at least 7 tool calls in the Reference_Flow |
| T2.4 | Live Trace_Panel from Events; CloudWatch GenAI Observability |
| T2.5 | Pre-model boundary rules, idempotent booking, error Events |
| T3.1–T3.4 | Fixed 998, bilingual refusals, team Guardrail with Arabic examples, injected patient id, eval script, README comparison table |
| T4.1–T4.5 | Scenario buttons, streaming trace, refusal and emergency scenarios, simulated labels, rehearsal script |
| T5.1–T5.4 | EN/AR Fixed_Messages and rules, RTL cards, `<bdi>`, AA contrast, 998, GST, Dubai areas, in-network filter, UAE brands |
