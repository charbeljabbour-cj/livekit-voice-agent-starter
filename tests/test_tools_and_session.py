"""Tests for order/appointment backend tools and streaming voice session orchestration."""

from __future__ import annotations

from livekit_voice_agent.schemas import EscalationReason, IncomingUtterance
from livekit_voice_agent.session import VoiceSessionOrchestrator
from livekit_voice_agent.tools import OrderAndSchedulingService


def test_order_and_scheduling_service_booking_and_rescheduling() -> None:
    svc = OrderAndSchedulingService()
    found = svc.lookup_order_status("ord-1042")
    assert found["found"] is True
    assert found["status"] == "in_transit"

    booked = svc.book_appointment(order_id="ORD-1042", slot_id="SLOT-PM-1")
    assert booked["booked"] is True
    appt_id = str(booked["appointment_id"])

    # Double-booking the same slot must fail cleanly.
    conflict = svc.book_appointment(order_id="ORD-3015", slot_id="SLOT-PM-1")
    assert conflict["booked"] is False

    # Rescheduling releases the old slot and locks the new slot.
    rescheduled = svc.reschedule_appointment(appointment_id=appt_id, new_slot_id="SLOT-AM-2")
    assert rescheduled["rescheduled"] is True
    assert rescheduled["slot_id"] == "SLOT-AM-2"


async def test_session_handles_barge_in_pii_redaction_and_warm_transfer_packet() -> None:
    orchestrator = VoiceSessionOrchestrator(call_id="call-test-01")
    summary = await orchestrator.run_conversation(
        [
            IncomingUtterance(text="Check status of ORD-1042 please."),
            IncomingUtterance(
                text=(
                    "Wait, my email is caller@example.org and I want to pay "
                    "by credit card 4111-2222-3333-4444."
                ),
                barge_in=True,
            ),
        ]
    )

    assert summary.turn_count == 2
    assert summary.barge_in_events == 1
    assert summary.escalated is True
    assert summary.escalation_reason == EscalationReason.PAYMENT_OR_BILLING_POLICY
    assert summary.warm_transfer is not None
    assert "ORD-1042" in summary.warm_transfer.verified_order_ids
    assert "billing-queue" in summary.warm_transfer.target_sip_uri
    assert summary.total_pii_redactions >= 2
    assert "caller@example.org" not in summary.turns[1].user_text_redacted
    assert "4111-2222-3333-4444" not in summary.turns[1].user_text_redacted
