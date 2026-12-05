"""A tiny tracer that records spans to JSONL.

Span names and attribute keys loosely follow the OpenTelemetry GenAI semantic
conventions (`invoke_agent`, `chat {model}`, `execute_tool {tool}`,
`gen_ai.usage.input_tokens`, ...). Those conventions are still marked
"Development", so treat the names as illustrative. This is not an OTel
exporter: it just writes one JSON object per finished span.
"""

from __future__ import annotations

import itertools
import json
import time
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Iterator


class SimulatedClock:
    """A clock that only moves when told to. The fake LLM advances it so that
    offline runs report deterministic, non-zero latencies."""

    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


# #region span
@dataclass
class Span:
    trace_id: str
    span_id: str
    parent_id: str | None
    name: str
    start: float
    end: float | None = None
    status: str = "ok"
    attributes: dict[str, Any] = field(default_factory=dict)

    @property
    def duration_s(self) -> float:
        return (self.end or self.start) - self.start

    def set(self, key: str, value: Any) -> None:
        self.attributes[key] = value

    def to_dict(self) -> dict[str, Any]:
        return {
            "trace_id": self.trace_id,
            "span_id": self.span_id,
            "parent_id": self.parent_id,
            "name": self.name,
            "start": round(self.start, 6),
            "end": round(self.end or self.start, 6),
            "duration_s": round(self.duration_s, 6),
            "status": self.status,
            "attributes": self.attributes,
        }


class Tracer:
    """Collects spans for many traces; optionally appends them to a JSONL file."""

    def __init__(self, path: Path | None = None, clock: Callable[[], float] = time.perf_counter):
        self.path = path
        self.clock = clock
        self.spans: list[Span] = []
        self._ids = itertools.count(1)
        self._stack: list[Span] = []
        self._trace_id = "trace-0"
        if path is not None:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("")  # start a fresh file for this run

    def start_trace(self, trace_id: str) -> None:
        self._trace_id = trace_id

    @contextmanager
    def span(self, name: str, **attributes: Any) -> Iterator[Span]:
        parent = self._stack[-1].span_id if self._stack else None
        span = Span(self._trace_id, f"s{next(self._ids)}", parent, name, self.clock(), attributes=dict(attributes))
        self._stack.append(span)
        try:
            yield span
        except Exception as exc:
            span.status = "error"
            span.set("error.type", type(exc).__name__)
            raise
        finally:
            span.end = self.clock()
            self._stack.pop()
            self.spans.append(span)
            if self.path is not None:
                with self.path.open("a", encoding="utf-8") as f:
                    f.write(json.dumps(span.to_dict()) + "\n")

    def spans_for(self, trace_id: str) -> list[Span]:
        return [s for s in self.spans if s.trace_id == trace_id]
# #endregion span
