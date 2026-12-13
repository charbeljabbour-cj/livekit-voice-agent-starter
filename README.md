# livekit-voice-agent-starter

Clean-room Python 3.11+ **LiveKit Voice AI Agent Starter** built for customer **order-status lookup and service appointment scheduling**, with pluggable STT/LLM/TTS interfaces, streaming turn and barge-in handling, **real-time PII redaction middleware**, **deterministic warm-transfer human escalation**, an **offline synthetic multi-turn call evaluation harness**, Docker Compose local runtime, and **AWS ECS Fargate Terraform IaC**.

## Architecture

```mermaid
flowchart LR
    A["Caller Telephony / WebRTC<br/>(LiveKit Room + SIP Trunk)"] --> B["Streaming STT + VAD<br/>(Pluggable: Deepgram / Mock)"]
    B --> C["Real-Time PII Redaction Middleware<br/>(Cards, CVV, Email, Phone, IDs)"]
    C --> D{"Deterministic Escalation Engine"}
    D -->|Payment / Human Req / Low ASR| E["SIP Warm-Transfer Handoff<br/>(Redacted Summary + Verified IDs)"]
    D -->|In-Scope Turn| F["Pluggable LLM Planner<br/>(OpenAI / Mock + Barge-In Support)"]
    F --> G["Order & Appointment Tools<br/>(lookup, slots, book, reschedule)"]
    G --> H["Streaming TTS<br/>(Pluggable: Cartesia / OpenAI / Mock)"]
    C --> I["OpenTelemetry Spans &<br/>Redacted Transcript Store"]
    I --> J["Offline Multi-Turn Call Eval Harness<br/>(CI Regression Gate)"]
```

## Key Capabilities

- **Code-First LiveKit Voice Worker (`session.py`, `providers.py`, `livekit_worker.py`)**: Clean `STTProvider`, `LLMProvider`, and `TTSProvider` protocols decouple turn orchestration, tool calling, and interruption/barge-in handling from vendor SDKs. Install optional `[livekit]` extras to connect to LiveKit Cloud or self-hosted LiveKit.
- **Real-Time PII Redaction Middleware (`pii.py`)**: Scrubs credit cards, CVVs, emails, phone numbers, and ID numbers immediately after ASR and before LLM planning, transcript persistence, or warm-transfer handoff while preserving order/appointment identifiers (`ORD-*`, `APT-*`, `SLOT-*`).
- **Graceful Warm-Transfer Escalation (`escalation.py`)**: Deterministic triggers for payment/billing policy boundaries, explicit human requests, caller frustration, consecutive low-confidence ASR turns, and turn limits. Builds a structured `WarmTransferPacket` targeting the right SIP queue (`billing` vs `support`).
- **Offline Synthetic Call Eval Suite (`eval_harness.py`, `scenarios/call_scenarios.jsonl`)**: Runs 6 realistic multi-turn call scenarios offline in CI verifying exact tool sequences, barge-in handling, escalation accuracy, warm-transfer packet generation, zero PII leaks, and p95 turn latency budgets.
- **AWS Deployment & Local Runtime (`infra/aws/`, `Dockerfile`, `docker-compose.yml`)**: Private-subnet ECS Fargate worker service (egress-only security group for WebRTC UDP + HTTPS/WSS), AWS Secrets Manager credential injection, least-privilege IAM roles, and CloudWatch Logs, validated via `terraform fmt -check` and `terraform validate` in CI.

## Quickstart

Requires Python 3.11+ and [uv](https://docs.astral.sh/uv/).

```bash
# Install package and dev tools
uv sync --extra dev

# Lint, format check, strict type check, and unit/integration tests
uv run ruff check src tests
uv run ruff format --check src tests
uv run mypy src
uv run pytest -v

# Run the offline 6-scenario synthetic multi-turn call evaluation gate
uv run voice-agent eval-calls --report-out eval-reports/voice_eval.json

# Simulate a 3-turn order lookup + slot check + booking call
uv run voice-agent simulate-call

# Inspect LiveKit worker runtime configuration
uv run voice-agent worker-config
```

### Validating AWS Terraform IaC Locally

```bash
terraform fmt -check -recursive infra
cd infra/aws && terraform init -backend=false && terraform validate
```

## Architecture Decision Records

- [ADR 0001: Real-Time PII Redaction Middleware Before Planning, Persistence, and Logging](docs/adr/0001-realtime-pii-redaction-middleware.md)
- [ADR 0002: Code-Owned Escalation Policy and Structured Warm-Transfer Handoff](docs/adr/0002-deterministic-warm-transfer-escalation.md)

## License

MIT License. See [LICENSE](LICENSE).
