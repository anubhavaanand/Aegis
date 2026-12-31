import json
from unittest.mock import patch, MagicMock
from typer.testing import CliRunner
from aegis.cli import app
from aegis.trace_audit.phoenix_client import PhoenixClient, PhoenixError


def test_fetch_trace_success():
    fake_resp = MagicMock()
    fake_resp.json.return_value = [
        {"span_id": "s1", "trace_id": "t1", "name": "root", "attributes": {}}
    ]
    fake_resp.raise_for_status.return_value = None
    with patch("aegis.trace_audit.phoenix_client.requests") as m:
        m.get.return_value = fake_resp
        client = PhoenixClient("http://localhost:6006")
        trace = client.fetch_trace("t1")
        assert trace.trace_id == "t1"
        assert len(trace.spans) == 1


def test_fetch_trace_unreachable():
    with patch("aegis.trace_audit.phoenix_client.requests") as m:
        m.get.side_effect = Exception("conn refused")
        client = PhoenixClient("http://localhost:6006")
        try:
            client.fetch_trace("t1")
            assert False
        except PhoenixError:
            pass


def test_cli_phoenix_fetch(tmp_path):
    out = tmp_path / "trace.json"
    fake_resp = MagicMock()
    fake_resp.json.return_value = {"data": [{"span_id": "s1", "trace_id": "t1", "name": "root", "attributes": {}}]}
    fake_resp.raise_for_status.return_value = None
    with patch("aegis.trace_audit.phoenix_client.requests") as m:
        m.get.return_value = fake_resp
        res = CliRunner().invoke(app, ["phoenix-fetch", "--trace-id", "t1", "--endpoint", "http://localhost:6006", "--out", str(out)])
        assert res.exit_code == 0, res.output
        t = json.loads(out.read_text())
        assert t["trace_id"] == "t1"


def test_cli_phoenix_fetch_unreachable(tmp_path):
    out = tmp_path / "trace.json"
    with patch("aegis.trace_audit.phoenix_client.requests") as m:
        m.get.side_effect = Exception("conn refused")
        res = CliRunner().invoke(app, ["phoenix-fetch", "--trace-id", "t1", "--endpoint", "http://localhost:6006", "--out", str(out)])
        assert res.exit_code == 2
