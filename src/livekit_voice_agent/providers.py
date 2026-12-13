"""Pluggable STT, LLM, and TTS provider interfaces with deterministic streaming mock adapters."""

from __future__ import annotations

import re
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any, Protocol

from livekit_voice_agent.schemas import IncomingUtterance

ORDER_ID_RE = re.compile(r"\bORD-\d{4}\b", re.IGNORECASE)
APPT_ID_RE = re.compile(r"\bAPT-\d{3,4}\b", re.IGNORECASE)
SLOT_ID_RE = re.compile(r"\bSLOT-(?:AM|PM)-\d\b", re.IGNORECASE)


@dataclass(frozen=True)
class STTResult:
    """Transcribed utterance produced by a streaming STT provider."""

    text: str
    confidence: float
    latency_ms: float


@dataclass(frozen=True)
class PlannedToolCall:
    """Tool invocation proposed by the LLM dialog planner."""

    tool_name: str
    arguments: dict[str, Any]


@dataclass(frozen=True)
class LLMPlan:
    """Structured turn plan produced by the LLM provider."""

    tool_calls: list[PlannedToolCall] = field(default_factory=list)
    response_chunks: list[str] = field(default_factory=list)
    ttfb_ms: float = 42.0


class STTProvider(Protocol):
    """Pluggable speech-to-text interface (Deepgram, Whisper, or offline mock)."""

    async def transcribe(self, utterance: IncomingUtterance) -> STTResult:
        """Convert an incoming voice turn into text and confidence."""


class LLMProvider(Protocol):
    """Pluggable dialog-planning LLM interface (OpenAI, Claude, or offline mock)."""

    async def plan_turn(
        self,
        *,
        redacted_user_text: str,
        asr_confidence: float,
        last_order_id: str | None,
        last_appointment_id: str | None,
    ) -> LLMPlan:
        """Select tool calls and produce streaming response tokens."""


class TTSProvider(Protocol):
    """Pluggable streaming text-to-speech interface (Cartesia, ElevenLabs, OpenAI, or mock)."""

    async def synthesize_stream(self, text_chunks: list[str]) -> AsyncIterator[bytes]:
        """Yield synthesized audio chunks (supports barge-in cancellation mid-stream)."""
        if False:  # pragma: no cover
            yield b""


class MockSTTProvider:
    """Deterministic offline STT adapter used by tests and synthetic call evals."""

    async def transcribe(self, utterance: IncomingUtterance) -> STTResult:
        return STTResult(
            text=utterance.text.strip(),
            confidence=utterance.asr_confidence,
            latency_ms=28.0,
        )


class MockLLMProvider:
    """Deterministic offline LLM planner supporting order lookup and appointment scheduling."""

    async def plan_turn(
        self,
        *,
        redacted_user_text: str,
        asr_confidence: float,
        last_order_id: str | None,
        last_appointment_id: str | None,
    ) -> LLMPlan:
        if asr_confidence < 0.65:
            return LLMPlan(
                tool_calls=[],
                response_chunks=[
                    "I had trouble hearing that clearly. ",
                    "Could you repeat your order ID or how I can help?",
                ],
                ttfb_ms=35.0,
            )

        lower = redacted_user_text.lower()
        order_match = ORDER_ID_RE.search(redacted_user_text)
        appt_match = APPT_ID_RE.search(redacted_user_text)
        slot_match = SLOT_ID_RE.search(redacted_user_text)

        order_id = order_match.group(0).upper() if order_match else last_order_id
        appt_id = appt_match.group(0).upper() if appt_match else last_appointment_id
        slot_id = slot_match.group(0).upper() if slot_match else None

        if "reschedule" in lower and appt_id and slot_id:
            return LLMPlan(
                tool_calls=[
                    PlannedToolCall(
                        tool_name="reschedule_appointment",
                        arguments={"appointment_id": appt_id, "new_slot_id": slot_id},
                    )
                ],
                response_chunks=[
                    f"Done, I rescheduled appointment {appt_id} ",
                    f"to slot {slot_id}.",
                ],
                ttfb_ms=48.0,
            )

        if ("book" in lower or "schedule" in lower) and slot_id and order_id:
            return LLMPlan(
                tool_calls=[
                    PlannedToolCall(
                        tool_name="book_appointment",
                        arguments={"order_id": order_id, "slot_id": slot_id},
                    )
                ],
                response_chunks=[
                    f"Your appointment for order {order_id} ",
                    f"is booked in slot {slot_id}.",
                ],
                ttfb_ms=46.0,
            )

        if "slot" in lower or "available" in lower or "availability" in lower:
            return LLMPlan(
                tool_calls=[PlannedToolCall(tool_name="list_available_slots", arguments={})],
                response_chunks=[
                    "I checked our schedule. ",
                    "Available installation windows are listed for you now.",
                ],
                ttfb_ms=40.0,
            )

        if order_id and any(k in lower for k in ("status", "order", "track", "where", "delivery")):
            return LLMPlan(
                tool_calls=[
                    PlannedToolCall(
                        tool_name="lookup_order_status",
                        arguments={"order_id": order_id},
                    )
                ],
                response_chunks=[
                    f"I checked order {order_id}. ",
                    "Let me share the current shipment status and estimated delivery date.",
                ],
                ttfb_ms=44.0,
            )

        return LLMPlan(
            tool_calls=[],
            response_chunks=[
                "I can check an order status or book and reschedule a delivery appointment. ",
                "Please share your order ID to get started.",
            ],
            ttfb_ms=34.0,
        )


class MockTTSProvider:
    """Deterministic streaming TTS stub returning synthetic PCM frames per text chunk."""

    async def synthesize_stream(self, text_chunks: list[str]) -> AsyncIterator[bytes]:
        for chunk in text_chunks:
            yield f"AUDIO:{chunk}".encode()
