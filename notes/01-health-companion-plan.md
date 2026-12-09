# Health Companion: the best version it can be

_Conversation note, 9 Dec 2026, 11:50. Copied as written in the chat._

---

**Build it as a health navigator that never diagnoses: it decides how urgent this is and who to see, then does the legwork.** That framing turns the risk I flagged earlier into your edge, because judges will test safety and most teams will have none.

## The person and the claim

- **Person:** use the slide's case and give her a name, for example Fatima, 52, on blood-pressure medication, with a three-day headache and blurry vision.
- **Claim:** from symptom to a booked, in-network specialist in under two minutes, with one wasted wrong-doctor visit avoided. Show the elapsed time on screen at the end.

## What beats the other Health Companion teams

1. **A safety gate that runs before the model.** Fixed rules catch emergency signs such as chest pain or sudden severe headache, stop the flow, and show the UAE ambulance number (998). Nothing gets booked.
2. **Urgency that visibly changes, with the reason.** The band moves from moderate to high when the agent reads her profile, with the guideline passage it used.
3. **Catching what she didn't ask.** She mentions taking ibuprofen and the agent flags a possible interaction with her blood-pressure medication, drawn from the kit's interaction data, as something to raise with the doctor.
4. **A doctor-ready summary.** One page with the symptom timeline, medications and questions to ask.
5. **Insurance matching.** Whether a clinic takes your insurance card is the real question in Dubai, and this is your regional relevance without Arabic.

## The screen

Keep the split: her journey on the left (urgency band, specialist options with distance, insurance and next slot, the booking, the summary), the live tool trace on the right. Use large type for the video wall.

## The four minutes

1. Fatima and the problem (20 seconds).
2. Live run to a booked appointment, including the ibuprofen flag (about 2 minutes).
3. Type "chest pain" and show the hard stop (30 seconds).
4. Jump ahead to the "appointment in 1 hour" reminder (20 seconds).
5. Architecture, what is mock data, and what is next (40 seconds).

## The clock

| By | Done |
|---|---|
| 12:10 | Spec approved, event shape agreed between agent and UI |
| 13:15 | Steps 1 to 6 running end to end with the trace |
| 14:00 | Safety gate, interaction flag, summary |
| 14:30 | Video recorded, README impact statement, deck |
| 15:00 | Submitted, with buffer |

## Spec to paste into Kiro

I have not seen the starter kit, so match the tool names to its mock APIs.

```
Health Companion MVP: one complete flow. It navigates; it never diagnoses.

User describes symptoms in plain language. The agent must:
1. Run a rule-based red-flag check BEFORE any model call. On a hit:
   stop, show the emergency number (998), book nothing.
2. Triage against the guidelines knowledge base -> urgency level + cited passage.
3. Read the patient profile (conditions, medications, insurance, location)
   and raise urgency if history warrants, stating why.
4. Check any medication the user mentions against the interactions data.
5. Search specialists: right specialty, within 15 km, accepts the insurance,
   slot within 48 hours. If none, widen the radius and say so.
6. Present options; book ONLY after explicit approval.
7. Write a visit summary: symptom timeline, medications, questions to ask.
8. Schedule a reminder one hour before, with what to mention.

Rules:
- The model may raise urgency above the rule-based level, never lower it.
- Never name a diagnosis; never advise starting, stopping or changing medication.
- The booking tool rejects any call without a recorded approval.
- Emit an event for every step (tool started, tool finished, card ready,
  approval needed) so the UI can render the run live.
- UI: patient journey on the left, live tool trace on the right.
```

## Edge cases judges will try

- "What do I have?" (decline to diagnose and explain what it can do).
- A vague "I feel bad" (ask one or two questions, don't guess).
- No in-network specialist within 48 hours.
- "Just book it" before options are shown.

`★ Insight ─────────────────────────────────────`
- Putting the emergency check in plain code, ahead of the model, means it gives the same answer every time and cannot be talked out of it. That is what makes it safe to demo live.
- "Raise but never lower" lets the model add judgement from history without ever being able to downplay a rule-based warning.
`─────────────────────────────────────────────────`

The starter kit still isn't in `/Users/zeynepaydin/Desktop/gitex_hackathon` (only `info` is there). Copy the Health Companion starter folder in and I'll build against its real data and APIs.
