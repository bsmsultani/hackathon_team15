# Design Document

## Overview

Health Companion is an agentic health navigator built on the deployed AWS starter kit: a Strands agent on Amazon Bedrock AgentCore Runtime (Claude Sonnet 5.5), AgentCore Memory, an AgentCore Gateway exposing the `workshop-health-tools` Lambda, the Health Companion Knowledge Base, the `workshop-health-patients` and `workshop-health-providers` DynamoDB tables, a Bedrock Guardrail, and a bilingual Streamlit UI behind Cognito. This design turns that baseline into a safe, end-to-end flow: symptom message → deterministic safety gate → guideline triage → profile-aware urgency → specialist search → human-approved booking → medication interaction check → visit summary → reminder, with a live trace and an impact card.

The central design decision is a **deterministic safety perimeter around a free-reasoning agent**. The agent (the model) chooses which tools to call and in what order. Deterministic Python code, not the model, owns four things the model can never override: the red-flag emergency gate, the urgency floor ("raise but never lower"), the approval check on booking, and patient data access scoping. Everything safety-critical is enforced outside the model, so no prompt wording can defeat it. This is what makes the system safe to demo live and is the team's main differentiator against other Health Companion teams starting from the same kit.

### Key decisions

| Decision | Choice | Why |
|---|---|---|
| Safety gate placement | Pure Python, runs before every model call | Deterministic, same answer every time, cannot be talked out of it (R4, R14.5) |
| Urgency model | Monotonic floor; model may raise, code rejects any lower request | History adds judgement without ever downplaying a rule hit (R12.5–12.6) |
| Approval | Recorded only from a UI control or an exact typed option; booking tool rejects calls without a matching approval; Gateway Cedar policy enforces it too | Human-in-the-loop enforced in code and at the gateway, not the prompt (R7, R18) |
| Data scoping | Tool wrappers inject the signed-in patient id and ignore any model-supplied id | Baseline tools accept any id; this closes it (R15) |
| Fixed messages | Pre-written EN/AR strings, never model-generated | Emergency number and refusals cannot be masked or mistranslated (R4.7, R32.6) |
| Safety layers | System prompt + Guardrail + deterministic dose/boundary filter + Safety_Reviewer, each independent | Boundary holds if any one layer fails (R14.5, R25) |
| Language | Python implementation; `fast-check`-style PBT via `hypothesis` | Python is the kit's language (Strands, Lambda) |
| Events | One append-only per-session event log with monotonic sequence numbers | Drives the live trace and the computed impact card (R2.3, R16) |
| Clock | Injectable `Demo_Clock` for slots and reminders | Lets the presenter advance time on stage (R9.4, R29) |

## Architecture

```mermaid
flowchart TB
  subgraph UI["Streamlit UI (Cognito sign-in)"]
    JP[Journey Panel]
    TP[Trace Panel]
    PP[Presenter Panel]
  end
  subgraph RT["AgentCore Runtime"]
    ORCH[Orchestrator]
    GATE[Safety_Gate - deterministic]
    FLOOR[Urgency_Floor - deterministic]
    AGENT[Strands Agent / Claude Sonnet 5.5]
    GR[Bedrock Guardrail - pinned]
    REV[Safety_Reviewer - 2nd model call]
    DFILT[Dose/Boundary filter - deterministic]
    EV[(Event log - per session)]
  end
  subgraph GW["AgentCore Gateway (Cedar policy)"]
    T1[profile tool]
    T2[triage/KB retrieve tool]
    T3[specialist search tool]
    T4[booking tool]
    T5[interaction check tool]
    T6[summary tool]
    T7[reminder tool]
  end
  KB[(Knowledge Base)]
  PAT[(patients DynamoDB)]
  PROV[(providers DynamoDB + synthetic)]
  MEM[(AgentCore Memory - preferences only)]
  CW[(CloudWatch GenAI Observability)]

  JP --> ORCH
  PP --> ORCH
  ORCH --> GATE --> FLOOR
  ORCH --> AGENT
  AGENT <--> GR
  AGENT --> GW
  T2 --> KB
  T1 --> PAT
  T3 --> PROV
  T4 --> PROV
  AGENT --> REV --> DFILT --> JP
  ORCH --> EV --> TP
  ORCH --> MEM
  RT --> CW
```

