# Continuous Evaluation Harness (`evals/`)

Scaffold for Salomon's 50-case stratified Golden Set and three-tier evaluation gates (see Section 9.2 of [c4-architecture-document.md](../docs/c4-architecture-document.md)):

- **Tier 1 (Zero API Cost):** Deterministic Rust `rust_decimal` math reconciliation, Pydantic grounding invariants, Workspace RLS isolation, and bounding-box anchor checks.
- **Tier 2 (Phase 4 — Anthropic Message Batches API):** Calibrated Haiku 5.5 Batch LLM-as-judge with 10% Opus 5.5 calibration (`>= 0.85` target alignment).
- **Tier 3 (Phase 4 — Headless `claude -p`):** Automated PR governance review against `AGENTS.md`, `GLOSSARY.md`, `docs/adr/`, and `.claude/settings.json`.
