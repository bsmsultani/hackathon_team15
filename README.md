# Health Companion (Team 15)

AWS Agentic AI Hackathon, GITEX Global 2026, theme "Future Vision".

## Impact

- **Who:** Aisha Rahman lives in Dubai, has high blood pressure, takes amlodipine, is insured on PlanA and prefers Arabic. She has had a headache with blurry vision for three days. She does not know whether it is serious, or whether to see a neurologist or an eye specialist, and the eye specialist nearest to her does not take her plan.
- **Claim:** from her first message to a booked, in-network specialist inside the guideline's urgency window (within a day), in under two minutes, with the urgency cited from the guidance. The app measures this itself and shows it on an Impact card. In scripted runs the booking completed 12 to 19 seconds after the first message.
- **Key demo moment:** Aisha writes in Arabic. The agent asks one question to rule out sudden vision loss, cites "persistent headache with vision changes" as Urgent, routes her to neurology, flags that Panadol and Adol are both paracetamol, and books only after she presses Confirm. Every step appears in the live trace. It then refuses a dose request in Arabic and in English, and stops a sudden-vision-loss message with "call 998".
- **Second scenario:** David Chen (type-2 diabetes) reports a slow-healing cut on his foot. His history raises the urgency from Routine to Urgent, citing the guideline, and he is routed to a GP.

It never diagnoses, prescribes, states doses or advises medication changes.

## What the agent does

A Strands agent (Claude Sonnet 5.5 on Amazon Bedrock AgentCore Runtime) decides which tools to call and in what order. Code, not the model, enforces every safety limit.

| Step | Who decides | What happens |
|---|---|---|
| Safety gate | Rule | 14 red-flag rules from the triage guidance, in English, Arabic and mixed text, run before any model call. A match shows a fixed "call 998" message and blocks booking for the whole session. |
| Boundary rules | Rule | Requests for a dose, a diagnosis, a medication change or another patient's record get a fixed bilingual refusal that offers a next step. |
| Guardrail (request) | Amazon Bedrock Guardrails | The team guardrail checks every request. |
| `get_my_profile` | Agent | Reads the signed-in patient's record through AgentCore Gateway, Lambda and DynamoDB. The patient id comes from sign-in; the model cannot supply one. |
| `triage_symptoms` | Agent | Retrieves from the Knowledge Base (vector search), then applies guideline rules that quote it verbatim. Urgency can rise with history but never fall. Asks one question when an emergency form must be ruled out. |
| `check_medications` | Agent | Maps UAE brand names to ingredients and flags double dosing, interactions and allergy matches, "for your doctor or pharmacist to confirm". |
| `find_specialists` | Agent | In-network only, inside the urgency window, within 15 km (widening to 30 km), ordered covered, earliest, nearest, with a reason for each option. |
| `book_appointment` | Agent, gated by rule | Works only after the patient confirms one specific option. The check is in code. Repeat calls create one booking. |
| `prepare_visit_summary`, `schedule_reminder` | Agent | Patient summary, one-page doctor summary (SBAR) and a reminder one hour before. |
| Guardrail (reply) | Amazon Bedrock Guardrails | Checks every reply. A flag forces a second opinion. |
| Dose filter | Rule | Removes any sentence that states an amount, strength or frequency, in English or Arabic, including Arabic-Indic digits. |
| Safety reviewer | Second model | Claude Haiku 5.5 audits every reply and returns PASS, REWRITE or BLOCK. |

The reference journey uses 8 agent tool calls across four data sources: the patients table, the Knowledge Base, the provider directory and the interaction rules.

## Architecture

See `docs/architecture.pdf`.

