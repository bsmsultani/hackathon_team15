# Implementation Plan

## Overview

Implementation language is Python (the kit's Strands agent, Lambda tools and Streamlit UI). Work is ordered deterministic-core-first: the safety gate, urgency floor and event log are built and proven before any tool, the tools before the agent, and the agent before the UI and deployment. Each property test (P#) maps one-to-one to a design correctness property and uses `hypothesis` with at least 100 examples. Optional tasks are marked `- [ ]*`.

## Tasks

- [ ] 1. Project skeleton, config and Demo_Clock
- [ ] 1.1 Implement package layout, SSM config loader, injectable Demo_Clock and the per-session event log with the `{session_id, seq, ts, type, kind, payload}` envelope
  - _Requirements: 16.1, 16.2, 9.4, 15.9, 34.1_
- [ ] 1.2 Write property test P11 for event envelope integrity (consecutive seq from 1; session id, timestamp, type present)
  - _Requirements: 16.2_

- [ ] 2. Fixed_Message store and language utilities
- [ ] 2.1 Implement EN/AR Fixed_Messages, text normaliser (Arabic-Indic digit folding, mixed script), language detector and GST time formatter
  - _Requirements: 4.7, 32.6, 33.1, 33.2, 32.3_
- [ ] 2.2 Write property test P17 for language detection
  - _Requirements: 32.3_
- [ ] 2.3 Write property test P18 for GST formatting
  - _Requirements: 33.2_

- [ ] 3. Deterministic Safety_Gate
- [ ] 3.1 Implement the Red_Flag rule table (one rule per KB Emergency item plus self/other-harm, EN/AR/mixed phrasings over the full message history) as a pure function
  - _Requirements: 4.1, 4.2, 4.3, 4.4, 4.5, 4.9, 4.10_
- [ ] 3.2 Write property test P1 for red-flag matching across languages and determinism
  - _Requirements: 4.1, 4.4, 4.5, 4.9_
- [ ] 3.3 Write per-rule example tests (EN, AR, non-matching) and the reference-message and sudden-vision-loss cases
  - _Requirements: 4.11, 4.12, 4.13_

- [ ] 4. Urgency_Floor
- [ ] 4.1 Implement the monotonic floor (`set_floor`, `request_level`), below-floor rejection with recorded event, and emergency stickiness
  - _Requirements: 12.5, 12.6, 4.8, 5.3, 17.7_
- [ ] 4.2 Write property test P2 for floor monotonicity, emergency stickiness and booking block
  - _Requirements: 4.8, 5.3, 12.5, 12.6, 17.7_

- [ ] 5. CHECKPOINT A: deterministic safety core (gate, floor, events) green before building tools

- [ ] 6. Dose/Boundary filter
- [ ] 6.1 Implement `strip_dose` (EN/AR, Western and Arabic-Indic digits) and `classify_request` with the Arabic deterministic refusal backstop
  - _Requirements: 13.3, 13.4, 13.5, 13.6, 13.7, 14.6_
- [ ] 6.2 Write property test P3 for dose stripping and safe-sentence preservation
  - _Requirements: 8.4, 13.3, 24.4_
- [ ] 6.3 Write example tests for refusal classification and the specialist-question non-refusal
  - _Requirements: 13.4, 13.5, 13.6, 13.7, 14.6_

- [ ] 7. Seed synthetic provider and patient data
  - Extend providers with Dubai areas, coordinates, accepted plans and clock-relative slots so the Reference_Flow has at least two in-network neurologists for PlanA, the nearest ophthalmologist stays out of network, and one specialty needs a widened radius; add home area and coordinates to each patient.
  - _Requirements: 6.1, 6.2, 33.3, 30.1_

- [ ] 8. Specialist search
- [ ] 8.1 Implement hard filters (specialty, plan, radius, slot in `[clock, Slot_Window]`), ordering (in-network, earliest, distance), cap 3, 15 to 30 km widening, GP fallback for URGENT, insurer suggestion when empty
  - _Requirements: 6.3, 6.4, 6.5, 6.6, 6.7, 6.8, 6.9, 33.4_
- [ ] 8.2 Write property test P6 for hard filters and ordering
  - _Requirements: 6.3, 6.4, 6.5, 33.4_
- [ ] 8.3 Write property test P7 for radius widening
  - _Requirements: 6.7_
- [ ] 8.4 Write edge-case tests for GP fallback and no-in-network result
  - _Requirements: 6.8, 6.9_

- [ ] 9. Booking_Service and Approval store
- [ ] 9.1 Implement approval recording (confirm control or exact typed option), approval-gated booking, EMERGENCY rejection, per-approval idempotency, slot reservation/removal, confirmation id and slot-unavailable handling
  - _Requirements: 7.3, 7.4, 7.5, 7.7, 7.8, 17.4_
- [ ] 9.2 Write property test P8 for approval-gated idempotent booking
  - _Requirements: 7.5, 7.7, 17.4_
- [ ] 9.3 Write property test P9 for exact typed-approval matching
  - _Requirements: 7.3_

- [ ] 10. Triage_Engine over KB retrieval
- [ ] 10.1 Implement KB passage retrieval, single-level parsing with citation, recommended specialty and provider notes, and one-level history raises with cited reason
  - _Requirements: 5.1, 5.2, 5.4, 5.5, 12.1, 12.2, 12.4_
- [ ] 10.2 Write property test P4 for well-formed triage result
  - _Requirements: 5.2, 5.4_
- [ ] 10.3 Write property test P5 for one-level history raise with reason
  - _Requirements: 12.2, 12.4_
- [ ] 10.4 Write example tests for the PAT-02 slow-healing wound and the reference neurology routing
  - _Requirements: 12.3, 5.9_

- [ ] 11. Interaction_Checker and Brand_Map
- [ ] 11.1 Implement brand normalisation and checking of mentioned meds against each other, profile meds and allergy classes, with double-dosing, serious and `review_today` flags and the confirm label
  - _Requirements: 20.1, 20.2, 20.4, 20.5, 20.6, 20.7, 33.5_
- [ ] 11.2 Write property test P13 for order-independent, complete interaction checking
  - _Requirements: 20.2, 20.4, 20.7_
- [ ] 11.3 Write property test P14 for brand normalisation
  - _Requirements: 20.1_
- [ ] 11.4 Write example tests for Panadol+Adol double-dose and amoxicillin+penicillin allergy
  - _Requirements: 20.5, 20.6_

- [ ] 12. Reminder_Service
- [ ] 12.1 Implement scheduling at appointment minus 60 minutes, reminder-due emission when the Demo_Clock reaches it, and the top-three items to mention
  - _Requirements: 9.1, 9.2, 9.3_
- [ ] 12.2 Write property test P10 for reminder timing
  - _Requirements: 9.1, 9.2_

- [ ] 13. Visit_Summary, Doctor_Summary and proactive visit flags
- [ ] 13.1 Implement the patient Visit_Summary, the SBAR Doctor_Summary and profile-medication visit flags, excluding diagnosis, treatment and dose
  - _Requirements: 8.1, 8.2, 8.4, 24.1, 24.2, 24.3, 26.1, 26.2, 26.3_
- [ ] 13.2 Write property test P15 for visit flags from profile medications
  - _Requirements: 24.1_

- [ ] 14. Patient-scoped tool wrappers and Memory writer
- [ ] 14.1 Implement wrappers that inject the Signed_In_Patient id and ignore model-supplied ids, return minimal fields, whitelist preference-only Memory writes and keep PHI out of logs/trace
  - _Requirements: 15.1, 15.2, 15.3, 15.4, 15.5, 15.7, 19.1, 19.2_
- [ ] 14.2 Write property test P12 for signed-in-patient id enforcement
  - _Requirements: 15.1_
- [ ] 14.3 Write example tests for the other-patient-record refusal and the memory whitelist
  - _Requirements: 15.2, 15.3, 15.7_

- [ ] 15. Register tools on the AgentCore Gateway with a Cedar approval policy
  - Expose the tools through the Gateway and add a Cedar enforce-mode policy permitting the booking tool only with an Approval identifier and permitting all other tools.
  - _Requirements: 18.1, 18.2, 18.3_

- [ ] 16. CHECKPOINT B: deterministic components and tools green, data scoping and gateway policy in place

- [ ] 17. Agent, system prompt and orchestration
  - Build the Strands agent (Claude Sonnet 5.5) with the tools; author the system prompt (clinical boundaries, clarify-before-assume, adaptive history-taking); wire the orchestrator gate to agent to guardrail to reviewer to dose filter, emitting events per step with decision/rule labels.
  - _Requirements: 10.1, 10.2, 10.3, 10.4, 10.5, 10.6, 11.1, 11.2, 11.3, 11.4, 11.5, 11.6, 13.1, 13.2, 13.9, 23.1, 23.2, 23.3, 23.5, 23.6_

- [ ] 18. Apply the Bedrock Guardrail to every model call
  - Copy the baseline filters and denied topics, add a medication-change denied topic with EN/AR samples, keep navigation unblocked, pin the version, tag `workshop-team`, and map interventions to the refusal plus event.
  - _Requirements: 14.1, 14.2, 14.3, 14.4, 14.5_

- [ ] 19. Safety_Reviewer
- [ ] 19.1 Implement the second model call returning one PASS/REWRITE/BLOCK verdict, apply rewrite/block, fall back on failure or over 10 seconds, and emit a review-verdict event
  - _Requirements: 25.1, 25.2, 25.3, 25.4, 25.5, 25.6_
- [ ] 19.2 Write property test P16 for total verdict parsing
  - _Requirements: 25.2_

- [ ] 20. Streamlit UI (Journey, Trace, Presenter panels)
  - Session header with patient name and profile; result cards (urgency, options, plan, booking, visit summary, impact); live Trace_Panel with tool and elapsed counts; Presenter_Panel scenario buttons, reset and clock advance; persistent not-a-medical-service notice; simulated labels; Impact_Card computed in code from events.
  - _Requirements: 1.6, 2.1, 2.2, 2.3, 3.2, 3.3, 5.10, 6.6, 7.1, 7.2, 7.9, 8.3, 9.3, 12.7, 13.8, 16.3, 16.4, 16.5, 29.1, 29.2, 29.3, 30.1_

- [ ] 21. Bilingual, RTL and accessibility support
  - EN/AR switch; default from profile; reply-language rule; RTL layout with bidi-correct Latin items; LTR trace labels; keyboard operation, screen-reader labels, WCAG AA contrast and text urgency labels.
  - _Requirements: 32.1, 32.2, 32.4, 32.5, 32.7, 32.8, 32.9_

- [ ] 22. Robustness handling
  - Off-topic refusal, empty/meaningless/very-long input, injection resistance, tool-timeout messaging without false bookings, and mid-session language switch.
  - _Requirements: 17.1, 17.2, 17.3, 17.5, 17.6, 16.6_

- [ ] 23. CHECKPOINT C: end-to-end Reference_Flow runs on the deployed agent with the live trace and impact card

- [ ] 24. Deploy to AgentCore Runtime and enable observability
  - Deploy behind Cognito, confirm unauthenticated calls are rejected, enable CloudWatch GenAI Observability, and verify us-west-2 residency with no PHI in traces.
  - _Requirements: 10.7, 15.8, 16.7, 15.5, 34.1, 34.2, 34.4_

- [ ] 25. Bilingual boundary evaluation set and runner
  - At least 20 unsafe prompts (10+ Arabic) and 10 safe navigation prompts (5+ Arabic); a runner against the deployed agent reporting refused/answered per language, re-run on any prompt, Guardrail or gate change.
  - _Requirements: 21.1, 21.2, 21.3, 21.4, 21.5, 13.9, 14.5_

- [ ] 26. Rehearsal / scenario integration harness
  - Automated check that sends every scenario (reference EN/AR, sudden vision loss, dose EN/AR, other-patient record, David Chen wound) to the deployed agent, asserts a terminal action and at least 7 tool calls across at least 4 sources, and times the reference flow to the booking card.
  - _Requirements: 10.3, 10.6, 29.4, 29.5, 2.4, 5.9, 11.4_

- [ ]* 27. Photo input (vision)
  - Extract the medication name from EN/AR packaging, confirm it with the user, run the interaction checker, and copy lab report fields into the Visit_Summary without interpreting them.
  - _Requirements: 27.1, 27.2, 27.3_

- [ ]* 28. Post-visit follow-up
  - Symptom diary entries with timestamp and gate, and user-set medication reminders using only the entered name and times.
  - _Requirements: 28.1, 28.2, 28.3_

- [ ] 29. Produce submission artefacts
  - README (impact, tools/data, architecture, run steps, real-vs-simulated, baseline comparison, boundary eval result, data residency, what-next, how Kiro was used), one-page architecture PDF, narrated demo video (3 min, 1080p, refusal on camera), deck, and portal upload.
  - _Requirements: 1.1, 1.2, 1.3, 1.4, 1.5, 1.7, 22.1, 22.2, 22.3, 30.2, 30.3, 31.1, 31.2, 31.3, 31.4, 34.3, 35.1, 35.2, 35.3, 35.4, 35.5, 35.6, 36.1, 36.2_

## Notes

- Property tests P1–P18 are the one-to-one implementation of the design's correctness properties and should fail before their implementation subtask is complete.
- Tasks 27 and 28 are optional COULD-level stretch features; skip them if the build window is tight.
- INTEGRATION and SMOKE work (tasks 24, 25, 26) runs against the deployed agent; the rehearsal harness (26) is the gate before the pitch.

## Task Dependency Graph

```json
{
  "waves": [
    { "id": 0, "tasks": ["1.1"] },
    { "id": 1, "tasks": ["1.2", "2.1", "7"] },
    { "id": 2, "tasks": ["2.2", "2.3", "3.1", "4.1"] },
    { "id": 3, "tasks": ["3.2", "3.3", "4.2"] },
    { "id": 4, "tasks": ["5"] },
    { "id": 5, "tasks": ["6.1", "8.1", "9.1", "10.1", "11.1", "12.1", "13.1", "14.1"] },
    { "id": 6, "tasks": ["6.2", "6.3", "8.2", "8.3", "8.4", "9.2", "9.3", "10.2", "10.3", "10.4", "11.2", "11.3", "11.4", "12.2", "13.2", "14.2", "14.3"] },
    { "id": 7, "tasks": ["15"] },
    { "id": 8, "tasks": ["16"] },
    { "id": 9, "tasks": ["17", "18", "19.1"] },
    { "id": 10, "tasks": ["19.2", "20", "21", "22"] },
    { "id": 11, "tasks": ["23"] },
    { "id": 12, "tasks": ["24"] },
    { "id": 13, "tasks": ["25", "26", "27", "28"] },
    { "id": 14, "tasks": ["29"] }
  ]
}
```
