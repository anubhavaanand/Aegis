"""OTLP JSON/HTTP ingestion: file or directory -> normalized Trace."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Iterable

from .models import Trace
from .parser import parse_trace_file


def _iter_json_files(path: Path) -> Iterable[Path]:
    if path.is_file():
        yield path
        return
    for p in sorted(path.rglob("*.json")):
        if p.is_file():
            yield p


def ingest_otlp(input_path: str | Path, out_path: str | Path | None = None) -> Trace:
    p = Path(input_path)
    files = list(_iter_json_files(p))
    if not files:
        raise FileNotFoundError(f"No JSON files found in {input_path}")

    traces = [parse_trace_file(f) for f in files]
    if len(traces) == 1:
        trace = traces[0]
    else:
        spans = []
        trace_id = traces[0].trace_id
        for t in traces:
            if t.trace_id and t.trace_id != "unknown":
                trace_id = t.trace_id
                break
        for t in traces:
            spans.extend(t.spans)
        resource = traces[0].resource or {}
        trace = Trace(trace_id=trace_id or "unknown", resource=resource, spans=spans)

    if out_path is not None:
        out = Path(out_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(trace.model_dump_json(indent=2), encoding="utf-8")
    return trace
