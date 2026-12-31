"""Trace parser: OTLP JSON / OpenInference spans -> Trace model."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .models import Span, SpanKind, Trace


_OI_KIND_MAP = {
    "LLM": SpanKind.LLM,
    "TOOL": SpanKind.TOOL,
    "CHAIN": SpanKind.CHAIN,
    "AGENT": SpanKind.AGENT,
    "RETRIEVER": SpanKind.RETRIEVER,
    "EMBEDDING": SpanKind.EMBEDDING,
    "RERANKER": SpanKind.RERANKER,
}


def _ns_to_dt(ns: Any) -> Any:
    if ns is None or ns == 0:
        return None
    try:
        from datetime import datetime, timezone
        return datetime.fromtimestamp(int(ns) / 1e9, tz=timezone.utc)
    except (ValueError, OSError, OverflowError):
        return None


def parse_span_dict(raw: dict[str, Any]) -> Span:
    attrs = raw.get("attributes", {}) or {}
    # OTLP attribute form: [{"key": k, "value": {"stringValue": v}}]
    if isinstance(attrs, list):
        flat: dict[str, Any] = {}
        for item in attrs:
            k = item.get("key")
            v = item.get("value", {})
            if "stringValue" in v:
                flat[k] = v["stringValue"]
            elif "intValue" in v:
                flat[k] = v["intValue"]
            elif "boolValue" in v:
                flat[k] = v["boolValue"]
            elif "doubleValue" in v:
                flat[k] = v["doubleValue"]
            else:
                flat[k] = v
        attrs = flat
    kind_raw = str(attrs.get("openinference.span.kind", raw.get("kind", "CHAIN"))).upper()
    kind = _OI_KIND_MAP.get(kind_raw, SpanKind.CHAIN)
    ctx = raw.get("context", {}) or {}
    span_id = str(ctx.get("span_id") or raw.get("span_id") or raw.get("spanId") or "")
    trace_id = str(ctx.get("trace_id") or raw.get("trace_id") or raw.get("traceId") or "")
    parent = raw.get("parent_id") or raw.get("parentSpanId") or raw.get("parentId")
    status = raw.get("status", {}) or {}
    start = raw.get("start_time") or raw.get("startTimeUnixNano") or raw.get("startTime")
    end = raw.get("end_time") or raw.get("endTimeUnixNano") or raw.get("endTime")
    return Span(
        span_id=span_id,
        trace_id=trace_id,
        parent_span_id=str(parent) if parent else None,
        name=raw.get("name", "") or "",
        kind=kind,
        attributes=attrs,
        status_code=str(status.get("status_code", status.get("code", "OK"))).upper() if isinstance(status, dict) else str(status).upper() or "OK",
        status_message=status.get("description") if isinstance(status, dict) else None,
        start_time=_ns_to_dt(start),
        end_time=_ns_to_dt(end),
        events=raw.get("events", []) or [],
    )


def parse_trace_dict(raw: dict[str, Any]) -> Trace:
    # OTLP resourceSpans wrapper
    if "resourceSpans" in raw:
        spans: list[Span] = []
        trace_id = raw.get("trace_id") or ""
        resource: dict[str, Any] = {}
        for rs in raw["resourceSpans"]:
            res = rs.get("resource", {}) or {}
            resource = res.get("attributes", res) if isinstance(res, dict) else res
            for ss in rs.get("scopeSpans", []) or rs.get("instrumentationLibrarySpans", []):
                for s in ss.get("spans", []):
                    sp = parse_span_dict(s)
                    if not trace_id:
                        trace_id = sp.trace_id
                    spans.append(sp)
        if not trace_id and spans:
            trace_id = spans[0].trace_id
        return Trace(trace_id=trace_id or "unknown", resource=resource if isinstance(resource, dict) else {}, spans=spans)

    trace_id = raw.get("trace_id") or raw.get("traceId") or (raw.get("spans", [{}])[0].get("trace_id") if raw.get("spans") else "")
    spans = [parse_span_dict(s) for s in raw.get("spans", [])]
    if not trace_id and spans:
        trace_id = spans[0].trace_id
    return Trace(trace_id=trace_id or "unknown", resource=raw.get("resource", {}) or {}, spans=spans)


def parse_trace_file(path: str | Path) -> Trace:
    p = Path(path)
    with p.open("r", encoding="utf-8") as f:
        raw = json.load(f)
    if isinstance(raw, list):
        # list of spans
        return parse_trace_dict({"spans": raw})
    return parse_trace_dict(raw)
