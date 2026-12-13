"""Deterministic warm-transfer escalation rules and handoff packet generation."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass

from livekit_voice_agent.schemas import CallTurn, EscalationReason, WarmTransferPacket

HUMAN_REQUEST_RE = re.compile(
    r"\b(speak\s+to\s+(a\s+)?(human|agent|representative|supervisor)|transfer\s+me|"
    r"real\s+person|live\s+agent)\b",
    re.IGNORECASE,
)
PAYMENT_POLICY_RE = re.compile(
    r"(?:\b(?:credit\s+card|debit\s+card|pay\s+by\s+card|take\s+my\s+payment|refund\s+dispute|"
    r"chargeback|billing\s+dispute)\b|\[REDACTED_CARD\])",
    re.IGNORECASE,
)
FRUSTRATION_RE = re.compile(
    r"\b(ridiculous|unacceptable|furious|terrible\s+service|cancel\s+everything|"
    r"formal\s+complaint)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class EscalationPolicy:
    """Configurable guardrails controlling when voice calls warm-transfer to humans."""

    min_asr_confidence: float = 0.65
    max_consecutive_low_confidence: int = 2
    max_turns_before_escalation: int = 8
    support_sip_uri: str = "sip:support-queue@pbx.example.internal"
    billing_sip_uri: str = "sip:billing-queue@pbx.example.internal"


class EscalationEngine:
    """Evaluates turn-level escalation triggers and assembles SIP warm-transfer packets."""

    def __init__(self, policy: EscalationPolicy | None = None) -> None:
        self._policy = policy or EscalationPolicy(
            support_sip_uri=os.environ.get(
                "SIP_TRANSFER_SUPPORT_URI", "sip:support-queue@pbx.example.internal"
            ),
            billing_sip_uri=os.environ.get(
                "SIP_TRANSFER_BILLING_URI", "sip:billing-queue@pbx.example.internal"
            ),
        )

    @property
    def policy(self) -> EscalationPolicy:
        return self._policy

    def check_trigger(
        self,
        *,
        redacted_utterance: str,
        consecutive_low_confidence: int,
        turn_index: int,
    ) -> EscalationReason | None:
        """Return the highest-priority EscalationReason if warm transfer is required."""
        if PAYMENT_POLICY_RE.search(redacted_utterance):
            return EscalationReason.PAYMENT_OR_BILLING_POLICY
        if HUMAN_REQUEST_RE.search(redacted_utterance):
            return EscalationReason.EXPLICIT_HUMAN_REQUEST
        if FRUSTRATION_RE.search(redacted_utterance):
            return EscalationReason.HIGH_CALLER_FRUSTRATION
        if consecutive_low_confidence >= self._policy.max_consecutive_low_confidence:
            return EscalationReason.REPEATED_LOW_ASR_CONFIDENCE
        if turn_index >= self._policy.max_turns_before_escalation:
            return EscalationReason.MAX_TURNS_EXCEEDED
        return None

    def build_handoff_packet(
        self,
        *,
        call_id: str,
        reason: EscalationReason,
        verified_order_ids: list[str],
        verified_appointment_ids: list[str],
        turns: list[CallTurn],
    ) -> WarmTransferPacket:
        """Assemble a PII-scrubbed handoff summary so the caller never repeats context."""
        target_uri = (
            self._policy.billing_sip_uri
            if reason == EscalationReason.PAYMENT_OR_BILLING_POLICY
            else self._policy.support_sip_uri
        )
        recent = [
            (
                f"Turn {t.turn_index} Caller: {t.user_text_redacted} | "
                f"Agent: {t.assistant_text_redacted}"
            )
            for t in turns[-3:]
        ]
        order_str = ", ".join(verified_order_ids) if verified_order_ids else "none"
        appt_str = ", ".join(verified_appointment_ids) if verified_appointment_ids else "none"
        summary = (
            f"Warm transfer initiated ({reason.value}) after {len(turns)} turn(s). "
            f"Verified orders: {order_str}. Verified appointments: {appt_str}."
        )
        return WarmTransferPacket(
            call_id=call_id,
            target_sip_uri=target_uri,
            reason=reason,
            verified_order_ids=list(verified_order_ids),
            verified_appointment_ids=list(verified_appointment_ids),
            redacted_summary=summary,
            recent_turns=recent,
        )
