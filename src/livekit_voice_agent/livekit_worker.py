"""LiveKit Python Agents SDK worker bootstrap with pluggable STT/LLM/TTS and SIP handoff hooks."""

from __future__ import annotations

import os
from dataclasses import dataclass

from livekit_voice_agent.escalation import EscalationEngine
from livekit_voice_agent.pii import PiiRedactionMiddleware


@dataclass(frozen=True)
class LiveKitWorkerConfig:
    """Validated runtime configuration for a live LiveKit voice agent worker."""

    livekit_url: str
    stt_provider: str = "deepgram:nova-3"
    llm_provider: str = "openai:gpt-4.1-mini"
    tts_provider: str = "openai:gpt-4o-mini-tts"
    vad_provider: str = "silero"
    allow_interruptions: bool = True
    support_sip_uri: str = "sip:support-queue@pbx.example.internal"
    billing_sip_uri: str = "sip:billing-queue@pbx.example.internal"


def load_worker_config() -> LiveKitWorkerConfig:
    """Build LiveKit worker configuration from environment variables."""
    return LiveKitWorkerConfig(
        livekit_url=os.environ.get("LIVEKIT_URL", "ws://127.0.0.1:7880"),
        support_sip_uri=os.environ.get(
            "SIP_TRANSFER_SUPPORT_URI", "sip:support-queue@pbx.example.internal"
        ),
        billing_sip_uri=os.environ.get(
            "SIP_TRANSFER_BILLING_URI", "sip:billing-queue@pbx.example.internal"
        ),
    )


def build_agent_instructions() -> str:
    """System prompt enforcing scope boundaries, PII safety, and warm-transfer policy."""
    return (
        "You are a concise customer order-status and appointment-scheduling voice assistant. "
        "Confirm order IDs using lookup_order_status, check windows via list_available_slots, "
        "and book or reschedule via book_appointment / reschedule_appointment. "
        "Never ask for or repeat credit card numbers, CVVs, or sensitive IDs. "
        "If the caller requests a human agent, raises a billing/payment dispute, or audio "
        "remains unclear across two turns, initiate a warm transfer with a redacted summary."
    )


def describe_livekit_runtime() -> dict[str, object]:
    """Inspect whether optional livekit-agents extras are installed alongside worker settings."""
    cfg = load_worker_config()
    pii = PiiRedactionMiddleware()
    escalation = EscalationEngine()
    try:
        import livekit.agents as _lk_agents  # type: ignore[import-not-found]

        sdk_installed = _lk_agents is not None
    except ImportError:
        sdk_installed = False

    return {
        "livekit_agents_sdk_installed": sdk_installed,
        "livekit_url": cfg.livekit_url,
        "stt_provider": cfg.stt_provider,
        "llm_provider": cfg.llm_provider,
        "tts_provider": cfg.tts_provider,
        "vad_provider": cfg.vad_provider,
        "allow_interruptions": cfg.allow_interruptions,
        "pii_middleware_enabled": pii is not None,
        "min_asr_confidence": escalation.policy.min_asr_confidence,
        "max_consecutive_low_confidence": escalation.policy.max_consecutive_low_confidence,
    }
