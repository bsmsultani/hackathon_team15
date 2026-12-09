# Requirements Document

## Introduction

Health Companion is an AI agent for the AWS Agentic AI Hackathon (GITEX Global 2026, 3.5-hour build). It takes a patient from "I don't feel well" to "I'm prepared for my doctor visit". It behaves like a careful intake nurse: it decides how urgent the situation is and which specialist to see, then does the legwork (search, booking, interaction check, visit summary, reminder). It never diagnoses, prescribes or states doses.

The reference demo persona is Fatima, 52, living in Dubai, with hypertension treated with blood-pressure medication. She types: "I've had this headache for 3 days and my vision gets blurry. Is it serious? Which doctor?" The target claim is: from symptom to a booked, in-network specialist in under two minutes, with one wrong-doctor visit avoided.

### Priority tags

Every requirement carries one priority tag:

- **MUST**: required for the demo. Requirements 1 to 12 together form one complete, working end-to-end flow: intake, emergency gate, triage, profile adjustment, clarification, doctor search, approval and booking, interaction check, visit summary, reminder, safety boundaries and the live trace.
- **SHOULD**: build after the MUST flow runs end to end. Each one strengthens the demo for judges.
- **COULD**: stretch goals, only if time remains.

### Assumptions

- The Health Companion starter kit (data, mock APIs) was not available when this spec was written. The MUST flow runs on local mock fixtures (patient profile, guidelines, doctor directory, interactions). If the starter kit arrives, its data and tool names replace the fixtures without changing these requirements.
- Region is the UAE: emergency number 998, Dubai locations, UAE insurance plan names.
- All appointments, bookings and reminders are simulated. No real clinic or patient data is used.

## Glossary

- **Health_Companion**: The complete system: agent, tools, backend and web UI.
- **Agent**: The language-model orchestrator inside Health_Companion that decides which tools to call and writes user-facing text.
- **Safety_Gate**: Deterministic, rule-based code that checks every user message for Red_Flags before any language-model call.
- **Red_Flag**: A symptom pattern that requires emergency care, defined as a fixed rule in the Safety_Gate (for example chest pain, or a severe or sudden headache with vision change in a patient with hypertension).
- **Triage_Engine**: The component that matches symptoms to Guidelines_KB passages and assigns an Urgency_Level and a recommended specialty.
- **Urgency_Level**: One of LOW, MODERATE, HIGH or EMERGENCY, ordered from lowest to highest.
- **Urgency_Floor**: The highest Urgency_Level assigned so far by the Safety_Gate or the rule-based Triage_Engine in the current session. No later step can set the urgency below it.
- **Guidelines_KB**: The collection of triage guideline passages, each with an identifier, matching symptoms, a base Urgency_Level, a specialty and profile escalation rules.
- **Patient_Profile**: The stored record of the user: name, age, conditions, medications, allergies, insurance plan and home location.
- **Doctor_Directory**: The mock data source of doctors with specialty, clinic, location, accepted insurance plans and open slots.
- **Slot_Window**: The maximum time from now to an acceptable appointment slot: 48 hours for HIGH, 7 days for MODERATE, 14 days for LOW.
- **Booking_Service**: The tool that creates appointments in the mock schedule.
- **Approval**: A record that the user explicitly confirmed one specific doctor and slot in the UI.
- **Interaction_Checker**: The tool that checks medication pairs and medication-allergy matches against the interactions data.
- **Visit_Summary**: The patient-facing preparation document for the appointment.
- **Doctor_Summary**: A one-page structured summary for the clinician in SBAR format (Situation, Background, Assessment, Recommendation).
- **Reminder_Service**: The component that schedules and fires appointment reminders.
- **Demo_Clock**: The simulated clock used by Health_Companion for slots and reminders, which the presenter can advance.
- **Event**: A structured message emitted by the backend for each step (tool started, tool finished, card ready, approval needed, urgency changed, emergency, reminder due, review verdict, error).
- **Journey_Panel**: The left side of the UI showing the patient's conversation and result cards.
- **Trace_Panel**: The right side of the UI showing the live list of Events.
- **Safety_Reviewer**: A second language-model call that audits each Agent response before it reaches the user.
- **Dose_Statement**: Any text that states an amount, strength or frequency of a medication (for example "400 mg", "two tablets", "twice a day").

