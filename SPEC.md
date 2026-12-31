# Aegis — Spec: Deterministic Trace Audit (Milestone 1 + Roadmap)

## Problem Statement

Agent traces record what an agent *claims* it did, but nothing verifies that the claimed mutations actually landed in filesystem, APIs, or databases. Agents hallucinate tool success, create undeclared side effects, and leave phantom actions — all while traces look green. Existing observability tools (Phoenix, Langfuse, Braintrust) answer "what happened," not "did it actually happen and is it allowed."

## Solution

A deterministic, offline, CI-gatable post-execution audit layer: ingest an OTLP/OpenInference trace plus an observed state snapshot plus declarative rules, classify every divergence into `MATCH / DRIFT / UNDECLARED_SIDE_EFFECT / PHANTOM_ACTION / POLICY_VIOLATION`, and emit JSON/Markdown reports with exit codes.

## User Stories

1. As a CI engineer, I want `aegis audit` to exit non-zero on any non-MATCH finding, so that bad agent runs block merges.
2. As a reviewer, I want a Markdown report of findings, so that I can read audit results in a PR.
3. As an agent developer, I want to parse Phoenix-exported OTLP JSON, so that I can audit real runs.
4. As a compliance officer, I want policy rules (`no-writes-outside-workspace`), so that scope violations are flagged.
5. As a developer, I want `aegis inspect` to summarize a trace, so that I can debug parsing.
6. As a developer, I want `aegis demo` to run offline, so that I can see Aegis without API keys.
7. As a tester, I want deterministic fixtures, so that audits are reproducible.
8. As a platform engineer, I want M2 live OTLP ingestion, so that audits run against live collectors.
9. As a platform engineer, I want Phoenix annotation export, so that findings appear in Phoenix UI.
10. As an agent author, I want runner hooks (M3), so that spans are emitted automatically.

## Implementation Decisions

- New package `src/aegis/trace_audit/` (models, parser, state, rules, reconciler).
- Pydantic v2 `use_enum_values=True` for JSON-friendly enums.
- Severity enum drives verdict: any non-MATCH => FAIL.
- Rule engine evaluates file/tool/http/trace invariants; auto-detects undeclared side effects and phantom actions.
- Policy layer overrides severity to `POLICY_VIOLATION`.
- CLI via Typer; `Path` import already present.
- Fixtures under `tests/fixtures/{traces,states}` + `rules.json`.

## Testing Decisions

- Tests target external behavior (CLI exit codes, report verdict/severity), not internals.
- Prior art: existing `tests/test_cli.py` patterns with `CliRunner`.
- All tests offline, no API keys, no network.

## Out of Scope (M1)

- Live OTLP collector ingestion (M2)
- Phoenix client calls (M2)
- LLM-as-judge (M3)
- Agent runner hooks (M3)
- DB drivers beyond snapshot JSON
- Network calls in tests

## Further Notes

PRD.md is the engineering spec; this SPEC.md is the feature spec. Both kept as local private docs (not committed). Milestone 1 shipped via PR #1.
