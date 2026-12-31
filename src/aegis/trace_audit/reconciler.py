"""Reconciliation entrypoint: parse + rules + report."""

from __future__ import annotations

from pathlib import Path
from typing import Iterable

from .models import AuditReport, AuditRule, ObservedState, Trace
from .parser import parse_trace_file, parse_trace_dict
from .rules import RuleEngine
from .state import load_state


class Reconciler:
    def __init__(self, rules: list[AuditRule] | None = None):
        self.rules = rules or []
        self.engine = RuleEngine()

    def audit_trace_obj(self, trace: Trace, state: ObservedState, rules: Iterable[AuditRule] | None = None) -> AuditReport:
        rlist = list(rules) if rules is not None else list(self.rules)
        report = AuditReport(trace_id=trace.trace_id)
        findings = self.engine.evaluate(rlist, trace, state)
        report.findings = findings
        report.compute_counts()
        return report

    def audit_files(self, trace_path: str | Path, state_path: str | Path, rules_path: str | Path | None = None) -> AuditReport:
        trace = parse_trace_file(trace_path)
        state = load_state(state_path)
        rules = self.rules
        if rules_path:
            import json
            raw = json.loads(Path(rules_path).read_text())
            rules = [AuditRule(**r) for r in (raw if isinstance(raw, list) else raw.get("rules", []))]
        return self.audit_trace_obj(trace, state, rules)