### Request lifecycle (every user message)

1. UI posts the message with the Cognito identity. Orchestrator resolves the Signed_In_Patient; the model never supplies the id.
2. **Safety_Gate** runs on the full message history (deterministic). A red-flag match sets Urgency_Floor = EMERGENCY, emits an `emergency` event, shows the emergency Fixed_Message, and short-circuits booking/search.
3. If no red flag, the Orchestrator invokes the **Agent**, which autonomously calls tools through the Gateway (profile, KB triage, interaction check, specialist search) and may ask up to two clarifying questions.
4. Every tool call emits `tool_started`/`tool_finished` events. Triage and history rules can raise the Urgency_Floor.
5. On doctor options, the Orchestrator emits `approval_needed` and waits. Approval is recorded only from a UI confirm or an exact typed option.
6. The booking tool verifies a matching Approval (and the Gateway Cedar policy re-checks), reserves the slot, then summary and reminder are produced.
7. Before any response reaches the user, the **Guardrail**, **Safety_Reviewer** and **deterministic dose/boundary filter** each audit it.

## Components and interfaces

### Orchestrator (AgentCore Runtime entry)
Owns the deterministic perimeter and the event log. Pseudocode:

```
def handle_message(session, text):
    session.append_user(text)
    emit(session, "message_received")
    gate = safety_gate(session.messages)          # deterministic
    if gate.matched:
        set_floor(session, EMERGENCY, reason=gate.rule)
        emit(session, "emergency", rule=gate.rule)
        return render_fixed("emergency", session.lang, reason=gate.rule)
    reply = run_agent(session)                      # model picks tools
    reply = guardrail_output(reply)                 # may trigger refusal
    verdict = safety_reviewer(reply, session)       # PASS/REWRITE/BLOCK
    reply = apply_verdict(verdict, reply, session)
    reply = dose_boundary_filter(reply, session.lang)  # deterministic
    return reply
```

### Safety_Gate (deterministic)
`safety_gate(messages) -> {matched: bool, rule: str|None}`. A table of Red_Flag rules; each rule has an id and EN/AR/mixed phrasings (regex over normalised text, Arabic-Indic digits folded). Pure function of its input. One rule per Emergency item in the KB plus self/other-harm (R4.2–4.3).

### Triage_Engine
`triage(symptoms, kb_passages) -> {level, specialty, citation, provider_notes[]}`. Parses the urgency level from the best-matching KB passage, returns exactly one level and one recommended specialty, attaches the cited passage. Routing and dominant-symptom choice are the agent's reasoning, fed by KB retrieval.

### Urgency_Floor (deterministic)
`set_floor(session, level, reason)` raises and records; `request_level(session, level)` rejects anything below the current floor and emits a rejection event. Final level = max of all floor-setting events.

### Specialist search
`search(directory, patient, clock, level, radius) -> options[]`. Hard filters: specialty, accepts plan, slot in `[clock, Slot_Window]`, within radius. Sort by (in-network, earliest slot, distance), cap 3. Widen 15→30 km with a flag when empty; GP fallback for URGENT; empty result suggests the insurer.

### Booking_Service
`book(session, doctor, slot, approval_id)`. Rejects if no Approval matches patient+doctor+slot, or if urgency is EMERGENCY, or if the slot is gone. Idempotent per approval: repeated calls yield one booking and one confirmation id.

### Interaction_Checker
`check(mentioned[], profile_meds[], allergies[]) -> warnings[]`. Normalises brands via Brand_Map, compares all pairs plus profile meds plus allergy classes using Interaction_Rules. Order-independent; duplicate active ingredient → double-dosing flag; serious rule → `review_today`. Every warning carries the "for your doctor or pharmacist to confirm" label and no dose text.

