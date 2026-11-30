from __future__ import annotations

import json
from pathlib import Path

from typer.testing import CliRunner

from aegis.cli import app
from aegis.trace_audit.benchmark import BenchmarkRunner

FIX = Path(__file__).parent / "fixtures" / "benchmarks"


def test_benchmark_runner_runs():
    runner = BenchmarkRunner(FIX)
    result = runner.run()
    assert result["scenarios"] >= 10
    assert "metrics" in result
    assert result["macro_precision"] >= 0.0
    assert result["macro_recall"] >= 0.0


def test_benchmark_metrics_perfect():
    runner = BenchmarkRunner(FIX)
    result = runner.run()
    for sev, m in result["metrics"].items():
        if m["tp"] + m["fp"] + m["fn"] > 0:
            assert m["precision"] == 1.0
            assert m["recall"] == 1.0


def test_cli_benchmark():
    runner = CliRunner()
    res = runner.invoke(app, ["benchmark", "--fixtures-dir", str(FIX)])
    assert res.exit_code == 0
    data = json.loads(res.output)
    assert data["scenarios"] >= 10
