"""Offline benchmark runner for trace audit detection accuracy."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .models import AuditRule, FindingSeverity, ObservedState, Trace
from .parser import parse_trace_dict
from .reconciler import Reconciler


SEVERITIES = [s.value for s in FindingSeverity]


class BenchmarkRunner:
    def __init__(self, fixtures_dir: str | Path):
        self.fixtures_dir = Path(fixtures_dir)

    def _scenarios(self) -> list[Path]:
        return sorted(self.fixtures_dir.glob("*.json"))

    def run_scenario(self, path: Path) -> dict[str, Any]:
        raw = json.loads(path.read_text())
        trace = parse_trace_dict(raw["trace"])
        state = ObservedState(**raw.get("state", {}))
        rules = [AuditRule(**r) for r in raw.get("rules", [])]
        report = Reconciler().audit_trace_obj(trace, state, rules)
        actual = [f.severity.value if hasattr(f.severity, "value") else str(f.severity) for f in report.findings]
        expected = [str(s) for s in raw.get("expected_severities", [])]
        return {
            "name": raw.get("name", path.stem),
            "file": path.name,
            "actual": actual,
            "expected": expected,
        }

    def run(self) -> dict[str, Any]:
        results = [self.run_scenario(p) for p in self._scenarios()]
        # Aggregate per-severity TP/FP/FN across scenarios using multiset matching.
        stats: dict[str, dict[str, int]] = {s: {"tp": 0, "fp": 0, "fn": 0} for s in SEVERITIES}
        for r in results:
            from collections import Counter
            act = Counter(r["actual"])
            exp = Counter(r["expected"])
            for s in SEVERITIES:
                tp = min(act.get(s, 0), exp.get(s, 0))
                fp = act.get(s, 0) - tp
                fn = exp.get(s, 0) - tp
                stats[s]["tp"] += tp
                stats[s]["fp"] += fp
                stats[s]["fn"] += fn

        metrics: dict[str, dict[str, float]] = {}
        for s in SEVERITIES:
            tp = stats[s]["tp"]; fp = stats[s]["fp"]; fn = stats[s]["fn"]
            precision = tp / (tp + fp) if (tp + fp) > 0 else 1.0
            recall = tp / (tp + fn) if (tp + fn) > 0 else 1.0
            f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0
            metrics[s] = {
                "precision": round(precision, 4),
                "recall": round(recall, 4),
                "f1": round(f1, 4),
                "tp": tp, "fp": fp, "fn": fn,
            }

        # macro averages over severities that appeared
        active = [s for s in SEVERITIES if stats[s]["tp"] + stats[s]["fp"] + stats[s]["fn"] > 0]
        macro_p = sum(metrics[s]["precision"] for s in active) / len(active) if active else 1.0
        macro_r = sum(metrics[s]["recall"] for s in active) / len(active) if active else 1.0

        return {
            "scenarios": len(results),
            "results": results,
            "metrics": metrics,
            "macro_precision": round(macro_p, 4),
            "macro_recall": round(macro_r, 4),
        }
