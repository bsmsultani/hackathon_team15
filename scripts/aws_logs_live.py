"""Live, readable tail of the deployed agent's AWS logs (Amazon CloudWatch Logs).

Shows, as they happen: the AgentCore Runtime invocation, model calls, tool calls, Gateway (MCP) calls,
Knowledge Base retrievals and Guardrail checks recorded for the deployed Health Companion agent, plus the
Lambda behind the Gateway.

Run:  AWS_PROFILE=workshop .venv/bin/python scripts/aws_logs_live.py
"""
from __future__ import annotations

import json
import sys
import time

import boto3

REGION = "us-west-2"
RUNTIME_GROUP = "/aws/bedrock-agentcore/runtimes/AgentCoreProject_default_HealthCompanionAgent-SAOwRp4kPk-DEFAULT"
LAMBDA_GROUP = "/aws/lambda/workshop-health-tools"
GST = 4 * 3600

C = {"dim": "\033[2m", "tool": "\033[1;94m", "mcp": "\033[92m", "model": "\033[95m", "guard": "\033[93m", "kb": "\033[96m", "off": "\033[0m"}
SKIP = ("execute_event_loop_cycle", "mcp.session", "SSM.", "CreateWorkloadIdentity", "GetWorkloadAccessToken", "POST /mcp", "GET /mcp")


def colour(name: str) -> str:
    if name.startswith("execute_tool"):
        return C["tool"]
    if name.startswith("mcp "):
        return C["mcp"]
    if "ApplyGuardrail" in name:
        return C["guard"]
    if "Retrieve" in name:
        return C["kb"]
    if name.startswith("chat ") or name.startswith("invoke_agent"):
        return C["model"]
    return ""


def clock(ms: float) -> str:
    return time.strftime("%H:%M:%S", time.gmtime(ms / 1000 + GST))


def span_line(message: str) -> str | None:
    try:
        d = json.loads(message)
    except ValueError:
        return None
    name = d.get("name")
    if not name or "traceId" not in d or name == "chat" or any(s in name for s in SKIP):
        return None
    start = int(d.get("startTimeUnixNano", 0))
    dur = (int(d.get("endTimeUnixNano", start)) - start) / 1e6
    attrs = d.get("attributes") or {}
    extra = ""
    if name.startswith("invoke_agent"):
        extra = f'  {C["dim"]}{attrs.get("gen_ai.usage.input_tokens", "?")} tokens in · {attrs.get("gen_ai.usage.output_tokens", "?")} out{C["off"]}'
    indent = "  " if name.startswith("mcp ") or "Retrieve" in name else ""
    return f'{C["dim"]}{clock(start / 1e6)}{C["off"]}  {dur:7.0f} ms  {indent}{colour(name)}{name}{C["off"]}{extra}'


def lambda_line(event: dict) -> str | None:
    msg = event["message"]
    if not msg.startswith("REPORT"):
        return None
    dur = msg.split("Duration: ")[1].split(" ms")[0] if "Duration: " in msg else "?"
    return f'{C["dim"]}{clock(event["timestamp"])}{C["off"]}  {float(dur):7.0f} ms  {C["mcp"]}Lambda workshop-health-tools{C["off"]}  {C["dim"]}Gateway target → DynamoDB{C["off"]}'


def main() -> None:
    logs = boto3.client("logs", region_name=REGION)
    since = int(time.time() * 1000) - (int(sys.argv[1]) if len(sys.argv) > 1 else 15) * 1000
    seen: set[str] = set()
    print(f'{C["dim"]}Amazon CloudWatch Logs · {REGION} · {RUNTIME_GROUP}{C["off"]}')
    print(f'{C["dim"]}Waiting for the deployed agent… (Ctrl+C to stop){C["off"]}\n')
    while True:
        rows = []
        for group, render in ((RUNTIME_GROUP, lambda e: span_line(e["message"])), (LAMBDA_GROUP, lambda_line)):
            try:
                pages = logs.get_paginator("filter_log_events").paginate(logGroupName=group, startTime=since, PaginationConfig={"MaxItems": 2000})
                for page in pages:
                    for event in page["events"]:
                        if event["eventId"] in seen:
                            continue
                        seen.add(event["eventId"])
                        line = render(event)
                        if line:
                            rows.append((event["timestamp"], line))
            except Exception as exc:  # noqa: BLE001 - keep tailing; show what went wrong once per poll
                rows.append((int(time.time() * 1000), f'{C["dim"]}{type(exc).__name__}: {str(exc)[:90]}{C["off"]}'))
        for _, line in sorted(rows):
            print(line, flush=True)
        since = int(time.time() * 1000) - 90_000  # overlap: CloudWatch delivers a few seconds late
        time.sleep(2)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print()
