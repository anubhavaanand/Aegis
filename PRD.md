# Aegis — Product Requirements Document

**Version:** 0.1 (Milestone 1 scope)
**Status:** Draft for implementation
**Owner:** Aegis Contributors

## 1. Problem & Differentiator

Raw LLM traces (OpenTelemetry / OpenInference spans) record *what an agent said it did*. They do not prove *what actually changed* in the filesystem, database, or external APIs. Agents hallucinate tool success, silently fail side effects, drift from approved schemas, and violate policy — all while producing green-looking traces.

**Aegis is the deterministic post-execution state reconciliation and trace audit layer.** It ingests a trace (OTLP JSON / OpenInference spans / Arize Phoenix export) plus a post-execution state snapshot, runs declarative invariant rules, and classifies every divergence between *trace-claimed mutations* and *observed state*.

Differentiator vs. Phoenix/Langfuse/Braintrust/Inspect AI: those answer "what happened." Aegis answers "did it actually happen, and is it allowed" — deterministic, offline, CI-gatable, no LLM in the loop for v0.1.

## 2. Target Users & Core Use Cases

- **Local CI/CD agent regression checks** — gate PRs on `aegis audit` exit codes.
- **Post-run safety/compliance audits** — produce structured JSON + Markdown reports for reviewers.
- **Arize Phoenix trace enrichment** — import Phoenix-exported spans, annotate findings back.

## 3. System Architecture & Data Flow

```
Trace (OTLP JSON / OpenInference / Phoenix export)
   + State snapshot (files, HTTP receipts, DB rows)
   + Audit rules (declarative invariants)
        │
        ▼
  Trace Parser  ──►  EvidenceEvents (normalized)
        │
        ▼
  State Snapshot Loader  ──►  ObservedState
        │
        ▼
  Reconciliation Engine
   ├─ trace-claimed mutations vs observed state
   ├─ rule evaluation (file/HTTP/DB/tool contracts)
   └─ severity classification
        │
        ▼
  Findings (MATCH / DRIFT / UNDECLARED_SIDE_EFFECT / PHANTOM_ACTION / POLICY_VIOLATION)
        │
        ▼
  Output: JSON report, Markdown summary, OTel annotation (M2), exit code
```

## 4. Data Contracts (Pydantic v2)

- `Trace` / `Span`: OpenInference-aligned span records (span_id, trace_id, parent, kind, attributes, status, timestamps, events).
- `StateSnapshot`: observed post-execution state — `files: dict[path, FileState]`, `http_receipts`, `db_rows`, `tool_receipts`.
- `AuditRule`: declarative invariant — `rule_id`, `description`, `target` (file/http/db/tool), `predicate`, `severity_on_fail`, `policy`.
- `Finding`: `finding_id`, `severity`, `summary`, `evidence_trace`, `evidence_state`, `rule_id`, `remediation`.
- `AuditReport`: `audit_id`, `trace_id`, `started_at`, `findings`, `counts`, `verdict` (PASS/FAIL), `exit_code`.

Severity enum: `MATCH`, `DRIFT`, `UNDECLARED_SIDE_EFFECT`, `PHANTOM_ACTION`, `POLICY_VIOLATION`.

## 5. CLI Surface (`aegis`)

- `aegis audit --trace <path> --state <path> [--rules <path>] [--format json|md] [--out <path>]` — run audit, exit 0 on PASS else 1 (2 on error).
- `aegis inspect <trace>` — print parsed trace summary.
- `aegis demo` — run bundled offline fixtures, print report.

## 6. Non-Goals (v0.1)

No live OTLP collector ingestion (M2), no Phoenix client calls (M2), no LLM-as-judge (M3), no agent runner hooks (M3), no database drivers beyond snapshot JSON, no network calls in tests.

## 7. Verification & Testing Plan

Deterministic offline fixtures: `tests/fixtures/trace_clean.json`, `trace_drift.json`, `state_*.json`, `rules.yaml`. pytest targets: parser round-trip, rule engine, reconciler classification, CLI exit codes. Zero network, zero API keys, zero flake.

## 8. Phased Roadmap

- **M1 (this):** Core schemas + offline trace parser + state reconciler + CLI + pytest suite.
- **M2:** Live OTLP / Arize Phoenix integration + annotation export.
- **M3:** Real agent runner hooks & benchmarks.