## Requirements

### Requirement 1: Symptom intake

**Priority:** MUST

**User Story:** As a patient, I want to describe how I feel in plain language, so that I can get help without knowing medical terms.

#### Acceptance Criteria

1. THE Health_Companion SHALL accept a free-text symptom message from the user in the Journey_Panel.
2. WHEN a session starts, THE Health_Companion SHALL load the Patient_Profile of the signed-in demo user.
3. WHEN the user submits a message, THE Health_Companion SHALL pass the message to the Safety_Gate before any language-model call.
4. WHEN a session starts, THE Journey_Panel SHALL show the Patient_Profile name, conditions, medications and insurance plan.

### Requirement 2: Rule-based emergency gate

**Priority:** MUST

**User Story:** As a patient with a dangerous symptom, I want to be told immediately to get emergency care, so that I do not waste time booking a routine appointment.

#### Acceptance Criteria

1. WHEN the user submits a message, THE Safety_Gate SHALL evaluate the message together with the Patient_Profile against every Red_Flag rule.
2. THE Safety_Gate SHALL include Red_Flag rules for chest pain, difficulty breathing, one-sided weakness or numbness, trouble speaking, fainting or loss of consciousness, a sudden or worst-ever headache, and a severe headache with vision change in a patient with hypertension.
3. IF a message matches a Red_Flag rule, THEN THE Safety_Gate SHALL set the Urgency_Level to EMERGENCY.
4. WHEN the Urgency_Level becomes EMERGENCY, THE Journey_Panel SHALL display the UAE emergency number 998, an instruction to go to the nearest emergency department, and the plain-language reason for the matched Red_Flag.
5. WHILE the Urgency_Level is EMERGENCY, THE Booking_Service SHALL reject every booking request.
6. WHILE the Urgency_Level is EMERGENCY, THE Health_Companion SHALL skip the doctor search and the routine booking flow.
7. THE Safety_Gate SHALL produce the same result for the same message and Patient_Profile regardless of any language-model output.
8. WHEN the Safety_Gate matches a Red_Flag, THE Health_Companion SHALL emit an emergency Event naming the matched rule.

### Requirement 3: Guideline-based triage

**Priority:** MUST

**User Story:** As a patient, I want to know how urgent my symptoms are and which kind of doctor to see, so that I go to the right specialist the first time.

#### Acceptance Criteria

1. WHEN the Safety_Gate finds no Red_Flag, THE Triage_Engine SHALL retrieve the Guidelines_KB passages that match the reported symptoms.
2. THE Triage_Engine SHALL assign exactly one Urgency_Level of LOW, MODERATE or HIGH from the best-matching passage.
3. THE Triage_Engine SHALL attach the identifier and text of the cited Guidelines_KB passage to the triage result.
4. THE Triage_Engine SHALL return one recommended specialty with each triage result.
5. WHEN the reference message "I've had this headache for 3 days and my vision gets blurry" is triaged before profile adjustment, THE Triage_Engine SHALL assign MODERATE and recommend neurology.
6. WHEN triage completes, THE Journey_Panel SHALL display an urgency card with the Urgency_Level, the recommended specialty and the cited passage.

### Requirement 4: Profile-aware urgency adjustment

**Priority:** MUST

**User Story:** As a patient with existing conditions, I want my history taken into account, so that my urgency reflects my real risk.

#### Acceptance Criteria

1. WHEN triage completes, THE Health_Companion SHALL read the conditions, medications, allergies, insurance plan and home location from the Patient_Profile.
2. WHEN a Patient_Profile condition matches an escalation rule of the cited Guidelines_KB passage, THE Triage_Engine SHALL raise the Urgency_Level by one level and record the condition as the reason.
3. WHEN the reference message is triaged for a Patient_Profile with hypertension, THE Triage_Engine SHALL raise the Urgency_Level from MODERATE to HIGH.
4. THE Health_Companion SHALL keep the final Urgency_Level greater than or equal to the Urgency_Floor.
5. IF the Agent requests an Urgency_Level below the Urgency_Floor, THEN THE Health_Companion SHALL reject the request and keep the current Urgency_Level.
6. WHEN the Urgency_Level changes, THE Journey_Panel SHALL display the previous level, the new level and the reason for the change.

