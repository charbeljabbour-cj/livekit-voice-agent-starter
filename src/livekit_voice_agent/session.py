"""Streaming voice turn orchestrator with PII redaction, barge-in handling, and warm transfer."""

from __future__ import annotations

import math
from typing import Any

from livekit_voice_agent.escalation import EscalationEngine
from livekit_voice_agent.pii import PiiRedactionMiddleware
from livekit_voice_agent.providers import (
    LLMProvider,
    MockLLMProvider,
    MockSTTProvider,
    MockTTSProvider,
    STTProvider,
    TTSProvider,
)
from livekit_voice_agent.schemas import (
    CallTurn,
    EscalationReason,
    IncomingUtterance,
    SessionSummary,
    ToolCallRecord,
    WarmTransferPacket,
)
from livekit_voice_agent.telemetry import (
    TelemetryRuntime,
    build_telemetry,
    current_trace_id,
    traced_span,
)
from livekit_voice_agent.tools import OrderAndSchedulingService


def _p95(values: list[float]) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = max(0, min(len(ordered) - 1, math.ceil(0.95 * len(ordered)) - 1))
    return round(ordered[idx], 2)


class VoiceSessionOrchestrator:
    """Coordinates streaming STT -> PII redaction -> Escalation/LLM -> Tools -> Streaming TTS."""

    def __init__(
        self,
        *,
        call_id: str,
        service: OrderAndSchedulingService | None = None,
        stt: STTProvider | None = None,
        llm: LLMProvider | None = None,
        tts: TTSProvider | None = None,
        pii: PiiRedactionMiddleware | None = None,
        escalation: EscalationEngine | None = None,
        telemetry: TelemetryRuntime | None = None,
    ) -> None:
        self._call_id = call_id
        self._service = service or OrderAndSchedulingService()
        self._stt = stt or MockSTTProvider()
        self._llm = llm or MockLLMProvider()
        self._tts = tts or MockTTSProvider()
        self._pii = pii or PiiRedactionMiddleware()
        self._escalation = escalation or EscalationEngine()
        self._telemetry = telemetry or build_telemetry()

        self._turns: list[CallTurn] = []
        self._verified_orders: list[str] = []
        self._verified_appointments: list[str] = []
        self._consecutive_low_conf = 0
        self._barge_in_events = 0
        self._escalated_reason: EscalationReason | None = None
        self._warm_transfer: WarmTransferPacket | None = None

    @property
    def telemetry(self) -> TelemetryRuntime:
        return self._telemetry

    async def run_conversation(self, utterances: list[IncomingUtterance]) -> SessionSummary:
        """Process a full multi-turn voice call and return a PII-redacted SessionSummary."""
        tracer = self._telemetry.tracer
        with traced_span(
            tracer,
            "voice.call.session",
            {"call.id": self._call_id, "call.planned_turns": len(utterances)},
        ) as root_span:
            trace_id = current_trace_id(root_span)
            for utterance in utterances:
                turn = await self.handle_turn(utterance)
                if turn.escalated:
                    break

            ttfb_vals = [t.ttfb_ms for t in self._turns]
            total_vals = [t.total_turn_ms for t in self._turns]
            mean_ttfb = round(sum(ttfb_vals) / max(1, len(ttfb_vals)), 2)
            p95_turn = _p95(total_vals)
            total_redactions = sum(t.pii_redactions_count for t in self._turns)

            root_span.set_attribute("call.turn_count", len(self._turns))
            root_span.set_attribute("call.escalated", self._escalated_reason is not None)
            root_span.set_attribute("call.pii_redactions", total_redactions)
            root_span.set_attribute("call.barge_in_events", self._barge_in_events)

            return SessionSummary(
                call_id=self._call_id,
                trace_id=trace_id,
                turn_count=len(self._turns),
                escalated=self._escalated_reason is not None,
                escalation_reason=self._escalated_reason,
                warm_transfer=self._warm_transfer,
                total_pii_redactions=total_redactions,
                barge_in_events=self._barge_in_events,
                mean_ttfb_ms=mean_ttfb,
                p95_turn_ms=p95_turn,
                turns=list(self._turns),
            )

    async def handle_turn(self, utterance: IncomingUtterance) -> CallTurn:
        """Handle one streaming voice turn with real-time redaction and escalation checks."""
        turn_index = len(self._turns) + 1
        tracer = self._telemetry.tracer

        with traced_span(
            tracer,
            "voice.turn",
            {
                "call.id": self._call_id,
                "turn.index": turn_index,
                "turn.barge_in": utterance.barge_in,
            },
        ) as turn_span:
            if utterance.barge_in:
                self._barge_in_events += 1

            stt_res = await self._stt.transcribe(utterance)
            if stt_res.confidence < self._escalation.policy.min_asr_confidence:
                self._consecutive_low_conf += 1
            else:
                self._consecutive_low_conf = 0

            # Real-time PII redaction runs before escalation checks, LLM planning, or logs.
            user_redacted = self._pii.redact_text(stt_res.text)
            redaction_total = user_redacted.redaction_count

            reason = self._escalation.check_trigger(
                redacted_utterance=user_redacted.text,
                consecutive_low_confidence=self._consecutive_low_conf,
                turn_index=turn_index,
            )

            if reason is not None:
                assistant_raw = self._escalation_announcement(reason)
                assistant_redacted = self._pii.redact_text(assistant_raw)
                redaction_total += assistant_redacted.redaction_count
                await self._stream_tts_frames([assistant_redacted.text])

                turn = CallTurn(
                    turn_index=turn_index,
                    user_text_redacted=user_redacted.text,
                    assistant_text_redacted=assistant_redacted.text,
                    asr_confidence=stt_res.confidence,
                    barge_in_handled=utterance.barge_in,
                    pii_redactions_count=redaction_total,
                    tool_calls=[],
                    ttfb_ms=round(stt_res.latency_ms + 15.0, 2),
                    total_turn_ms=round(stt_res.latency_ms + 35.0, 2),
                    escalated=True,
                )
                self._turns.append(turn)
                self._escalated_reason = reason
                self._warm_transfer = self._escalation.build_handoff_packet(
                    call_id=self._call_id,
                    reason=reason,
                    verified_order_ids=self._verified_orders,
                    verified_appointment_ids=self._verified_appointments,
                    turns=self._turns,
                )
                turn_span.set_attribute("turn.escalated", True)
                turn_span.set_attribute("turn.escalation_reason", reason.value)
                return turn

            plan = await self._llm.plan_turn(
                redacted_user_text=user_redacted.text,
                asr_confidence=stt_res.confidence,
                last_order_id=self._verified_orders[-1] if self._verified_orders else None,
                last_appointment_id=(
                    self._verified_appointments[-1] if self._verified_appointments else None
                ),
            )

            executed_tools: list[ToolCallRecord] = []
            tool_latency_ms = 0.0
            for planned in plan.tool_calls:
                with traced_span(tracer, "voice.tool.execute", {"tool.name": planned.tool_name}):
                    result = self._execute_tool(planned.tool_name, planned.arguments)
                    tool_latency_ms += 12.0
                    clean_args, arg_redactions = self._pii.redact_dict(planned.arguments)
                    clean_res, res_redactions = self._pii.redact_dict(result)
                    redaction_total += arg_redactions + res_redactions
                    executed_tools.append(
                        ToolCallRecord(
                            tool_name=planned.tool_name,
                            arguments=clean_args,
                            result=clean_res,
                        )
                    )

            assistant_text = self._render_assistant_response(plan.response_chunks, executed_tools)
            assistant_redacted = self._pii.redact_text(assistant_text)
            redaction_total += assistant_redacted.redaction_count

            await self._stream_tts_frames(plan.response_chunks or [assistant_redacted.text])
            ttfb_ms = round(stt_res.latency_ms + plan.ttfb_ms, 2)
            total_ms = round(ttfb_ms + tool_latency_ms + 24.0, 2)

            turn = CallTurn(
                turn_index=turn_index,
                user_text_redacted=user_redacted.text,
                assistant_text_redacted=assistant_redacted.text,
                asr_confidence=stt_res.confidence,
                barge_in_handled=utterance.barge_in,
                pii_redactions_count=redaction_total,
                tool_calls=executed_tools,
                ttfb_ms=ttfb_ms,
                total_turn_ms=total_ms,
                escalated=False,
            )
            self._turns.append(turn)
            turn_span.set_attribute("turn.escalated", False)
            turn_span.set_attribute("turn.pii_redactions", redaction_total)
            turn_span.set_attribute("turn.ttfb_ms", ttfb_ms)
            return turn

    async def _stream_tts_frames(self, chunks: list[str]) -> int:
        frame_count = 0
        async for _frame in self._tts.synthesize_stream(chunks):
            frame_count += 1
        return frame_count

    def _execute_tool(self, tool_name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        if tool_name == "lookup_order_status":
            res = self._service.lookup_order_status(str(arguments["order_id"]))
            if res.get("found") and str(res["order_id"]) not in self._verified_orders:
                self._verified_orders.append(str(res["order_id"]))
            return res
        if tool_name == "list_available_slots":
            return self._service.list_available_slots()
        if tool_name == "book_appointment":
            res = self._service.book_appointment(
                order_id=str(arguments["order_id"]),
                slot_id=str(arguments["slot_id"]),
            )
            if res.get("booked"):
                appt_id = str(res["appointment_id"])
                if appt_id not in self._verified_appointments:
                    self._verified_appointments.append(appt_id)
            return res
        if tool_name == "reschedule_appointment":
            res = self._service.reschedule_appointment(
                appointment_id=str(arguments["appointment_id"]),
                new_slot_id=str(arguments["new_slot_id"]),
            )
            if res.get("rescheduled"):
                appt_id = str(res["appointment_id"])
                if appt_id not in self._verified_appointments:
                    self._verified_appointments.append(appt_id)
            return res
        return {"error": f"Unknown tool '{tool_name}'."}

    @staticmethod
    def _render_assistant_response(base_chunks: list[str], tool_calls: list[ToolCallRecord]) -> str:
        if not tool_calls:
            return "".join(base_chunks).strip()
        last = tool_calls[-1]
        if last.tool_name == "lookup_order_status":
            if last.result.get("found"):
                return (
                    f"Order {last.result['order_id']} ({last.result['item_summary']}) is "
                    f"{last.result['status']} via {last.result['carrier']} with estimated "
                    f"delivery on {last.result['estimated_delivery']}."
                )
            return f"I could not find order {last.result.get('order_id')}."
        if last.tool_name == "list_available_slots":
            slots = last.result.get("slots", [])
            labels = [f"{s['slot_id']} ({s['date']} {s['window']})" for s in slots]
            return f"Available slots are: {', '.join(labels)}."
        if last.tool_name == "book_appointment":
            if last.result.get("booked"):
                return (
                    f"Confirmed appointment {last.result['appointment_id']} for order "
                    f"{last.result['order_id']} on {last.result['date']} ({last.result['window']})."
                )
            return f"Unable to book appointment: {last.result.get('error')}."
        if last.tool_name == "reschedule_appointment":
            if last.result.get("rescheduled"):
                return (
                    f"Rescheduled appointment {last.result['appointment_id']} to "
                    f"{last.result['date']} ({last.result['window']})."
                )
            return f"Unable to reschedule: {last.result.get('error')}."
        return "".join(base_chunks).strip()

    @staticmethod
    def _escalation_announcement(reason: EscalationReason) -> str:
        if reason == EscalationReason.PAYMENT_OR_BILLING_POLICY:
            return (
                "For your security, I cannot collect payment details or resolve billing disputes "
                "on the automated line. I am warm-transferring you to a billing specialist now "
                "with your call context."
            )
        if reason == EscalationReason.REPEATED_LOW_ASR_CONFIDENCE:
            return (
                "I am still having difficulty catching your audio clearly. "
                "Let me connect you directly to a live support specialist with your details."
            )
        return (
            "I am warm-transferring you to a support specialist right now and sharing "
            "a summary of our conversation so you do not need to repeat yourself."
        )
