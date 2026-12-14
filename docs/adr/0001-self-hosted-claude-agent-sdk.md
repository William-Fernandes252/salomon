---
status: accepted
---

# Self-Hosted Claude Agent SDK Runtime

Salomon deploys a self-hosted agent runtime built on the Anthropic `claude-agent-sdk` (targeting Messages API `v2026-10-21`, Citations API, Files API, Message Batches API, and AWS Bedrock failover) rather than Anthropic Managed Agents or a provider-agnostic orchestration framework. This preserves full data sovereignty for self-hosted deployments, deterministic `PreToolUse`/`PostToolUse` guardrail hooks, zero-IPC in-process execution of the financial engine, and full alignment with the CCDV-F v1.1 architecture.

## Considered Options

- **Anthropic Managed Agents**: Eliminates loop hosting, but introduces remote state residency, blocks in-process native financial tools, and limits custom hook and memory control.
- **Provider-agnostic framework (e.g., LangGraph / PydanticAI)**: Easier multi-vendor model swaps, but sacrifices first-class Claude Agent SDK hooks, `create_sdk_mcp_server`, native Citations/Batches parity, and CCDV-F v1.1 alignment.

## Consequences

- Salomon owns agent session persistence, turn-budget enforcement, prompt-cache hierarchy, HTTP `429`/`529` backoff, and AWS Bedrock failover routing.
- Model aliases must remain environment-configured to accommodate Anthropic's 60-day deprecation cycle.
