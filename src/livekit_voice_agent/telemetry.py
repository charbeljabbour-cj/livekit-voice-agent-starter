"""OpenTelemetry span helpers for streaming voice turns, tools, and escalations."""

from __future__ import annotations

import os
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any

from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import ReadableSpan, TracerProvider
from opentelemetry.sdk.trace.export import (
    ConsoleSpanExporter,
    SimpleSpanProcessor,
    SpanExporter,
    SpanExportResult,
)
from opentelemetry.trace import Span, Status, StatusCode, Tracer


class InMemorySpanExporter(SpanExporter):
    """Captures finished OpenTelemetry spans in memory for automated test assertions."""

    def __init__(self) -> None:
        self._spans: list[ReadableSpan] = []

    def export(self, spans: Any) -> SpanExportResult:
        self._spans.extend(spans)
        return SpanExportResult.SUCCESS

    def shutdown(self) -> None:
        return None

    def force_flush(self, timeout_millis: int = 30000) -> bool:
        return True

    def get_finished_spans(self) -> list[ReadableSpan]:
        return list(self._spans)


@dataclass
class TelemetryRuntime:
    provider: TracerProvider
    tracer: Tracer
    memory_exporter: InMemorySpanExporter


def build_telemetry(
    service_name: str | None = None, *, enable_console: bool | None = None
) -> TelemetryRuntime:
    resolved = service_name or os.environ.get("OTEL_SERVICE_NAME", "livekit-voice-agent-starter")
    console = (
        enable_console
        if enable_console is not None
        else os.environ.get("OTEL_CONSOLE_EXPORT", "false").lower() == "true"
    )
    provider = TracerProvider(resource=Resource.create({"service.name": resolved}))
    memory = InMemorySpanExporter()
    provider.add_span_processor(SimpleSpanProcessor(memory))
    if console:
        provider.add_span_processor(SimpleSpanProcessor(ConsoleSpanExporter()))
    return TelemetryRuntime(
        provider=provider,
        tracer=provider.get_tracer("livekit_voice_agent", "0.1.0"),
        memory_exporter=memory,
    )


def current_trace_id(span: Span | None = None) -> str:
    target = span if span is not None else trace.get_current_span()
    ctx = target.get_span_context()
    return f"{ctx.trace_id:032x}" if ctx.trace_id else "0" * 32


@contextmanager
def traced_span(
    tracer: Tracer,
    name: str,
    attributes: dict[str, str | int | float | bool] | None = None,
) -> Iterator[Span]:
    with tracer.start_as_current_span(name) as span:
        if attributes:
            for key, value in attributes.items():
                span.set_attribute(key, value)
        try:
            yield span
        except Exception as exc:
            span.record_exception(exc)
            span.set_status(Status(StatusCode.ERROR, str(exc)))
            raise