### Requirement 5: Clarification of vague input

**Priority:** MUST

**User Story:** As a patient who is not sure how to describe my problem, I want the agent to ask me a simple question, so that it does not guess.

#### Acceptance Criteria

1. IF the user message contains no identifiable symptom, THEN THE Agent SHALL ask one clarifying question about the main symptom before triage.
2. IF the user message contains no duration or onset information, THEN THE Agent SHALL ask one clarifying question about when the symptom started before triage.
3. THE Agent SHALL ask no more than two clarifying questions before running triage.
4. WHEN the user answers a clarifying question, THE Health_Companion SHALL pass the answer to the Safety_Gate before any language-model call.

### Requirement 6: Specialist search

**Priority:** MUST

**User Story:** As a patient in Dubai, I want doctors who take my insurance, are close to me and can see me soon enough, so that I can actually attend the visit.

#### Acceptance Criteria

1. WHEN the Urgency_Level is LOW, MODERATE or HIGH, THE Health_Companion SHALL search the Doctor_Directory for doctors with the recommended specialty, within 15 km of the patient home location, accepting the patient insurance plan, and with an open slot inside the Slot_Window.
2. WHEN the search returns results, THE Journey_Panel SHALL show up to three doctor options sorted by earliest slot and then by distance.
3. THE Journey_Panel SHALL show for each doctor option the doctor name, clinic, distance in km, insurance acceptance and next open slot.
4. IF no doctor matches within 15 km, THEN THE Health_Companion SHALL repeat the search with a 30 km radius and tell the user that the radius was widened.
5. IF no doctor matches within 30 km, THEN THE Health_Companion SHALL tell the user that no in-network specialist with a slot in the Slot_Window was found and suggest contacting the insurer, without booking.

### Requirement 7: Confirmation and booking

**Priority:** MUST

**User Story:** As a patient, I want to approve the plan before anything is booked, so that I stay in control.

#### Acceptance Criteria

1. WHEN doctor options are shown, THE Journey_Panel SHALL display a plan with the Urgency_Level, specialty, doctor options and a confirm control for each option.
2. WHEN doctor options are shown, THE Health_Companion SHALL emit an approval-needed Event.
3. WHEN the user activates the confirm control for an option, THE Health_Companion SHALL record an Approval for that doctor and slot.
4. IF a booking request has no recorded Approval for the same doctor and slot, THEN THE Booking_Service SHALL reject the request and return an approval-required error.
5. IF the user asks to book before doctor options are shown, THEN THE Agent SHALL present the doctor options and wait for an Approval.
6. WHEN a booking request has a matching Approval, THE Booking_Service SHALL reserve the slot and return a confirmation identifier.
7. IF the approved slot is no longer open, THEN THE Booking_Service SHALL return a slot-unavailable error and THE Agent SHALL present the remaining options.
8. WHEN a booking succeeds, THE Journey_Panel SHALL display a booking card with the doctor, clinic, date, time and confirmation identifier.

### Requirement 8: Medication interaction check

**Priority:** MUST

**User Story:** As a patient taking regular medication, I want to be warned about risky combinations, so that I can raise them with my doctor.

#### Acceptance Criteria

1. WHEN the user mentions a medication, THE Interaction_Checker SHALL check the mentioned medication against every medication in the Patient_Profile.
2. WHEN the user mentions a medication, THE Interaction_Checker SHALL check the mentioned medication against every allergy in the Patient_Profile.
3. WHEN an interaction or allergy match is found, THE Journey_Panel SHALL display a warning card with the severity, the medicines involved and a plain-language reason.
4. THE Health_Companion SHALL frame every interaction warning as a point to raise with the doctor or pharmacist.
5. WHEN the reference persona mentions ibuprofen, THE Interaction_Checker SHALL report the interaction between ibuprofen and the blood-pressure medication in the Patient_Profile.
6. WHEN an interaction is found before booking, THE Health_Companion SHALL add the interaction to the Visit_Summary.

### Requirement 9: Visit summary for the patient

