# ADR 0002: Code-Owned Escalation Policy and Structured Warm-Transfer Handoff

## Status

Accepted

## Context

Relying purely on LLM prompt instructions to decide when to transfer a caller to a human agent is brittle under noisy telephony audio, caller frustration, or out-of-scope payment/billing disputes. Worse, cold transfers force frustrated callers to repeat their order ID and issue from scratch.

## Decision

1. Implement `EscalationEngine` in deterministic Python code evaluated on every turn prior to LLM tool execution:
   - Out-of-scope payment or billing disputes route directly to `billing_sip_uri`.
   - Explicit human requests, caller frustration signals, two consecutive low-confidence ASR turns (`< 0.65`), or max turn limits route to `support_sip_uri`.
2. Emit a structured `WarmTransferPacket` containing the target SIP URI, escalation reason, verified order and appointment IDs, a concise PII-redacted summary, and the last three redacted turns.

## Consequences

- Safety-critical escalation boundaries (especially payment card handling) are guaranteed deterministically in code.
- Human specialists receive verified order/appointment context immediately upon accepting the warm transfer.
