# Health Companion web UI (`AgentCoreProject/web-ui/app.py`)

Single-file Streamlit app (deps: `streamlit`, `boto3`). Journey_Panel (left, chat + cards, RTL in Arabic), Trace_Panel (right, always LTR/English, live tool-call counter and AGENT/RULE badges), Presenter_Panel (sidebar).

## Configure

`web_config.json` sits next to `app.py` (owned by the team lead, never commit it):

```json
{
  "client_id": "<Cognito public app client id>",
  "runtime_arn": "arn:aws:bedrock-agentcore:<region>:<acct>:runtime/<id>",
  "local_url": "http://127.0.0.1:8080/invocations",
  "patients": {"aisha@example.com": "PAT-01", "david@example.com": "PAT-02", "omar@example.com": "PAT-03"},
  "patient_langs": {"PAT-01": "ar", "PAT-02": "en", "PAT-03": "ar"}
}
```

Optional: `"region"` (default is the region in `runtime_arn`), `"cognito_region"`. `WEB_CONFIG=/path/to.json` overrides the location.

## Run (live)

```bash
cd <repo root>
.venv/bin/python -m streamlit run web-ui/app.py --server.address 127.0.0.1 --server.port 8501
```

- With `local_url` set: POSTs the payload to the local agent server (headers `Content-Type: application/json`, `Accept: text/event-stream`, `X-Amzn-Bedrock-AgentCore-Runtime-Session-Id`) and streams the SSE `data:` lines live. Only loopback http(s) URLs are accepted; env proxies and redirects are ignored, so the payload never leaves the machine.
- Without `local_url`: boto3 `invoke_agent_runtime` against `runtime_arn` (your local AWS credentials, SigV4).
- An agent that does not emit Events still works: plain text or a JSON string reply is shown as an assistant message, and streamed text chunks merge into one bubble.
- The sidebar shows which endpoint is in use.

## Run (offline mock, no Cognito, no AWS)

```bash
cd <repo root>
HC_MOCK=1 .venv/bin/python -m streamlit run web-ui/app.py --server.address 127.0.0.1 --server.port 8502
```

Streams a canned Aisha Reference_Flow so you can rehearse the layout: headache (profile + clarify question), "not sudden" (urgency + options + approval), Painkillers (warning), Confirm (booking, summary, SBAR, impact), Advance clock (reminder), Dose (refusal), Other patient's record (refusal), Emergency (998 card). A yellow "OFFLINE MOCK" tag is shown in the header. Never use the mock for the recorded demo (R31.4).

## Security model (from the kit)

- Cognito `USER_PASSWORD_AUTH` sign-in (handles `NEW_PASSWORD_REQUIRED`).
- `GetUser` re-verifies the token before **every** agent call (prompts, Confirm, Advance clock, Reset). Failure clears the session (fail closed).
- `patient_id` comes only from the verified `email` attribute via `patients`. An unmapped email, or a non-seeded id, never reaches the agent.
- All dynamic text is `html.escape`d (XSS-safe); Latin items in Arabic cards are wrapped in `<bdi>`.

## Presenter notes

- The language toggle defaults to the patient's language (`patient_langs`) and can be switched at any time.
- "Answer: not sudden" and "Painkillers" send the Arabic text when the display language is Arabic, otherwise the English text.
- Wait for the trace to show `IDLE` (a `done` event) before clicking again. Clicking during streaming restarts the page and drops the rest of that turn's events from the UI. The runtime still finishes the turn.
- Reset sends `action=reset` with the old session id, then starts a new session id and clears the panels.
- Panel height: `HC_PANEL_HEIGHT` (px, default 640). For a 1080p wall in full-screen browser, 640 to 700 works.