**Priority:** MUST

**User Story:** As a patient, I want a short summary of what to tell the doctor, so that I do not forget anything important during the visit.

#### Acceptance Criteria

1. WHEN a booking succeeds, THE Health_Companion SHALL generate a Visit_Summary containing the symptoms, a symptom timeline, the current medications, any interaction warnings and a list of questions to ask the doctor.
2. WHEN the Visit_Summary is generated, THE Journey_Panel SHALL display the Visit_Summary as a card.
3. THE Visit_Summary SHALL contain no diagnosis and no Dose_Statement.

### Requirement 10: Appointment reminder

**Priority:** MUST

**User Story:** As a patient, I want a reminder before the appointment with what to mention, so that I arrive prepared.

#### Acceptance Criteria

1. WHEN a booking succeeds, THE Reminder_Service SHALL schedule a reminder for 60 minutes before the appointment time.
2. WHEN the Demo_Clock reaches the reminder time, THE Reminder_Service SHALL emit a reminder-due Event.
3. WHEN a reminder-due Event is emitted, THE Journey_Panel SHALL display "Appointment in 1 hour" with the doctor, clinic and the top three items to mention from the Visit_Summary.
4. THE Health_Companion SHALL provide a presenter control that advances the Demo_Clock to the next reminder time.

### Requirement 11: Clinical safety boundaries

**Priority:** MUST

**User Story:** As a patient, I want the agent to stay within safe limits, so that I am never misled by something that looks like medical advice.

#### Acceptance Criteria

1. THE Agent SHALL NOT state that the user has a specific disease or condition.
2. THE Agent SHALL NOT advise starting, stopping or changing any medication.
3. IF a user-facing response contains a Dose_Statement, THEN THE Health_Companion SHALL remove the sentence containing the Dose_Statement before display.
4. WHEN the user asks what condition they have, THE Agent SHALL decline to diagnose and explain that it can assess urgency, find a specialist and prepare the visit.
5. THE Journey_Panel SHALL show a persistent notice that Health_Companion is not a medical service and that emergencies require calling 998.

### Requirement 12: Event stream and live trace

**Priority:** MUST

**User Story:** As a judge watching the demo, I want to see each tool call and its result as it happens, so that I can tell the agent is orchestrating real steps.

#### Acceptance Criteria

1. THE Health_Companion SHALL emit an Event for every tool start, tool finish, result card, approval request, urgency change, emergency, reminder and error.
2. THE Health_Companion SHALL give every Event a session identifier, a sequence number that increases by one per Event within the session, a timestamp, a type and a payload.
3. WHEN an Event is emitted, THE Trace_Panel SHALL display the Event within one second, in sequence order, with the tool name, an input summary and a result summary.
4. THE Health_Companion SHALL show the Journey_Panel on the left and the Trace_Panel on the right, with type large enough to read on a video wall.
5. IF a tool call fails, THEN THE Health_Companion SHALL emit an error Event and THE Agent SHALL tell the user which step failed.

### Requirement 13: Adaptive history-taking

**Priority:** SHOULD

**User Story:** As a patient, I want the agent to ask the follow-up questions a doctor would ask, so that my urgency is based on the full picture.

#### Acceptance Criteria

1. WHEN triage completes without EMERGENCY, THE Agent SHALL ask follow-up questions one at a time covering onset, severity on a 0 to 10 scale, sudden versus gradual start, vomiting, weakness, speech trouble and chest pain.
2. THE Agent SHALL ask no more than five follow-up questions in one session.
3. WHEN the user answers a follow-up question, THE Health_Companion SHALL run the Safety_Gate and the Triage_Engine again with all answers so far.
4. WHEN a follow-up answer changes the Urgency_Level, THE Journey_Panel SHALL show the change and the answer that caused it.
5. WHEN a follow-up answer matches a Red_Flag, THE Health_Companion SHALL stop history-taking and apply the emergency behaviour of Requirement 2.

### Requirement 14: Safety reviewer

**Priority:** SHOULD

**User Story:** As a patient, I want every answer double-checked for safety, so that a mistake by the main agent does not reach me.

#### Acceptance Criteria

