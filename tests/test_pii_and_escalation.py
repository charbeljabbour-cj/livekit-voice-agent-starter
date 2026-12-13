"""Tests for real-time PII redaction middleware and deterministic escalation triggers."""

from __future__ import annotations

from livekit_voice_agent.escalation import EscalationEngine
from livekit_voice_agent.pii import PiiRedactionMiddleware
from livekit_voice_agent.schemas import EscalationReason


def test_pii_redaction_strips_cards_cvv_emails_phones_while_keeping_order_ids() -> None:
    middleware = PiiRedactionMiddleware()
    raw = (
        "Order ORD-1042 card 4532 1234 5678 9010 CVV 842 "
        "email customer@example.org phone +971 50 987 6543"
    )
    res = middleware.redact_text(raw)
    assert "ORD-1042" in res.text
    assert "4532" not in res.text
    assert "842" not in res.text
    assert "customer@example.org" not in res.text
    assert "987 6543" not in res.text
    assert res.redaction_count == 4


def test_escalation_engine_prioritizes_payment_policy_human_request_and_low_asr() -> None:
    engine = EscalationEngine()

    assert (
        engine.check_trigger(
            redacted_utterance="I want to pay with [REDACTED_CARD]",
            consecutive_low_confidence=0,
            turn_index=1,
        )
        == EscalationReason.PAYMENT_OR_BILLING_POLICY
    )
    assert (
        engine.check_trigger(
            redacted_utterance="Please transfer me to a live agent",
            consecutive_low_confidence=0,
            turn_index=1,
        )
        == EscalationReason.EXPLICIT_HUMAN_REQUEST
    )
    assert (
        engine.check_trigger(
            redacted_utterance="garbled audio",
            consecutive_low_confidence=2,
            turn_index=2,
        )
        == EscalationReason.REPEATED_LOW_ASR_CONFIDENCE
    )
    assert (
        engine.check_trigger(
            redacted_utterance="Check order ORD-1042",
            consecutive_low_confidence=0,
            turn_index=1,
        )
        is None
    )
