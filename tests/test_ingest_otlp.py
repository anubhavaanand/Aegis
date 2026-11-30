from pathlib import Path
import json, tempfile
from typer.testing import CliRunner
from aegis.cli import app
from aegis.trace_audit.parser import parse_trace_file

FIX = Path(__file__).parent / "fixtures"
def test_ingest_file(tmp_path):
    out = tmp_path / "trace.json"
    res = CliRunner().invoke(app, ["ingest-otlp", "--input", str(FIX / "traces" / "trace_clean.json"), "--out", str(out)])
    assert res.exit_code == 0, res.output
    t = json.loads(out.read_text())
    assert t["trace_id"] == "trace-clean-001"
    assert len(t["spans"]) == 2

def test_ingest_dir(tmp_path):
    d = tmp_path / "in"
    d.mkdir()
    (d / "a.json").write_text((FIX / "traces" / "trace_clean.json").read_text())
    out = tmp_path / "out.json"
    res = CliRunner().invoke(app, ["ingest-otlp", "--input", str(d), "--out", str(out)])
    assert res.exit_code == 0, res.output
    t = json.loads(out.read_text())
    assert len(t["spans"]) == 2

def test_ingest_missing(tmp_path):
    res = CliRunner().invoke(app, ["ingest-otlp", "--input", str(tmp_path / "nope.json"), "--out", str(tmp_path / "out.json")])
    assert res.exit_code == 2