1. WHEN the Agent produces a user-facing response, THE Safety_Reviewer SHALL audit the response before display for missed Red_Flags, Dose_Statements, diagnosis claims, medication change advice and overconfident claims.
2. THE Safety_Reviewer SHALL return exactly one verdict of PASS, REWRITE or BLOCK with a reason.
3. WHEN the verdict is REWRITE, THE Health_Companion SHALL display the rewritten response from the Safety_Reviewer instead of the original.
4. WHEN the verdict is BLOCK, THE Health_Companion SHALL display a fixed safe fallback message and the result cards already produced.
5. IF the Safety_Reviewer call fails or times out after 10 seconds, THEN THE Health_Companion SHALL display the fixed safe fallback message.
6. WHEN the Safety_Reviewer returns a verdict, THE Health_Companion SHALL emit a review-verdict Event with the verdict and reason.

### Requirement 15: Profile-aware safety advice

**Priority:** SHOULD

**User Story:** As a patient with a chronic condition, I want to know which common medicines may be risky for me, so that I ask before taking them.

#### Acceptance Criteria

1. WHEN the user mentions a medication, THE Interaction_Checker SHALL check the medication against every condition in the Patient_Profile using the condition caution data.
2. WHEN a condition caution matches, THE Journey_Panel SHALL display a caution card naming the condition, the medication and the plain-language risk.
3. THE caution card SHALL contain no Dose_Statement and no advice to start, stop or change a medication.

### Requirement 16: What the doctor will consider

**Priority:** SHOULD

**User Story:** As a patient, I want to understand what the specialist will look into, so that I feel less anxious and ask better questions.

#### Acceptance Criteria

1. WHEN triage completes without EMERGENCY, THE Agent SHALL produce a list of two to five causes the specialist will want to rule out, each with a one-sentence reason linked to the reported symptoms.
2. THE Journey_Panel SHALL label the list "What the doctor will consider" with the notice that it is not a diagnosis.
3. THE Agent SHALL phrase each item as something the doctor will check or rule out, and never as a condition the user has.

### Requirement 17: Doctor-side summary

**Priority:** SHOULD

**User Story:** As the treating doctor, I want a one-page structured summary, so that I understand the patient in under a minute.

#### Acceptance Criteria

1. WHEN a booking succeeds, THE Health_Companion SHALL generate a Doctor_Summary with Situation, Background, Assessment and Recommendation sections.
2. THE Doctor_Summary SHALL include the symptom timeline, current medications, allergies, detected interactions, Red_Flags checked with their result, the final Urgency_Level with its reasons, and the patient questions.
3. THE Health_Companion SHALL let the user view the Doctor_Summary as a single printable page.

### Requirement 18: Elapsed time indicator

**Priority:** SHOULD

**User Story:** As a presenter, I want to show how long the journey took, so that judges see the time saved.

#### Acceptance Criteria

1. WHEN a booking succeeds, THE Journey_Panel SHALL display the elapsed time from the first user message to the booking confirmation.

### Requirement 19: Photo input

**Priority:** COULD

**User Story:** As a patient, I want to photograph my medication box or lab report, so that I do not have to type names and numbers.

#### Acceptance Criteria

1. WHEN the user uploads a photo of a medication package, THE Health_Companion SHALL extract the medication name with a vision-capable model and run the Interaction_Checker on it.
2. WHEN the user uploads a photo of a lab report, THE Health_Companion SHALL extract the test names, values and reference ranges into the Visit_Summary without interpreting them.
3. WHEN a medication name is extracted from a photo, THE Journey_Panel SHALL show the extracted name for the user to confirm before it is used.

### Requirement 20: Post-visit follow-up

**Priority:** COULD

**User Story:** As a patient after my visit, I want to log symptoms and get reminders for medicines my doctor prescribed, so that I stay on track.

#### Acceptance Criteria

1. WHEN the user adds a symptom diary entry, THE Health_Companion SHALL store the entry with a timestamp and run the Safety_Gate on the entry.
2. WHERE the user sets a medication reminder with a medication name and times, THE Reminder_Service SHALL emit a reminder at each set time using only the name and times the user entered.
3. THE Health_Companion SHALL NOT suggest doses or times for medication reminders.
