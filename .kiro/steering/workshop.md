---
inclusion: always
---

# AWS Agentic AI Hackathon

- Consult the AWS, Bedrock AgentCore, and Strands documentation via MCP before writing code that uses their APIs.
- Use Python type hints and short comments where the code needs explanation.
- Define agent tools with the Strands `@tool` decorator.
- Run workshop AWS operations in `us-west-2` using the `workshop` profile. Include `--no-cli-pager` in AWS CLI commands.
- Read workshop resource identifiers from Systems Manager Parameter Store and keep credentials outside the repository.
- Keep code focused on the feature the team is demonstrating.
