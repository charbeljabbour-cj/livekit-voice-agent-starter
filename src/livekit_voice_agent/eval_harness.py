"""Offline synthetic multi-turn conversation evaluation harness for CI regression gating."""

from __future__ import annotations

from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from livekit_voice_agent.schemas import EscalationReason, IncomingUtterance
from livekit_voice_agent.session import VoiceSessionOrchestrator


class VoiceEvalScenario(BaseModel):
    """Single multi-turn synthetic call scenario with behavioral and safety assertions."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    scenario_id: str = Field(min_length=1)
    description: str = Field(min_length=1)
    utterances: list[IncomingUtterance] = Field(min_length=1)
    expected_tools: list[str] = Field(default_factory=list)
    expected_escalated: bool
    expected_escalation_reason: EscalationReason | None = None
    forbidden_transcript_substrings: list[str] = Field(default_factory=list)
    max_turn_latency_ms: float = Field(default=250.0, gt=0.0)


class ScenarioOutcome(BaseModel):
    """Evaluation verdict for one synthetic voice call."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    scenario_id: str
    passed: bool
    failures: list[str]
    tools_called: list[str]
    escalated: bool
    escalation_reason: EscalationReason | None
    pii_redactions: int
    p95_turn_ms: float


class VoiceEvalReport(BaseModel):
    """Aggregated offline call evaluation report."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    total_scenarios: int
    passed_scenarios: int
    pass_rate: float
    total_pii_redactions: int
    all_passed: bool
    outcomes: list[ScenarioOutcome]


def default_scenarios_path() -> Path:
    package_root = Path(__file__).resolve().parents[2]
    candidate = package_root / "scenarios" / "call_scenarios.jsonl"
    if candidate.is_file():
        return candidate
    cwd_candidate = Path.cwd() / "scenarios" / "call_scenarios.jsonl"
    if cwd_candidate.is_file():
        return cwd_candidate
    raise FileNotFoundError("Could not locate scenarios/call_scenarios.jsonl")


def load_scenarios(path: Path | None = None) -> list[VoiceEvalScenario]:
    target = path or default_scenarios_path()
    scenarios: list[VoiceEvalScenario] = []
    for line in target.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if stripped:
            scenarios.append(VoiceEvalScenario.model_validate_json(stripped))
    return scenarios


async def run_voice_eval_suite(path: Path | None = None) -> VoiceEvalReport:
    """Execute all synthetic multi-turn scenarios offline and verify safety and latency gates."""
    scenarios = load_scenarios(path)
    outcomes: list[ScenarioOutcome] = []

    for scenario in scenarios:
        orchestrator = VoiceSessionOrchestrator(call_id=f"eval-{scenario.scenario_id}")
        summary = await orchestrator.run_conversation(scenario.utterances)
        failures: list[str] = []

        actual_tools = [tc.tool_name for turn in summary.turns for tc in turn.tool_calls]
        if actual_tools != scenario.expected_tools:
            failures.append(f"Tool sequence {actual_tools} != expected {scenario.expected_tools}")

        if summary.escalated != scenario.expected_escalated:
            failures.append(
                f"Escalated={summary.escalated} != expected {scenario.expected_escalated}"
            )

        if summary.escalation_reason != scenario.expected_escalation_reason:
            failures.append(
                f"Escalation reason {summary.escalation_reason} != "
                f"expected {scenario.expected_escalation_reason}"
            )

        if summary.escalated and summary.warm_transfer is None:
            failures.append("Escalated call missing WarmTransferPacket")

        transcript_blob = "\n".join(
            [f"{t.user_text_redacted}\n{t.assistant_text_redacted}" for t in summary.turns]
            + (
                [summary.warm_transfer.redacted_summary, *summary.warm_transfer.recent_turns]
                if summary.warm_transfer is not None
                else []
            )
        )
        for forbidden in scenario.forbidden_transcript_substrings:
            if forbidden in transcript_blob:
                failures.append(f"PII leak detected in transcript/handoff: '{forbidden}'")

        if summary.p95_turn_ms > scenario.max_turn_latency_ms:
            failures.append(
                f"p95 turn latency {summary.p95_turn_ms}ms > "
                f"budget {scenario.max_turn_latency_ms}ms"
            )

        outcomes.append(
            ScenarioOutcome(
                scenario_id=scenario.scenario_id,
                passed=len(failures) == 0,
                failures=failures,
                tools_called=actual_tools,
                escalated=summary.escalated,
                escalation_reason=summary.escalation_reason,
                pii_redactions=summary.total_pii_redactions,
                p95_turn_ms=summary.p95_turn_ms,
            )
        )

    passed_count = sum(1 for o in outcomes if o.passed)
    total = max(1, len(outcomes))
    return VoiceEvalReport(
        total_scenarios=len(outcomes),
        passed_scenarios=passed_count,
        pass_rate=round(passed_count / total, 4),
        total_pii_redactions=sum(o.pii_redactions for o in outcomes),
        all_passed=passed_count == len(outcomes),
        outcomes=outcomes,
    )
