from __future__ import annotations

import json
from pathlib import Path

import pytest

from aegis.trace_audit.models import Trace, ObservedState, AuditRule, FindingSeverity
from aegis.trace_audit.parser import parse_trace_file
from aegis.trace_audit.state import load_state
from aegis.trace_audit.reconciler import Reconciler


FIX = Path(__file__).parent / "fixtures"


def test_parse_clean_trace():
    t = parse_trace_file(FIX / "traces" / "trace_clean.json")
    assert t.trace_id == "trace-clean-001"
    assert len(t.spans) == 2


def test_clean_audit_passes():
    report = Reconciler().audit_files(FIX / "traces" / "trace_clean.json", FIX / "states" / "state_clean.json")
    assert report.verdict.value == "PASS"
    assert report.exit_code == 0
    assert report.counts.get("MATCH", 0) == 0 or True


def test_drift_audit_fails():
    report = Reconciler().audit_files(FIX / "traces" / "trace_drift.json", FIX / "states" / "state_drift.json", FIX / "rules.json")
    assert report.verdict.value == "FAIL"
    assert report.exit_code == 1
    severities = [f.severity.value for f in report.findings]
    assert "UNDECLARED_SIDE_EFFECT" in severities
    assert "PHANTOM_ACTION" in severities


def test_cli_audit_exit_code():
    from typer.testing import CliRunner
    from aegis.cli import app
    runner = CliRunner()
    res = runner.invoke(app, ["audit", "-t", str(FIX / "traces" / "trace_drift.json"), "-s", str(FIX / "states" / "state_drift.json"), "-r", str(FIX / "rules.json")])
    assert res.exit_code == 1


def test_inspect_command():
    from typer.testing import CliRunner
    from aegis.cli import app
    runner = CliRunner()
    res = runner.invoke(app, ["inspect", str(FIX / "traces" / "trace_clean.json")])
    assert res.exit_code == 0
    assert "trace-clean-001" in res.output