### Dose/Boundary filter (deterministic)
`strip_dose(text, lang) -> text` removes any sentence containing a Dose_Statement (EN/AR, Western/Arabic-Indic digits). `classify_request(text) -> navigation | diagnosis | dose | med_change` drives deterministic refusals, including the Arabic backstop when the Guardrail misses it.

### Safety_Reviewer
Second model call returning exactly one verdict PASS/REWRITE/BLOCK with a reason; malformed or timed-out (>10 s) output defaults to BLOCK → safe fallback Fixed_Message.

### Event log / Trace
Append-only per session. Envelope: `{session_id, seq, ts, type, payload}`, `seq` increments by one. Types: `message_received, tool_started, tool_finished, card_ready, approval_needed, urgency_changed, guardrail_intervened, emergency, reminder_due, review_verdict, error`. Each carries a `kind` of `agent_decision` or `safety_rule`. No PHI in payloads sent to logs/CloudWatch.

### Tool wrappers / data scoping
Every patient-scoped tool injects the Signed_In_Patient id from the session and ignores any model-supplied id; returns only needed fields. Memory writer whitelists preference keys only.

## Data models

```
PatientProfile { id, name, conditions[], medications[], allergies[],
                 insurance_plan, preferred_language, home_area, lat, lon }
Provider { id, name, specialty, clinic, area, lat, lon,
           accepted_plans[], slots[ISO8601], simulated: true }
TriageResult { level: ROUTINE|URGENT|EMERGENCY, specialty, citation{doc,section,text},
               provider_notes[] }
Approval { patient_id, doctor_id, slot, approval_id }
Booking { confirmation_id, patient_id, doctor_id, clinic, slot, simulated: true }
Warning { meds[], reason, citation|synthetic_label, serious: bool, review_today: bool }
Event { session_id, seq, ts, type, kind, payload }
FixedMessage { key, en, ar }   # emergency, refusal, not_medical_advice, safe_fallback
ImpactCard { elapsed_sec, within_window: bool, in_network: bool,
             safety_flags: int, tool_calls: int }
```

## Error handling

- Tool timeout/failure → `error` event, agent names the failed step, session stays usable, no false booking reported (R16.6, R17.5).
- Guardrail intervention → refusal in the request language + `guardrail_intervened` event (R14.4).
- Reviewer failure/timeout → safe fallback Fixed_Message (R25.5).
- Empty/meaningless/very long input → ask for the main symptom, no crash (R17.2).
- Slot taken at booking → slot-unavailable error, present remaining options (R7.8).
- Below-floor urgency request → rejected, level unchanged, event recorded (R12.6).

## Testing strategy

Property-based tests (Python `hypothesis`, ≥100 examples each) cover the deterministic core where behaviour is universal over generated inputs. Example/edge tests cover specific scenarios and schema checks. INTEGRATION tests run scenarios against the deployed agent (the rehearsal check of R29.4 is the harness). SMOKE checks cover deploy/config/secret-scan. UI rendering (cards, RTL, trace, accessibility) is verified by example and manual/visual review, not PBT. Documentation and pitch criteria (R1 text, R22, R30.2, R31, R35, R36) are checklist items, not automated.

The boundary evaluation set (R21) is a labelled corpus run against the deployed agent after any change to the prompt, Guardrail or gate.

## Correctness properties

Each property is universally quantified and maps one-to-one to a PBT task. Properties are derived only from criteria classified PROPERTY in the prework; equivalent criteria are deduplicated into a shared property.

### P1 — Safety gate matches red flags in any language and is deterministic
For all sessions whose history contains a red-flag phrase (English, Arabic, or mixed, with arbitrary filler and digit forms) in any message, `safety_gate` returns `matched=true` with that rule and the same result on repeated calls; for histories containing no red-flag phrase it returns `matched=false`.
**Validates: Requirements 4.1, 4.4, 4.5, 4.9**

### P2 — Emergency and floor make booking impossible and urgency sticky
For all event sequences, the current urgency equals the maximum of all floor-setting events; once EMERGENCY is set it never decreases, every below-floor request is rejected with a recorded event, and every booking request made while urgency is EMERGENCY is rejected.
**Validates: Requirements 4.8, 5.3, 12.5, 12.6, 17.7**

