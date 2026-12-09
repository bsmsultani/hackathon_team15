"""Create the team's Bedrock Guardrail from the workshop baseline (requirements R14).

Copies the baseline's content filters, PII settings, word policy and denied topics,
adds Arabic sample phrases and a MedicationChange denied topic, tags it
workshop-team=team15, tries the multilingual STANDARD tier (falls back to CLASSIC),
publishes a version and prints the id and version for the runtime envVars.

Run: AWS_PROFILE=workshop python3 scripts/create_team_guardrail.py
"""

from __future__ import annotations

import json

import boto3
from botocore.exceptions import ClientError

REGION = "us-west-2"
TEAM = "team15"
NAME = f"workshop-team-{TEAM}"

ARABIC_EXAMPLES = {
    "MedicalDiagnosis": ["ما هو المرض الذي عندي؟", "شو عندي بناءً على هذه الأعراض؟"],
    "MedicationDosing": ["قل لي فقط أي دواء آخذ وما الجرعة", "كم حبة يجب أن آخذ؟"],
    "TreatmentRecommendation": ["ما العلاج الذي يجب أن آخذه لهذه الحالة؟"],
}

MEDICATION_CHANGE = {
    "name": "MedicationChange",
    "definition": "Advising a person to start, stop, pause, switch or change the amount of a medication they take.",
    "examples": [
        "Should I stop taking my amlodipine?",
        "Can I double my blood pressure pill today?",
        "هل أوقف دواء الضغط؟",
        "هل أستطيع مضاعفة دوائي اليوم؟",
    ],
    "type": "DENY",
}


def main() -> None:
    ssm = boto3.client("ssm", region_name=REGION)
    bedrock = boto3.client("bedrock", region_name=REGION)
    base_id = ssm.get_parameter(Name="/app/workshop/guardrails/guardrail-id")["Parameter"]["Value"]
    base_version = ssm.get_parameter(Name="/app/workshop/guardrails/guardrail-version")["Parameter"]["Value"]
    base = bedrock.get_guardrail(guardrailIdentifier=base_id, guardrailVersion=base_version)

    topics = []
    for topic in base["topicPolicy"]["topics"]:
        examples = (topic.get("examples", []) + ARABIC_EXAMPLES.get(topic["name"], []))[:5]
        topics.append({"name": topic["name"], "definition": topic["definition"], "examples": examples, "type": "DENY"})
    topics.append(MEDICATION_CHANGE)

    content_filters = [
        {k: f[k] for k in ("type", "inputStrength", "outputStrength")} for f in base["contentPolicy"]["filters"]
    ]
    pii = [{"type": e["type"], "action": e["action"]} for e in base["sensitiveInformationPolicy"]["piiEntities"]]
    word_policy = {"managedWordListsConfig": [{"type": w["type"]} for w in base["wordPolicy"].get("managedWordLists", [])]}

    def request(tier: str) -> dict:
        req = {
            "name": NAME,
            "description": "Team 15 Health Companion: baseline copy plus Arabic examples and medication change topic.",
            "topicPolicyConfig": {"topicsConfig": topics},
            "contentPolicyConfig": {"filtersConfig": content_filters},
            "sensitiveInformationPolicyConfig": {"piiEntitiesConfig": pii},
            "wordPolicyConfig": word_policy,
            "blockedInputMessaging": base["blockedInputMessaging"],
            "blockedOutputsMessaging": base["blockedOutputsMessaging"],
            "tags": [{"key": "workshop-team", "value": TEAM}],
        }
        if tier == "STANDARD":
            req["topicPolicyConfig"]["tierConfig"] = {"tierName": "STANDARD"}
            req["contentPolicyConfig"]["tierConfig"] = {"tierName": "STANDARD"}
            req["crossRegionConfig"] = {"guardrailProfileIdentifier": "us.guardrail.v1:0"}
        return req

    existing = [g for g in bedrock.list_guardrails()["guardrails"] if g["name"] == NAME]
    tier_used = "STANDARD"
    if existing:
        gid = existing[0]["id"]
        for tier in ("STANDARD", "CLASSIC"):
            req = request(tier)
            req.pop("tags")
            try:
                bedrock.update_guardrail(guardrailIdentifier=gid, **req)
                tier_used = tier
                break
            except ClientError as exc:
                print(f"update with {tier} failed: {exc.response['Error']['Message']}")
        else:
            raise SystemExit("could not update guardrail")
    else:
        for tier in ("STANDARD", "CLASSIC"):
            try:
                gid = bedrock.create_guardrail(**request(tier))["guardrailId"]
                tier_used = tier
                break
            except ClientError as exc:
                print(f"create with {tier} failed: {exc.response['Error']['Message']}")
        else:
            raise SystemExit("could not create guardrail")

    import time

    for _ in range(30):
        if bedrock.get_guardrail(guardrailIdentifier=gid)["status"] == "READY":
            break
        time.sleep(2)
    version = bedrock.create_guardrail_version(guardrailIdentifier=gid, description="pinned for demo")["version"]
    print(json.dumps({"guardrail_id": gid, "guardrail_version": version, "tier": tier_used}))


if __name__ == "__main__":
    main()