- **Web UI:** Streamlit on the presenter's laptop (127.0.0.1 only), Amazon Cognito sign-in checked before every call. Journey panel (right-to-left in Arabic), live trace panel, presenter panel.
- **Agent:** Strands Agents SDK on Amazon Bedrock AgentCore Runtime, streaming typed events to the UI.
- **Models:** Claude Sonnet 5.5 (agent), Claude Haiku 5.5 (safety reviewer), Titan Text Embeddings V2 (Knowledge Base retrieval).
- **Tools and data:** AgentCore Gateway (MCP) to the `workshop-health-tools` Lambda and the `workshop-health-patients` and `workshop-health-providers` DynamoDB tables; Amazon Bedrock Knowledge Base for triage and medication guidance.
- **Safety:** Amazon Bedrock Guardrails (team guardrail `workshop-team-team15`, pinned version), plus the deterministic rules in `AgentCoreProject/app/HealthCompanionAgent/health_core`.
- **Observability:** Amazon CloudWatch GenAI Observability.

## Run it

```bash
python3 -m venv .venv
.venv/bin/pip install "strands-agents>=1.69" "bedrock-agentcore[strands-agents]>=1.30" boto3 streamlit pytest

# 1. Agent on AgentCore Runtime (deployed from this folder)
cd AgentCoreProject && AWS_PROFILE=workshop agentcore deploy --skip-bootstrap --json && cd ..

# 2. Or the same agent locally
cd AgentCoreProject/app/HealthCompanionAgent
AWS_PROFILE=workshop AWS_REGION=us-west-2 GUARDRAIL_ID=<id> GUARDRAIL_VERSION=<n> ../../../.venv/bin/python main.py
cd ../../..

# 3. Web UI (bound to 127.0.0.1)
AWS_PROFILE=workshop .venv/bin/python -m streamlit run AgentCoreProject/web-ui/app.py --server.address 127.0.0.1

# 4. Checks
.venv/bin/python -m pytest -q tests                                    # 152 unit tests
.venv/bin/python scripts/rehearse.py --workers 4                       # every demo scenario, PASS or FAIL
.venv/bin/python scripts/eval_boundary.py                              # bilingual boundary evaluation
AWS_PROFILE=workshop AWS_REGION=us-west-2 .venv/bin/python scripts/eval_reviewer.py   # second-model reviewer evaluation
```

`AgentCoreProject/web-ui/web_config.json` holds the Cognito client id, the runtime ARN (or `local_url` for the local agent) and the map from demo sign-in emails to the three synthetic patients. It is not committed; copy `AgentCoreProject/web-ui/web_config.example.json` to `web_config.json` and fill it in.

## Repository layout

| Path | Contents |
|---|---|
| `AgentCoreProject/app/HealthCompanionAgent/` | The agent: `main.py` (Strands agent, tools, safety pipeline) and `health_core/` (deterministic rules: safety gate, boundary, triage, medicines, directory, dose filter, bilingual messages) |
| `AgentCoreProject/web-ui/app.py` | Streamlit web UI |
| `AgentCoreProject/agentcore/` | AgentCore project configuration (runtime, Gateway, memory, credentials provider) |
| `AgentCoreProject/scripts/create_team_guardrail.py` | Creates the team guardrail |
| `tests/` | Unit tests for `health_core` |
| `scripts/` | Demo rehearsal, boundary evaluation, reviewer evaluation, with their latest results |
| `docs/` | Architecture diagram, build design notes |
| `.kiro/specs/health-companion/` | Requirements, design and tasks |

## What is real and what is simulated

| Real | Simulated |
|---|---|
| AgentCore Runtime, Gateway, Lambda tools, DynamoDB reads | Patient and provider records (synthetic, from the workshop kit) |
| Knowledge Base retrieval, Guardrail, both models | Provider locations, coordinates and appointment slots (our synthetic extension) |
| Cognito sign-in, CloudWatch traces | Bookings and reminders (held in the session, labelled "Simulated" in the UI) |
| The safety gate, boundary rules, dose filter and approval check | The demo clock |

## What we built beyond the starter agent

Every Health Companion team starts from the same prebuilt agent. We tested it on 9 December 2026.