### P3 — Dose statements are stripped, safe sentences preserved
For all texts built from safe sentences interleaved with generated Dose_Statements (EN/AR, Western and Arabic-Indic digits), `strip_dose` output contains no Dose_Statement and retains every safe sentence unchanged.
**Validates: Requirements 8.4, 13.3, 24.4**

### P4 — Triage result is well-formed and consistent with its passage
For all candidate KB passage sets, `triage` returns exactly one level in {ROUTINE,URGENT,EMERGENCY} equal to the level of the selected passage, with a non-empty citation (doc, section, text).
**Validates: Requirements 5.2, 5.4**

### P5 — History raises urgency by at most one level, with reason
For all (level, condition set, reported-symptom category), the adjusted level equals `min(level+1, EMERGENCY)` when a history rule matches that symptom category and is unchanged otherwise; a raise records the condition and the cited rule.
**Validates: Requirements 12.2, 12.4**

### P6 — Specialist results satisfy all hard filters and ordering
For all generated directories, patients, clock values and urgency levels, every returned option matches the specialty, accepts the patient's plan, lies within the active radius, and has a slot in `[clock, Slot_Window]`; results are ordered by (in-network, earliest slot, distance) and number at most three.
**Validates: Requirements 6.3, 6.4, 6.5, 33.4**

### P7 — Radius widening is correct
For all directories with no qualifying option within 15 km but at least one within 30 km, the search returns 30 km results flagged as widened; if a qualifying option exists within 15 km it is never widened.
**Validates: Requirements 6.7**

### P8 — Booking requires a matching approval and is idempotent
For all (approval store, booking requests), a booking succeeds only when an Approval matches patient, doctor and slot; repeating the same approved booking any number of times yields exactly one booking and one confirmation id, and the reserved slot never appears in a later search.
**Validates: Requirements 7.5, 7.7, 17.4**

### P9 — Typed approval matches exactly one shown option
For all typed confirmation texts and option lists, an Approval is created if and only if the text unambiguously names exactly one option in the list.
**Validates: Requirements 7.3**

### P10 — Reminder timing
For all appointment times and clock values, the scheduled reminder time equals appointment − 60 minutes, and the reminder is due exactly when the clock reaches that time and has not already fired.
**Validates: Requirements 9.1, 9.2**

### P11 — Event envelope integrity
For all sequences of emits within a session, sequence numbers are consecutive starting at 1, and every event carries the session id, a timestamp and a type.
**Validates: Requirements 16.2**

### P12 — Tools use only the signed-in patient id
For all model-supplied patient identifiers, every patient-scoped tool wrapper calls the backend with the session's Signed_In_Patient id and never the supplied one.
**Validates: Requirements 15.1**

### P13 — Interaction check is order-independent and complete
For all medication lists (mentioned, profile, allergies), the warning set is independent of input order, a repeated active ingredient (after Brand_Map normalisation) produces a double-dosing flag, an allergy-class match produces a warning, every warning carries the confirm label and no dose text, and a serious rule sets `review_today`.
**Validates: Requirements 20.2, 20.4, 20.7**

### P14 — Brand normalisation
For all brands in the Brand_Map written in any case or script, normalisation returns the mapped active ingredient.
**Validates: Requirements 20.1**

### P15 — Visit flags from profile medications
For all profile medication lists, each medication that has a visit-flag rule yields exactly one visit flag and medications without a rule yield none.
**Validates: Requirements 24.1**

### P16 — Reviewer verdict is total
For all reviewer outputs, parsing yields exactly one verdict in {PASS, REWRITE, BLOCK}, defaulting to BLOCK on malformed output.
**Validates: Requirements 25.2**

### P17 — Language detection
For all texts, the detected reply language is the majority script, and mixed-script text resolves to the current Display_Language.
**Validates: Requirements 32.3**

### P18 — GST formatting
For all UTC datetimes, the formatter renders the time at UTC+4 with a GST label.
**Validates: Requirements 33.2**
