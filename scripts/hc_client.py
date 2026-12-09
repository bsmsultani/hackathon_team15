"""Tiny stdlib client for the Health Companion runtime (local or tunnelled).

send(payload) POSTs JSON to /invocations and returns the list of streamed Events
(each SSE `data: {...}` line parsed as JSON).
"""

from __future__ import annotations

import json
import os
import urllib.request
import uuid
from typing import Any

URL = os.environ.get("HC_URL", "http://127.0.0.1:8080/invocations")


def new_session() -> str:
    return str(uuid.uuid4())


def send(payload: dict[str, Any], timeout: float = 240.0) -> list[dict[str, Any]]:
    payload = dict(payload)
    payload.setdefault("session_id", new_session())
    req = urllib.request.Request(
        URL,
        data=json.dumps(payload).encode(),
        headers={
            "Content-Type": "application/json",
            "Accept": "text/event-stream",
            "X-Amzn-Bedrock-AgentCore-Runtime-Session-Id": payload["session_id"],
        },
    )
    events: list[dict[str, Any]] = []
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        for raw in resp:
            line = raw.decode("utf-8", "replace").strip()
            if not line.startswith("data:"):
                continue
            body = line[5:].strip()
            if not body:
                continue
            try:
                e = json.loads(body)
                e = json.loads(e) if isinstance(e, str) else e
            except json.JSONDecodeError:
                continue
            if isinstance(e, dict):
                events.append(e)
    return events


def cards(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [e.get("payload", {}) for e in events if e.get("type") == "card"]


def card_kinds(events: list[dict[str, Any]]) -> list[str]:
    return [c.get("kind", "") for c in cards(events)]


def types(events: list[dict[str, Any]]) -> list[str]:
    return [e.get("type", "") for e in events]


def assistant_text(events: list[dict[str, Any]]) -> str:
    return "\n".join(
        str(e.get("payload", {}).get("text", "")) for e in events if e.get("type") == "assistant_message"
    ).strip()


def agent_tool_calls(events: list[dict[str, Any]]) -> int:
    return sum(
        1 for e in events if e.get("type") == "tool_start" and e.get("payload", {}).get("kind") == "agent"
    )


def errors(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [e.get("payload", {}) for e in events if e.get("type") == "error"]


def reachable(timeout: float = 3.0) -> bool:
    """True if the runtime answers GET /ping (same host as URL)."""
    ping = URL.rsplit("/invocations", 1)[0] + "/ping"
    try:
        with urllib.request.urlopen(ping, timeout=timeout) as resp:
            return resp.status == 200
    except Exception:  # noqa: BLE001
        return False
