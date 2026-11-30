from __future__ import annotations

from pathlib import Path

import json

from typer.testing import CliRunner

from aegis.cli import app
from aegis.trace_audit.parser import parse_trace_dict, parse_trace_file

FIX = Path(__file__).parent / "fixtures"


def test_otlp_resource_spans_parse():
    raw = {
        "resourceSpans": [
            {
                "resource": {"attributes": [{"key": "service.name", "value": {"stringValue": "svc"}}]},
                "scopeSpans": [
                    {
                        "spans": [
                            {
                                "traceId": "abc",
                                "spanId": "1",
                                "name": "root",
                                "startTimeUnixNano": "1700000000000000000",
                                "endTimeUnixNano": "1700000001000000000",
                                "attributes": [{"key": "openinference.span.kind", "value": {"stringValue": "TOOL"}}, {"key": "tool.name", "value": {"stringValue": "deploy"}}],
                                "status": {"code": 1},
                            }
                        ]
                    }
                ],
            }
        ]
    }
    t = parse_trace_dict(raw)
    assert t.trace_id == "abc"
    assert len(t.spans) == 1
    assert t.spans[0].kind == "TOOL"
    assert t.spans[0].attributes.get("tool.name") == "deploy"


def test_md_format_output(tmp_path):
    out = tmp_path / "report.md"
    runner = CliRunner()
    res = runner.invoke(app, [
        "audit", "-t", str(FIX / "traces" / "trace_drift.json"),
        "-s", str(FIX / "states" / "state_drift.json"),
        "-r", str(FIX / "rules.json"),
        "-f", "md", "-o", str(out),
    ])
    assert res.exit_code == 1
    content = out.read_text()
    assert "# Aegis Audit Report" in content
    assert "Verdict: FAIL" in content


def test_policy_violation_exit_code(tmp_path):
    trace_p = tmp_path / "t.json"
    state_p = tmp_path / "s.json"
    rules_p = tmp_path / "r.json"
    trace_p.write_text(json.dumps({"trace_id": "t", "spans": [{"span_id": "s1", "trace_id": "t", "name": "x", "attributes": {"openinference.span.kind": "TOOL", "tool.name": "write_file"}, "status": {"status_code": "OK"}}]}))
    state_p.write_text(json.dumps({"files": {"/etc/passwd": {"path": "/etc/passwd", "exists": True}}, "tool_receipts": [{"tool_name": "write_file", "success": True}]}))
    rules_p.write_text(json.dumps([{"rule_id": "p1", "description": "no abs paths", "target": "file", "predicate": {"path": "/etc/passwd", "must_exist": True}, "severity_on_fail": "DRIFT", "policy": "no-writes-outside-workspace"}]))
    runner = CliRunner()
    res = runner.invoke(app, ["audit", "-t", str(trace_p), "-s", str(state_p), "-r", str(rules_p)])
    assert res.exit_code == 1
    assert "POLICY_VIOLATION" in res.output
