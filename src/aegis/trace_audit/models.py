"""Pydantic v2 data contracts for Aegis trace audit (Milestone 1)."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field, model_validator


def _now() -> datetime:
    return datetime.now(tz=timezone.utc)


def _new_id() -> str:
    return str(uuid.uuid4())


class SpanKind(str, Enum):
    LLM = "LLM"
    TOOL = "TOOL"
    CHAIN = "CHAIN"
    AGENT = "AGENT"
    RETRIEVER = "RETRIEVER"
    EMBEDDING = "EMBEDDING"
    RERANKER = "RERANKER"


class FindingSeverity(str, Enum):
    MATCH = "MATCH"
    DRIFT = "DRIFT"
    UNDECLARED_SIDE_EFFECT = "UNDECLARED_SIDE_EFFECT"
    PHANTOM_ACTION = "PHANTOM_ACTION"
    POLICY_VIOLATION = "POLICY_VIOLATION"


class AuditVerdict(str, Enum):
    PASS = "PASS"
    FAIL = "FAIL"


class Span(BaseModel):
    span_id: str
    trace_id: str
    parent_span_id: str | None = None
    name: str = ""
    kind: SpanKind = SpanKind.CHAIN
    attributes: dict[str, Any] = Field(default_factory=dict)
    status_code: str = "OK"
    status_message: str | None = None
    start_time: datetime | None = None
    end_time: datetime | None = None
    events: list[dict[str, Any]] = Field(default_factory=list)

    model_config = {"use_enum_values": True}


class Trace(BaseModel):
    trace_id: str
    resource: dict[str, Any] = Field(default_factory=dict)
    spans: list[Span] = Field(default_factory=list)

    @model_validator(mode="after")
    def spans_belong_to_trace(self) -> "Trace":
        for s in self.spans:
            if s.trace_id != self.trace_id:
                s.trace_id = self.trace_id
        return self


class FileState(BaseModel):
    path: str
    exists: bool = True
    sha256: str | None = None
    size: int | None = None
    content_preview: str | None = None


class HttpReceipt(BaseModel):
    method: str
    url: str
    status_code: int
    body_preview: str | None = None


class ToolReceipt(BaseModel):
    tool_name: str
    input_preview: str | None = None
    output_preview: str | None = None
    success: bool = True


class ObservedState(BaseModel):
    snapshot_id: str = Field(default_factory=_new_id)
    captured_at: datetime = Field(default_factory=_now)
    files: dict[str, FileState] = Field(default_factory=dict)
    http_receipts: list[HttpReceipt] = Field(default_factory=list)
    tool_receipts: list[ToolReceipt] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)


class AuditRule(BaseModel):
    rule_id: str = Field(default_factory=_new_id)
    description: str
    target: str  # "file" | "http" | "tool" | "trace"
    # declarative predicate: {"path": ..., "must_exist": bool, "sha256": ...}
    # or {"tool": ..., "must_be_called": bool}
    # or {"http": {"url_contains": ..., "status_code": int}}
    predicate: dict[str, Any] = Field(default_factory=dict)
    severity_on_fail: FindingSeverity = FindingSeverity.DRIFT
    policy: str | None = None  # e.g. "no-writes-outside-workspace"


class Finding(BaseModel):
    finding_id: str = Field(default_factory=_new_id)
    severity: FindingSeverity
    summary: str
    rule_id: str | None = None
    evidence_trace: dict[str, Any] = Field(default_factory=dict)
    evidence_state: dict[str, Any] = Field(default_factory=dict)
    remediation: str | None = None


class AuditReport(BaseModel):
    audit_id: str = Field(default_factory=_new_id)
    trace_id: str
    started_at: datetime = Field(default_factory=_now)
    finished_at: datetime | None = None
    findings: list[Finding] = Field(default_factory=list)
    counts: dict[str, int] = Field(default_factory=dict)
    verdict: AuditVerdict = AuditVerdict.PASS
    exit_code: int = 0

    def compute_counts(self) -> None:
        counts: dict[str, int] = {s.value: 0 for s in FindingSeverity}
        for f in self.findings:
            counts[f.severity.value] = counts.get(f.severity.value, 0) + 1
        self.counts = counts
        # verdict: any non-MATCH severity => FAIL
        if any(f.severity != FindingSeverity.MATCH for f in self.findings):
            self.verdict = AuditVerdict.FAIL
            self.exit_code = 1
        else:
            self.verdict = AuditVerdict.PASS
            self.exit_code = 0
        self.finished_at = _now()
