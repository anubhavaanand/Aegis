"""Optional client for fetching traces from an Arize Phoenix instance."""

from __future__ import annotations

from typing import Any

try:  # optional dependency
    import requests
except ImportError:  # pragma: no cover - depends on environment
    requests = None  # type: ignore[assignment]

from .models import Trace
from .parser import parse_span_dict


class PhoenixError(Exception):
    """Raised when Phoenix cannot be reached or returns an error."""


class PhoenixClient:
    def __init__(self, endpoint: str, timeout: float = 10.0) -> None:
        self.endpoint = endpoint.rstrip("/")
        self.timeout = timeout

    def fetch_trace(self, trace_id: str) -> Trace:
        if requests is None:  # type: ignore[truthy-bool]
            raise ImportError(
                "requests is required for the Phoenix client. "
                "Install it with `pip install requests`."
            )
        url = f"{self.endpoint}/v1/spans"
        try:
            resp = requests.get(  # type: ignore[union-attr]
                url,
                params={"trace_id": trace_id},
                timeout=self.timeout,
            )
            resp.raise_for_status()
        except Exception as exc:  # requests.RequestException + HTTPError
            raise PhoenixError(f"Failed to fetch trace {trace_id} from {url}: {exc}") from exc

        try:
            payload = resp.json()
        except ValueError as exc:
            raise PhoenixError(f"Invalid JSON response from Phoenix: {exc}") from exc

        if isinstance(payload, list):
            raw_spans = payload
        elif isinstance(payload, dict):
            raw_spans = payload.get("data") or payload.get("spans") or []
        else:
            raw_spans = []

        if not raw_spans:
            raise PhoenixError(f"No spans found for trace {trace_id}")

        spans = [parse_span_dict(s) for s in raw_spans]
        # ensure trace_id consistency
        for s in spans:
            if not s.trace_id:
                s.trace_id = trace_id
        return Trace(trace_id=trace_id, resource={}, spans=spans)

    # convenience aliases
    fetch_spans = fetch_trace


def fetch_trace(trace_id: str, endpoint: str, timeout: float = 10.0) -> Trace:
    return PhoenixClient(endpoint, timeout=timeout).fetch_trace(trace_id)


def fetch_spans(trace_id: str, endpoint: str, timeout: float = 10.0) -> Trace:
    return fetch_trace(trace_id, endpoint, timeout=timeout)
