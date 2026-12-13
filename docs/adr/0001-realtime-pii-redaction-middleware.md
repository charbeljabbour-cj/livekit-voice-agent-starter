# ADR 0001: Real-Time PII Redaction Middleware Before Planning, Persistence, and Logging

## Status

Accepted

## Context

Callers frequently volunteer sensitive personal or financial details (payment card numbers, CVVs, phone numbers, email addresses, or national IDs) even when the voice assistant never asks for them. If redaction runs only in a post-call batch job, sensitive tokens already leak into LLM context windows, application logs, OpenTelemetry traces, and warm-transfer summaries.

## Decision

1. Place `PiiRedactionMiddleware` directly in the streaming turn path immediately after STT transcription and before escalation evaluation, LLM dialog planning, tool argument logging, or transcript storage.
2. Preserve non-sensitive business identifiers (`ORD-1042`, `APT-208`, `SLOT-PM-1`) so fulfillment and scheduling workflows continue working seamlessly.
3. Enforce zero-leak assertions in the synthetic multi-turn call evaluation harness (`forbidden_transcript_substrings` checked across both turn transcripts and warm-transfer handoff packets).

## Consequences

- Payment card and personal contact strings never enter persisted transcripts or human-agent handoff summaries.
- Automated PR checks fail immediately if a prompt or middleware change ever allows PII through.
