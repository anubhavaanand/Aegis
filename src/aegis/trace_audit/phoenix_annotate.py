"""Push AuditReport findings back to Phoenix as span annotations."""

from __future__ import annotations

from typing import Any

try:
    import requests
except ImportError:  # pragma: no cover
    requests = None  # type: ignore[assignment]

from .models import AuditReport, Finding


class PhoenixAnnotationError(Exception):
    pass


def _span_id(f: Finding) -> str | None:
    et = f.evidence_trace or {}
    for key in ("span_id", "span", "id"):
        v = et.get(key)
        if v:
            return str(v)
    return None


def _annotation(f: Finding) -> dict[str, Any]:
    sid = _span_id(f)
    ann = {
        "name": "aegis_audit",
        "label": f.severity.value if hasattr(f.severity, "value") else str(f.severity),
        "score": 1.0 if str(f.severity).upper().endswith("MATCH") else 0.0,
        "explanation": f.summary,
        "annotator_kind": "CODE",
        "metadata": {
            "finding_id": f.finding_id,
            "rule_id": f.rule_id,
            "remediation": f.remediation,
        },
    }
    if sid is not None:
        ann["span_id"] = sid
    return ann


def _existing_keys(endpoint: str, timeout: float) -> set[tuple[str, str, str]]:
    keys: set[tuple[str, str, str]] = set()
    try:
        resp = requests.get(  # type: ignore[union-attr]
            f"{endpoint}/v1/span_annotations",
            params={},
            timeout=timeout,
        )
        if not resp.ok:
            return keys
        payload = resp.json()
        items = payload if isinstance(payload, list) else payload.get("data", [])
        for it in items or []:
            keys.add(
                (
                    str(it.get("span_id", "")),
                    str(it.get("name", "")),
                    str((it.get("metadata") or {}).get("finding_id", "")),
                )
            )
    except Exception:
        pass
    return keys


def push_annotations(report: AuditReport, endpoint: str, timeout: float = 10.0) -> int:
    if requests is None:
        raise ImportError("requests is required")
    ep = endpoint.rstrip("/")
    existing = _existing_keys(ep, timeout)
    to_post: list[dict[str, Any]] = []
    for f in report.findings:
        ann = _annotation(f)
        key = (str(ann.get("span_id", "")), ann["name"], str((ann.get("metadata") or {}).get("finding_id", "")))
        if key in existing:
            continue
        to_post.append(ann)
        existing.add(key)
    if not to_post:
        return 0
    url = f"{ep}/v1/span_annotations"
    try:
        resp = requests.post(  # type: ignore[union-attr]
            url,
            json={"data": to_post},
            timeout=timeout,
        )
        resp.raise_for_status()
    except Exception as exc:
        raise PhoenixAnnotationError(f"Failed to push annotations to {url}: {exc}") from exc
    return len(to_post)
