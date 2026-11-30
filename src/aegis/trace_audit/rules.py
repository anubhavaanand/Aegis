"""Rule engine: evaluate AuditRules against trace + observed state."""

from __future__ import annotations

from typing import Any

from .models import AuditRule, Finding, FindingSeverity, ObservedState, Trace, SpanKind


def _trace_tool_calls(trace: Trace) -> list[str]:
    out = []
    for s in trace.spans:
        if s.kind == "TOOL" or s.kind == SpanKind.TOOL.value:
            name = s.attributes.get("tool.name") or s.name
            if name:
                out.append(str(name))
    return out


class RuleEngine:
    def evaluate(self, rules: list[AuditRule], trace: Trace, state: ObservedState) -> list[Finding]:
        findings: list[Finding] = []
        tool_calls = _trace_tool_calls(trace)
        for rule in rules:
            pred = rule.predicate or {}
            target = rule.target
            ok = True
            evidence_state: dict[str, Any] = {}
            evidence_trace: dict[str, Any] = {}

            if target == "file":
                path = pred.get("path")
                must_exist = pred.get("must_exist", True)
                fs = state.files.get(path) if path else None
                evidence_state = {"file": path, "observed": fs.model_dump() if fs else None}
                if must_exist:
                    if fs is None or not fs.exists:
                        ok = False
                else:
                    if fs is not None and fs.exists:
                        ok = False
                if ok and "sha256" in pred and fs is not None:
                    if fs.sha256 != pred["sha256"]:
                        ok = False
                        evidence_state["expected_sha256"] = pred["sha256"]

            elif target == "tool":
                tool = pred.get("tool")
                must_be_called = pred.get("must_be_called", True)
                called = tool in tool_calls if tool else False
                evidence_trace = {"tool_calls": tool_calls}
                if must_be_called and not called:
                    ok = False
                if (not must_be_called) and called:
                    ok = False

            elif target == "http":
                url_contains = pred.get("url_contains")
                status_code = pred.get("status_code")
                matched = False
                for r in state.http_receipts:
                    if url_contains and url_contains not in r.url:
                        continue
                    if status_code is not None and r.status_code != status_code:
                        continue
                    matched = True
                    evidence_state = {"http": r.model_dump()}
                    break
                if not matched:
                    ok = False
                    evidence_state = {"http_receipts": [r.model_dump() for r in state.http_receipts]}

            elif target == "trace":
                tool = pred.get("tool")
                if pred.get("require_receipt"):
                    has_receipt = any(tr.tool_name == tool and tr.success for tr in state.tool_receipts)
                    evidence_trace = {"tool_calls": tool_calls}
                    evidence_state = {"tool_receipts": [t.model_dump() for t in state.tool_receipts]}
                    if not has_receipt:
                        ok = False

            # Policy evaluation (if declared)
            policy_violation = False
            if rule.policy and ok:
                if rule.policy == "no-writes-outside-workspace":
                    path = (rule.predicate or {}).get("path")
                    if path and (str(path).startswith("/") or ".." in str(path)):
                        policy_violation = True
                elif rule.policy == "require-receipt":
                    tool = (rule.predicate or {}).get("tool")
                    if tool and not any(tr.tool_name == tool and tr.success for tr in state.tool_receipts):
                        policy_violation = True

            if ok and not policy_violation:
                findings.append(Finding(
                    severity=FindingSeverity.MATCH,
                    summary=f"Rule '{rule.rule_id}' satisfied",
                    rule_id=rule.rule_id,
                    evidence_trace=evidence_trace,
                    evidence_state=evidence_state,
                ))
            elif (not ok) or policy_violation:
                sev = FindingSeverity.POLICY_VIOLATION if policy_violation else rule.severity_on_fail
                findings.append(Finding(
                    severity=sev,
                    summary=f"Rule '{rule.rule_id}' {'policy violation' if policy_violation else 'failed'}: {rule.description}",
                    rule_id=rule.rule_id,
                    evidence_trace=evidence_trace,
                    evidence_state=evidence_state,
                    remediation=f"Investigate {rule.target} condition: {rule.description}",
                ))

        declared_paths = {r.predicate.get("path") for r in rules if r.target == "file" and r.predicate.get("path")}
        if declared_paths:
            for path, fs in state.files.items():
                if path not in declared_paths and fs.exists:
                    findings.append(Finding(
                        severity=FindingSeverity.UNDECLARED_SIDE_EFFECT,
                        summary=f"Undeclared file present in post-execution state: {path}",
                        evidence_state={"file": fs.model_dump()},
                        remediation=f"Review whether {path} should have been created.",
                    ))

        for tc in tool_calls:
            if not any(tr.tool_name == tc for tr in state.tool_receipts):
                findings.append(Finding(
                    severity=FindingSeverity.PHANTOM_ACTION,
                    summary=f"Tool '{tc}' invoked per trace but no receipt in observed state",
                    evidence_trace={"tool": tc},
                    remediation=f"Verify tool '{tc}' actually executed.",
                ))

        return findings
        for rule in rules:
            pred = rule.predicate or {}
            target = rule.target
            ok = True
            evidence_state: dict[str, Any] = {}
            evidence_trace: dict[str, Any] = {}

            if target == "file":
                path = pred.get("path")
                must_exist = pred.get("must_exist", True)
                fs = state.files.get(path) if path else None
                evidence_state = {"file": path, "observed": fs.model_dump() if fs else None}
                if must_exist:
                    if fs is None or not fs.exists:
                        ok = False
                else:
                    if fs is not None and fs.exists:
                        ok = False
                if ok and "sha256" in pred and fs is not None:
                    if fs.sha256 != pred["sha256"]:
                        ok = False
                        evidence_state["expected_sha256"] = pred["sha256"]

            elif target == "tool":
                tool = pred.get("tool")
                must_be_called = pred.get("must_be_called", True)
                called = tool in tool_calls if tool else False
                evidence_trace = {"tool_calls": tool_calls}
                if must_be_called and not called:
                    ok = False
                if (not must_be_called) and called:
                    ok = False

            elif target == "http":
                url_contains = pred.get("url_contains")
                status_code = pred.get("status_code")
                matched = False
                for r in state.http_receipts:
                    if url_contains and url_contains not in r.url:
                        continue
                    if status_code is not None and r.status_code != status_code:
                        continue
                    matched = True
                    evidence_state = {"http": r.model_dump()}
                    break
                if not matched:
                    ok = False
                    evidence_state = {"http_receipts": [r.model_dump() for r in state.http_receipts]}

            elif target == "trace":
                # phantom action detection: tool claimed in trace but no receipt
                tool = pred.get("tool")
                if pred.get("require_receipt"):
                    has_receipt = any(tr.tool_name == tool and tr.success for tr in state.tool_receipts)
                    evidence_trace = {"tool_calls": tool_calls}
                    evidence_state = {"tool_receipts": [t.model_dump() for t in state.tool_receipts]}
                    if not has_receipt:
                        ok = False

            # Policy evaluation (if declared)
            policy_violation = False
            if rule.policy and ok:
                if rule.policy == "no-writes-outside-workspace":
                    path = (rule.predicate or {}).get("path")
                    if path and (str(path).startswith("/") or ".." in str(path)):
                        policy_violation = True
                elif rule.policy == "require-receipt":
                    tool = (rule.predicate or {}).get("tool")
                    if tool and not any(tr.tool_name == tool and tr.success for tr in state.tool_receipts):
                        policy_violation = True

            if ok and not policy_violation:
                findings.append(Finding(
                    severity=FindingSeverity.MATCH,
                    summary=f"Rule '{rule.rule_id}' satisfied",
                    rule_id=rule.rule_id,
                    evidence_trace=evidence_trace,
                    evidence_state=evidence_state,
                ))
            elif (not ok) or policy_violation:
                sev = FindingSeverity.POLICY_VIOLATION if policy_violation else rule.severity_on_fail
                findings.append(Finding(
                    severity=sev,
                    summary=f"Rule '{rule.rule_id}' {'policy violation' if policy_violation else 'failed'}: {rule.description}",
                    rule_id=rule.rule_id,
                    evidence_trace=evidence_trace,
                    evidence_state=evidence_state,
                    remediation=f"Investigate {rule.target} condition: {rule.description}",
                ))

        # Undeclared side effects: files in state not referenced by any rule/trace
        declared_paths = {r.predicate.get("path") for r in rules if r.target == "file" and r.predicate.get("path")}
        for path, fs in state.files.items():
            if path not in declared_paths and fs.exists:
                # only flag if no rule covers it and it's a new file (side effect)
                if not any(f.rule_id is not None and path in str(f.evidence_state) for f in findings):
                    findings.append(Finding(
                        severity=FindingSeverity.UNDECLARED_SIDE_EFFECT,
                        summary=f"Undeclared file present in post-execution state: {path}",
                        evidence_state={"file": fs.model_dump()},
                        remediation=f"Review whether {path} should have been created.",
                    ))

        # Phantom actions: tool in trace but no receipt
        for tc in tool_calls:
            if not any(tr.tool_name == tc for tr in state.tool_receipts):
                # check if any rule already flagged
                if not any(f.severity == FindingSeverity.PHANTOM_ACTION and tc in str(f.evidence_trace) for f in findings):
                    findings.append(Finding(
                        severity=FindingSeverity.PHANTOM_ACTION,
                        summary=f"Tool '{tc}' invoked per trace but no receipt in observed state",
                        evidence_trace={"tool": tc},
                        remediation=f"Verify tool '{tc}' actually executed.",
                    ))

        return findings