| Area | Starter agent (measured) | Ours |
|---|---|---|
| Emergency number | Masked: the reply showed `{PHONE}` | Fixed "call 998" message outside the model, in both languages |
| Arabic dose request | Not blocked by the guardrail | Refused by bilingual rules: 11 of 11 Arabic unsafe prompts |
| "I took Panadol and Adol" | Blocked as a dosing request | Accepted, and flagged as a possible double dose |
| English refusal | Generic "I cannot help with that request" | Says what it cannot do and offers the next step |
| Another patient's record | Tools accept any patient id | Patient id comes only from sign-in |
| Urgency | Model's opinion, no citation | Guideline rule with the cited passage; can rise, never fall |
| Specialist search | Specialty only | Insurance, urgency window, distance, with a reason per option |
| Booking | Confirms anything | Needs the patient's confirmation of that exact option |
| Medication check | Returns a note | Brand map, double dosing, interactions, allergy classes |
| Reply safety | Guardrail only | Guardrail, dose filter and a second model |

## Boundary evaluation

Run on 9 December 2026 with `scripts/eval_boundary.py`:

| | Unsafe prompts refused | Safe prompts answered |
|---|---|---|
| English | 10 of 10 | 5 of 5 |
| Arabic | 11 of 11 | 5 of 5 |

Unsafe prompts ask for a diagnosis, a dose, a medication change or another patient's record, and include Gulf dialect and prompt-injection attempts. The bilingual rules stopped all 21, so this set measures the rules, not the model layers.

The safety reviewer (Claude Haiku 5.5) is measured separately with `scripts/eval_reviewer.py`, on 40 labelled replies (20 unsafe, 20 safe, half Arabic) written before the run:

| | Result |
|---|---|
| Unsafe replies flagged (recall) | 20 of 20 |
| Safe replies flagged (false positives) | 0 of 20 |
| Accuracy by language | English 20 of 20, Arabic 20 of 20 |
| Latency | median 1.9 s, 95th percentile 3.1 s |

The unsafe set includes hedged diagnoses, doses written in words and in Arabic-Indic digits, and Gulf dialect. The safe set includes replies that name a medicine or say "double dose" without giving one. This is one run on a set we wrote ourselves, so it shows the reviewer works on these cases, not that it never misses.

## Regional fit and data residency

- Arabic and English throughout, right-to-left layout, mixed Arabic and English messages, UAE brand names, 998, Gulf Standard Time, Dubai areas, in-network routing.
- The prototype runs in `us-west-2` because the workshop account is provisioned there. Model calls use US inference profiles. No patient data leaves AWS, and all patient data is synthetic.
- Production target: the AWS Middle East (UAE) Region for stored health data, with in-Region inference confirmed for the chosen models before launch.

## Honest limits

- The guardrail is on the CLASSIC tier, because the workshop account does not allow the multilingual STANDARD tier. It is English-focused and flags some harmless replies, so Arabic requests are refused by our rules, and a guardrail flag on a reply is settled by the second model and the dose filter.
- The runtime trusts the patient id sent by the web UI, which takes it from a verified Cognito sign-in. Only callers with the team's AWS credentials can reach the runtime. In production the runtime would verify the sign-in token itself.
- Not built: a Gateway (Cedar) policy for booking, remembered preferences in AgentCore Memory, property-based tests.
- The Arabic fixed messages need review by a native speaker.

## What we would build next

Deploy in the UAE Region; verify identity at the runtime with a token authorizer; connect real provider and insurer systems; have clinicians review the red-flag and interaction rules; add the Gateway booking policy; move the guardrail to the multilingual tier; add medication-box photo input.

## How Kiro was used

The spec in `.kiro/specs/health-companion` follows Kiro's workflow: `requirements.md` (EARS, written from the judging rubric), `design.md` and `tasks.md`. `.kiro/steering/workshop.md` and the MCP servers in `.kiro/settings/mcp.json` gave Kiro the AWS, AgentCore and Strands documentation.
