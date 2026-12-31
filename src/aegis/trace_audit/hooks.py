"""Agent runner hook SDK: @trace decorator + context manager.

Emits OpenInference spans to a JSON file, fully offline.
"""
from __future__ import annotations

import functools
import json
import time
import uuid
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Callable, Optional

from .models import Span, SpanKind, Trace


_OI_KIND = "openinference.span.kind"


def _gen_id() -> str:
    return uuid.uuid4().hex


class TraceHandle:
    def __init__(self, name: str, *, kind: str = "TOOL", tool_name: Optional[str] = None,
                 output: Optional[str] = None, path: Optional[str] = None,
                 file: Optional[str] = None, trace_id: Optional[str] = None) -> None:
        self.name = name
        self.kind = kind.upper()
        self.tool_name = tool_name if tool_name is not None else name
        self.output = output or path or file or "trace.json"
        self.trace_id = trace_id or _gen_id()
        self.span_id = _gen_id()
        self.parent_span_id: Optional[str] = None
        self._start: Optional[float] = None
        self._spans: list[dict[str, Any]] = []

    def _attrs(self) -> dict[str, Any]:
        attrs = {_OI_KIND: self.kind, "tool.name": self.tool_name}
        return attrs

    def _span_dict(self, status: str = "OK") -> dict[str, Any]:
        now = time.time()
        start_ns = int((self._start or now) * 1e9)
        end_ns = int(now * 1e9)
        return {
            "span_id": self.span_id,
            "trace_id": self.trace_id,
            "name": self.name,
            "kind": self.kind,
            "attributes": self._attrs(),
            "status": {"status_code": status},
            "start_time": start_ns,
            "end_time": end_ns,
        }

    def __enter__(self) -> "TraceHandle":
        self._start = time.time()
        self.span_id = _gen_id()
        return self

    def __exit__(self, exc_type, exc, tb) -> bool:
        status = "ERROR" if exc is not None else "OK"
        span = self._span_dict(status)
        # append to file
        self._write(span)
        return False

    def _write(self, span: dict[str, Any]) -> None:
        p = Path(self.output)
        if p.exists():
            try:
                data = json.loads(p.read_text(encoding="utf-8"))
            except Exception:
                data = None
        else:
            data = None
        if not isinstance(data, dict) or "spans" not in data:
            data = {"trace_id": self.trace_id, "spans": []}
        data.setdefault("trace_id", self.trace_id)
        data["spans"].append(span)
        p.write_text(json.dumps(data, indent=2), encoding="utf-8")

    def run(self, func: Callable, *a: Any, **kw: Any) -> Any:
        with self:
            return func(*a, **kw)


def trace(name: Any = None, *args: Any, **kwargs: Any) -> Any:
    # support @trace, @trace("name"), @trace(name=..., output=...)
    if callable(name) and not isinstance(name, str):
        func = name
        handle = TraceHandle(func.__name__, kind="TOOL", tool_name=func.__name__, **_clean(kwargs))
        @functools.wraps(func)
        def wrapper(*a, **kw):
            with handle:
                return func(*a, **kw)
        # each call new handle? keep simple but reuse; better create per call
        @functools.wraps(func)
        def wrapper2(*a, **kw):
            h = TraceHandle(func.__name__, kind=kwargs.get("kind", "TOOL"),
                            tool_name=kwargs.get("tool_name", func.__name__),
                            output=kwargs.get("output") or kwargs.get("path") or kwargs.get("file"),
                            trace_id=kwargs.get("trace_id"))
            with h:
                return func(*a, **kw)
        return wrapper2

    # name is str or None
    tname = name if isinstance(name, str) else (kwargs.pop("name", None) or "traced")
    # If used as context manager: trace("name")() returns handle? We need support `with trace("name"):`
    # Return a factory object that acts as context manager when called? 
    # Make TraceHandle directly usable: but need lazy creation for decorator params.
    # For context manager usage, return a _CtxFactory.
    return _TraceFactory(tname, kwargs)


class _TraceFactory:
    def __init__(self, name, kwargs):
        self.name = name
        self.kwargs = kwargs
    def __call__(self, func=None):
        if func is not None and callable(func):
            # decorator
            def wrapper(*a, **kw):
                h = TraceHandle(self.name if self.name != "traced" else func.__name__,
                                kind=self.kwargs.get("kind", "TOOL"),
                                tool_name=self.kwargs.get("tool_name", func.__name__),
                                output=self.kwargs.get("output") or self.kwargs.get("path") or self.kwargs.get("file"),
                                trace_id=self.kwargs.get("trace_id"))
                with h:
                    return func(*a, **kw)
            functools.update_wrapper(wrapper, func)
            return wrapper
        # allow trace(...)() as context manager? return handle
        h = TraceHandle(self.name, kind=self.kwargs.get("kind", "TOOL"),
                        tool_name=self.kwargs.get("tool_name", self.name),
                        output=self.kwargs.get("output") or self.kwargs.get("path") or self.kwargs.get("file"),
                        trace_id=self.kwargs.get("trace_id"))
        return h
    def __enter__(self):
        self._h = self.__call__()
        return self._h.__enter__()
    def __exit__(self, *a):
        return self._h.__exit__(*a)


def _clean(kwargs):
    return {k: v for k, v in kwargs.items() if k in ("kind", "tool_name", "output", "path", "file", "trace_id")}
