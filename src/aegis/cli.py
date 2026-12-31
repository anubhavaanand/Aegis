"""
Aegis Command Line Interface

Provides Typer commands:
- run: Executing tasks through the Aegis verification loop
- report: Viewing persistent audit logs
- list-audits: Listing historical audit runs
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

# Python 3.14+ Click compatibility patches for Typer compatibility
import click
if not hasattr(click.Choice, "__class_getitem__"):
    click.Choice.__class_getitem__ = classmethod(lambda cls, item: cls)
if not hasattr(click.Parameter, "_aegis_patched"):
    _orig_make_metavar = click.Parameter.make_metavar
    click.Parameter.make_metavar = lambda self, ctx=None: _orig_make_metavar(self)
    click.Parameter._aegis_patched = True

import typer
from rich.console import Console
from rich.table import Table

import os
from adapters.adk_adapter import ADKAdapter
from aegis.audit_logger import AuditLogger
from aegis.runner import AegisLoopRunner
from aegis.capability_registry import CapabilityRegistry
from aegis.evidence_model import CapabilityType
from aegis.trace_audit import AuditRule
from aegis.trace_audit.parser import parse_trace_file
from aegis.trace_audit.ingest import ingest_otlp
from aegis.trace_audit.hooks import trace as trace_decorator
from aegis.trace_audit.phoenix_client import fetch_trace, PhoenixError
from aegis.trace_audit.phoenix_annotate import push_annotations, PhoenixAnnotationError
from aegis.trace_audit.models import AuditReport
from aegis.trace_audit.reconciler import Reconciler
from aegis.trace_audit.state import load_state
from aegis.trace_audit.benchmark import BenchmarkRunner
from ui.terminal_ui import TerminalUI

app = typer.Typer(
    name="aegis",
    help="Aegis: Post-execution state reconciliation and trace audit layer.",
    no_args_is_help=True,
)

console = Console()
ui = TerminalUI(console=console)


@app.command("run")
def run_task(
    request: str = typer.Option(
        ..., "--request", "-r", help="The user request to execute and audit."
    ),
    auto_approve: bool = typer.Option(
        False, "--auto", "-y", help="Automatically approve proposed repairs."
    ),
    retries: int = typer.Option(
        2, "--retries", "-n", help="Maximum number of self-healing repair attempts."
    ),
    real_adk: bool = typer.Option(
        False, "--real", help="Use real Google ADK agent instead of simulated."
    ),
    audit_dir: Optional[str] = typer.Option(
        None, "--audit-dir", help="Custom path to write audit logs to."
    ),
    semantic: bool = typer.Option(
        False, "--semantic", help="Enable semantic verification via Gemini LLM-as-Judge."
    ),
    policy: str = typer.Option(
        "in-process", "--policy", help="Policy engine mode ('in-process' or 'opa')."
    ),
    runtime: str = typer.Option(
        "adk", "--runtime", help="Developer CLI runtime to verify: 'adk' (default), 'gemini', 'opencode', 'antigravity'."
    ),
) -> None:
    """
    Run a task, reconcile its telemetry, and auto-repair if drift is detected.
    """
    if semantic:
        os.environ["AEGIS_SEMANTIC_VERIFY"] = "true"
    else:
        os.environ["AEGIS_SEMANTIC_VERIFY"] = "false"

    os.environ["AEGIS_POLICY_ENGINE"] = policy
    # Initialize adapter using selector
    from adapters.runtime_selector import RuntimeSelector
    if runtime.lower() == "adk":
        adapter = RuntimeSelector.get_adapter(
            "adk",
            agent_id="real-cli-worker" if real_adk else "simulated-cli-worker",
            use_real_adk=real_adk,
        )
    else:
        adapter = RuntimeSelector.get_adapter(
            runtime,
            agent_id=f"{runtime}-cli-agent",
            use_simulated=not real_adk,
        )

    runner = AegisLoopRunner(
        worker_adapter=adapter,
        workspace=Path.cwd(),
        max_retries=retries,
        ui=ui,
        audit_dir=audit_dir,
    )

    try:
        runner.run(request, auto_approve=auto_approve)
    except Exception as e:
        ui.print_error(f"Execution failed: {e}")
        raise typer.Exit(code=1)


@app.command("report")
def view_report(
    task_id: str = typer.Option(
        ..., "--task-id", "-t", help="The unique Task ID to inspect."
    ),
    audit_dir: Optional[str] = typer.Option(
        None, "--audit-dir", help="Custom audit directory path."
    ),
) -> None:
    """
    Load and display a historical Aegis compliance audit report.
    """
    logger = AuditLogger(audit_dir=audit_dir)
    data = logger.get_report(task_id)

    if not data:
        ui.print_error(f"Audit report for Task ID '{task_id}' not found.")
        raise typer.Exit(code=1)

    # Decode JSON into ReconciliationReport, TaskContract, etc.
    from aegis.evidence_model import ReconciliationReport, RepairStep, TaskContract

    contract = TaskContract.model_validate(data["contract"])
    drift_report = ReconciliationReport.model_validate(data["drift_report"])
    final_report = (
        ReconciliationReport.model_validate(data["final_report"])
        if data.get("final_report")
        else None
    )

    ui.render_banner()
    console.print(f"[bold cyan]AUDIT REPORT FOR TASK ID:[/bold cyan] {task_id}")
    console.print(f"[bold cyan]TIMESTAMP:[/bold cyan] {data.get('timestamp')}")
    console.print(f"[bold cyan]SCHEMA VERSION:[/bold cyan] {data.get('schema_version')}")
    console.print()

    ui.render_contract(contract)
    console.print("\n[bold cyan]Initial Drift Findings:[/bold cyan]")
    ui.render_drift_report(drift_report)

    if data.get("approval_decision"):
        decision = data["approval_decision"]
        console.print(
            f"\n[bold cyan]Approval decision:[/bold cyan] "
            f"{'Approved' if decision.get('approved') else 'Denied'} | "
            f"Notes: {decision.get('notes')}"
        )

    if data.get("repair_steps"):
        console.print("\n[bold cyan]Proposed Repair Steps:[/bold cyan]")
        steps = [RepairStep.model_validate(s) for s in data["repair_steps"]]
        ui.render_repair_plan(steps)

    if final_report:
        console.print("\n[bold cyan]Final Reconciliation Findings:[/bold cyan]")
        ui.render_drift_report(final_report)
        ui.render_final_summary(
            original_status=str(drift_report.status),
            final_status=str(final_report.status),
            resolved=[
                c.description
                for c in drift_report.unmet_criteria
                if c.criterion_id not in [x.criterion_id for x in final_report.unmet_criteria]
            ],
            still_unmet=[c.description for c in final_report.unmet_criteria],
        )
    else:
        console.print("\n[bold yellow]No repair loop was executed.[/bold yellow]")


@app.command("list-audits")
def list_audits(
    audit_dir: Optional[str] = typer.Option(
        None, "--audit-dir", help="Custom audit directory path."
    ),
    runtime: Optional[str] = typer.Option(
        None, "--runtime", help="Filter logs by runtime agent name (e.g., 'gemini', 'opencode')."
    ),
) -> None:
    """
    List all archived compliance audit reports.
    """
    logger = AuditLogger(audit_dir=audit_dir)
    reports = logger.list_reports()

    # Filter by runtime if specified
    if runtime:
        rt_lower = runtime.lower()
        reports = [r for r in reports if rt_lower in r.get("runtime", "unknown").lower()]

    if not reports:
        ui.print_warning("No audit reports found matching criteria.")
        return

    table = Table(title="Aegis Compliance Audit Log")
    table.add_column("Task ID", style="cyan")
    table.add_column("Timestamp", style="magenta")
    table.add_column("Goal", style="white")
    table.add_column("Runtime", style="blue")
    table.add_column("Final Status", style="green")

    for r in reports:
        status = r.get("final_status")
        status_color = "green" if status in ("complete", "corrected") else "red" if status == "failed" else "yellow"

        table.add_row(
            r.get("task_id")[:16] + "...",
            r.get("timestamp"),
            r.get("goal")[:50] + "..." if len(r.get("goal", "")) > 50 else r.get("goal"),
            r.get("runtime", "unknown"),
            f"[{status_color}]{status}[/{status_color}]",
        )

    console.print(table)


@app.command("discover-capabilities")
def discover_capabilities(
    config_path: Optional[str] = typer.Option(
        None, "--config", "-c", help="Custom path to MCP servers.json configuration."
    ),
    output: str = typer.Option(
        "capabilities_manifest.json", "--output", "-o", help="Output JSON manifest file path."
    ),
) -> None:
    """
    Auto-discover capabilities from installed MCP configs and save manifest.
    """
    registry = CapabilityRegistry()
    ui.print_info("Scanning MCP configurations for servers and tools...")
    registry.discover_from_mcp_config(config_path)

    mcp_caps = registry.by_type(CapabilityType.MCP)
    ui.print_success(f"Discovered {len(mcp_caps)} MCP capabilities.")

    try:
        registry.save_capability_manifest(output)
        ui.print_success(f"Saved capability manifest to: {output}")
    except Exception as e:
        ui.print_error(f"Failed to save capability manifest: {e}")
        raise typer.Exit(code=1)


@app.command("audit")
def audit_cmd(
    trace: str = typer.Option(..., "--trace", "-t", help="Path to trace JSON file."),
    state: str = typer.Option(..., "--state", "-s", help="Path to observed state JSON file."),
    rules: Optional[str] = typer.Option(None, "--rules", "-r", help="Path to audit rules JSON file."),
    fmt: str = typer.Option("json", "--format", "-f", help="Output format: json or md."),
    out: Optional[str] = typer.Option(None, "--out", "-o", help="Output file path (stdout if omitted)."),
    fail_on_findings: bool = typer.Option(False, "--fail-on-findings", help="Exit with code 1 when the audit contains non-MATCH findings."),
) -> None:
    """Run a deterministic post-execution trace audit."""
    try:
        report = Reconciler().audit_files(trace, state, rules)
        if fmt == "md":
            lines = [f"# Aegis Audit Report", f"", f"Trace: {report.trace_id}", f"Verdict: {report.verdict.value}", f""]
            for fnd in report.findings:
                lines.append(f"- [{fnd.severity.value}] {fnd.summary}")
            content = "\n".join(lines) + "\n"
        else:
            content = report.model_dump_json(indent=2)
        if out:
            Path(out).write_text(content, encoding="utf-8")
            ui.print_success(f"Wrote report to {out}")
        else:
            console.print(content)
    except Exception as e:
        ui.print_error(f"Audit failed: {e}")
        raise typer.Exit(code=2)
    raise typer.Exit(code=report.exit_code)


@app.command("inspect")
def inspect_cmd(
    trace: str = typer.Argument(..., help="Path to trace JSON file."),
) -> None:
    """Print a summary of a parsed trace."""
    try:
        t = parse_trace_file(trace)
    except Exception as e:
        ui.print_error(f"Failed to parse trace: {e}")
        raise typer.Exit(code=2)
    console.print(f"trace_id: {t.trace_id}")
    console.print(f"spans: {len(t.spans)}")
    for s in t.spans:
        console.print(f"  - [{s.kind}] {s.name} ({s.span_id})")



@app.command("ingest-otlp")
def ingest_otlp_cmd(
    input: str = typer.Option(..., "--input", "-i", help="Path to OTLP JSON file or directory."),
    out: str = typer.Option(..., "--out", "-o", help="Output path for normalized trace."),
) -> None:
    """Ingest OTLP JSON export into a normalized Trace."""
    try:
        trace = ingest_otlp(input, out)
    except Exception as e:
        ui.print_error(f"Ingest failed: {e}")
        raise typer.Exit(code=2)
    console.print(f"Ingested trace {trace.trace_id} ({len(trace.spans)} spans) -> {out}")
    raise typer.Exit(code=0)


@app.command("benchmark")
def benchmark_cmd(
    fixtures_dir: Optional[str] = typer.Option(None, "--fixtures-dir", help="Path to benchmark fixtures directory."),
    out: Optional[str] = typer.Option(None, "--out", "-o", help="Output file path (stdout if omitted)."),
) -> None:
    """Run the offline benchmark suite and report precision/recall."""
    import json
    base = Path(fixtures_dir) if fixtures_dir else (Path(__file__).resolve().parents[2] / "tests" / "fixtures" / "benchmarks")
    if not base.exists():
        base = Path("tests/fixtures/benchmarks")
    try:
        runner = BenchmarkRunner(base)
        result = runner.run()
    except Exception as e:
        ui.print_error(f"Benchmark failed: {e}")
        raise typer.Exit(code=2)
    content = json.dumps(result, indent=2)
    if out:
        Path(out).write_text(content, encoding="utf-8")
        ui.print_success(f"Wrote benchmark report to {out}")
    else:
        console.print(content)
    raise typer.Exit(code=0)


@app.command("trace-demo")
def trace_demo_cmd(output: str = typer.Option("trace.json", "--output", "-o", help="Output trace file.")) -> None:
    """Run a traced function and write an OpenInference trace."""
    def traced_fn(x, y):
        return x + y
    wrapped = trace_decorator("add", output=output)(traced_fn)
    result = wrapped(2, 3)
    console.print(f"result={result} trace={output}")


@app.command("phoenix-fetch")
def phoenix_fetch_cmd(
    trace_id: str = typer.Option(..., "--trace-id", help="Trace ID to fetch from Phoenix."),
    endpoint: str = typer.Option(..., "--endpoint", help="Phoenix HTTP endpoint base URL."),
    out: str = typer.Option(..., "--out", help="Output path for normalized trace."),
) -> None:
    """Fetch a trace by ID from an Arize Phoenix instance."""
    try:
        trace = fetch_trace(trace_id, endpoint)
    except Exception as e:
        ui.print_error(f"Phoenix fetch failed: {e}")
        raise typer.Exit(code=2)
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    Path(out).write_text(trace.model_dump_json(indent=2), encoding="utf-8")
    console.print(f"Fetched trace {trace.trace_id} ({len(trace.spans)} spans) -> {out}")
    raise typer.Exit(code=0)




@app.command("phoenix-annotate")
def phoenix_annotate_cmd(
    trace_id: str = typer.Option(..., "--trace-id", help="Trace ID to annotate."),
    endpoint: str = typer.Option(..., "--endpoint", help="Phoenix HTTP endpoint base URL."),
    report: str = typer.Option(..., "--report", help="Path to AuditReport JSON."),
    fail_on_findings: bool = typer.Option(False, "--fail-on-findings", help="Exit with code 1 when the report contains non-MATCH findings."),
) -> None:
    """Push AuditReport findings as span annotations to Phoenix."""
    try:
        rep = AuditReport.model_validate_json(Path(report).read_text())
    except Exception as e:
        ui.print_error(f"Failed to load report: {e}")
        raise typer.Exit(code=2)
    try:
        n = push_annotations(rep, endpoint)
    except Exception as e:
        ui.print_error(f"Phoenix annotate failed: {e}")
        raise typer.Exit(code=2)
    console.print(f"Pushed {n} annotations for trace {trace_id}")
    if fail_on_findings:
        raise typer.Exit(code=rep.exit_code)
    raise typer.Exit(code=0)

@app.command("demo")
def demo_cmd() -> None:
    """Run the bundled offline audit demo."""
    base = Path(__file__).resolve().parents[2] / "tests" / "fixtures"
    # fallback to repo root fixtures
    if not base.exists():
        base = Path("tests/fixtures")
    trace_p = base / "traces" / "trace_drift.json"
    state_p = base / "states" / "state_drift.json"
    rules_p = base / "rules.json"
    if not trace_p.exists():
        ui.print_error("Demo fixtures not found. Run from repo root.")
        raise typer.Exit(code=2)
    report = Reconciler().audit_files(trace_p, state_p, rules_p if rules_p.exists() else None)
    console.print(report.model_dump_json(indent=2))
    raise typer.Exit(code=report.exit_code)


if __name__ == "__main__":
    app()
