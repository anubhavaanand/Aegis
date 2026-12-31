"""State snapshot loader (JSON)."""

from __future__ import annotations

import json
from pathlib import Path

from .models import HttpReceipt, ObservedState, FileState, ToolReceipt


def load_state(path: str | Path) -> ObservedState:
    p = Path(path)
    with p.open("r", encoding="utf-8") as f:
        raw = json.load(f)
    files = {}
    for k, v in (raw.get("files") or {}).items():
        files[k] = v if isinstance(v, FileState) else FileState(**v)
    http = [HttpReceipt(**r) for r in (raw.get("http_receipts") or [])]
    tools = [ToolReceipt(**r) for r in (raw.get("tool_receipts") or [])]
    kwargs = {"files": files, "http_receipts": http, "tool_receipts": tools, "metadata": raw.get("metadata") or {}}
    if raw.get("snapshot_id"):
        kwargs["snapshot_id"] = raw["snapshot_id"]
    if raw.get("captured_at"):
        kwargs["captured_at"] = raw["captured_at"]
    return ObservedState(**kwargs)
