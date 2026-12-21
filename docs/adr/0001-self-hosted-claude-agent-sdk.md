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
- Single-shot grounded extraction (ADR-0003: Files API + Citations + `output_config`) is not an agent loop, so it calls the Anthropic Messages/Files APIs directly through the SDK client with bounded exponential-backoff retries on `429`/`529` (`SALOMON_ANTHROPIC_MAX_RETRIES`); model IDs and price estimates come from `SalomonSettings`. Bedrock failover remains owned by the agent runtime and is not yet wired into extraction.
