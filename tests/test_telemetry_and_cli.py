"""Tests for OpenTelemetry spans, LiveKit worker config inspection, and CLI commands."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from livekit_voice_agent.cli import main
from livekit_voice_agent.schemas import IncomingUtterance
from livekit_voice_agent.session import VoiceSessionOrchestrator
from livekit_voice_agent.telemetry import build_telemetry


async def test_session_emits_opentelemetry_spans() -> None:
    telemetry = build_telemetry(service_name="test-voice-agent", enable_console=False)
    orchestrator = VoiceSessionOrchestrator(call_id="otel-01", telemetry=telemetry)
    summary = await orchestrator.run_conversation(
        [IncomingUtterance(text="Please track order ORD-1042.")]
    )

    span_names = [s.name for s in telemetry.memory_exporter.get_finished_spans()]
    assert "voice.call.session" in span_names
    assert "voice.turn" in span_names
    assert "voice.tool.execute" in span_names
    assert summary.trace_id != "0" * 32


def test_cli_eval_calls_and_worker_config(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    report_file = tmp_path / "voice_eval.json"
    exit_eval = main(["eval-calls", "--report-out", str(report_file)])
    assert exit_eval == 0
    out = json.loads(capsys.readouterr().out)
    assert out["all_passed"] is True
    assert report_file.is_file()

    exit_cfg = main(["worker-config"])
    assert exit_cfg == 0
    cfg = json.loads(capsys.readouterr().out)
    assert cfg["pii_middleware_enabled"] is True
    assert cfg["allow_interruptions"] is True
