"""CLI for running offline synthetic voice evaluations, call simulations, and worker diagnostics."""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

from livekit_voice_agent.eval_harness import run_voice_eval_suite
from livekit_voice_agent.livekit_worker import describe_livekit_runtime
from livekit_voice_agent.schemas import IncomingUtterance
from livekit_voice_agent.session import VoiceSessionOrchestrator


async def _cmd_eval_calls(scenarios_path: Path | None, report_out: Path | None) -> int:
    report = await run_voice_eval_suite(scenarios_path)
    rendered = report.model_dump_json(indent=2)
    if report_out is not None:
        report_out.parent.mkdir(parents=True, exist_ok=True)
        report_out.write_text(rendered + "\n", encoding="utf-8")
    print(rendered)
    return 0 if report.all_passed else 1


async def _cmd_simulate_call() -> int:
    orchestrator = VoiceSessionOrchestrator(call_id="sim-call-001")
    summary = await orchestrator.run_conversation(
        [
            IncomingUtterance(text="Hi, can you check the status of order ORD-1042?"),
            IncomingUtterance(text="What appointment slots are available?"),
            IncomingUtterance(text="Please book SLOT-PM-1 for ORD-1042."),
        ]
    )
    print(summary.model_dump_json(indent=2))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="voice-agent",
        description="LiveKit Voice Agent Starter CLI (offline evals, simulation, worker status).",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    eval_cmd = sub.add_parser("eval-calls", help="Run synthetic multi-turn voice eval suite.")
    eval_cmd.add_argument("--scenarios", type=Path, default=None)
    eval_cmd.add_argument("--report-out", type=Path, default=None)

    sub.add_parser("simulate-call", help="Simulate a 3-turn order + booking voice call offline.")
    sub.add_parser("worker-config", help="Print LiveKit worker configuration and middleware state.")

    args = parser.parse_args(argv)
    if args.command == "eval-calls":
        return asyncio.run(_cmd_eval_calls(args.scenarios, args.report_out))
    if args.command == "simulate-call":
        return asyncio.run(_cmd_simulate_call())
    if args.command == "worker-config":
        print(json.dumps(describe_livekit_runtime(), indent=2))
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())
