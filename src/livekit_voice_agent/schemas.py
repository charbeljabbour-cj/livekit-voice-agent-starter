"""Strict Pydantic v2 schemas for streaming voice sessions, tools, redaction, and escalation."""

from __future__ import annotations

from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class EscalationReason(StrEnum):
    """Explicit triggers that initiate a warm transfer to a human specialist."""

    EXPLICIT_HUMAN_REQUEST = "explicit_human_request"
    PAYMENT_OR_BILLING_POLICY = "payment_or_billing_policy"
    REPEATED_LOW_ASR_CONFIDENCE = "repeated_low_asr_confidence"
    HIGH_CALLER_FRUSTRATION = "high_caller_frustration"
    MAX_TURNS_EXCEEDED = "max_turns_exceeded"


class OrderStatus(BaseModel):
    """Synthetic customer order status record."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    order_id: str
    item_summary: str
    status: str
    carrier: str
    estimated_delivery: str


class AppointmentSlot(BaseModel):
    """Available technician or delivery appointment window."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    slot_id: str
    date: str
    window: str
    available: bool = True


class BookedAppointment(BaseModel):
    """Confirmed service or delivery appointment."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    appointment_id: str
    order_id: str
    slot_id: str
    date: str
    window: str
    status: str


class ToolCallRecord(BaseModel):
    """PII-scrubbed record of a tool invocation executed during a call turn."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    tool_name: str
    arguments: dict[str, Any]
    result: dict[str, Any]


class IncomingUtterance(BaseModel):
    """Simulated or live ASR turn entering the streaming voice orchestrator."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    text: str = Field(min_length=1)
    asr_confidence: float = Field(default=0.95, ge=0.0, le=1.0)
    barge_in: bool = False


class CallTurn(BaseModel):
    """Redacted turn record stored in call transcript history."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    turn_index: int = Field(ge=1)
    user_text_redacted: str
    assistant_text_redacted: str
    asr_confidence: float = Field(ge=0.0, le=1.0)
    barge_in_handled: bool = False
    pii_redactions_count: int = Field(default=0, ge=0)
    tool_calls: list[ToolCallRecord] = Field(default_factory=list)
    ttfb_ms: float = Field(ge=0.0)
    total_turn_ms: float = Field(ge=0.0)
    escalated: bool = False


class WarmTransferPacket(BaseModel):
    """Structured context handed to a human agent during SIP warm transfer."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    call_id: str
    target_sip_uri: str
    reason: EscalationReason
    verified_order_ids: list[str]
    verified_appointment_ids: list[str]
    redacted_summary: str
    recent_turns: list[str]


class SessionSummary(BaseModel):
    """Final telemetry, transcript, and escalation summary for a completed voice session."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    call_id: str
    trace_id: str
    turn_count: int
    escalated: bool
    escalation_reason: EscalationReason | None = None
    warm_transfer: WarmTransferPacket | None = None
    total_pii_redactions: int
    barge_in_events: int
    mean_ttfb_ms: float
    p95_turn_ms: float
    turns: list[CallTurn]
