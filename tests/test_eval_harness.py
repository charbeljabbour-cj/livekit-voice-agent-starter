"""Tests verifying the offline multi-turn synthetic voice evaluation suite."""

from __future__ import annotations

from livekit_voice_agent.eval_harness import run_voice_eval_suite


async def test_all_synthetic_voice_scenarios_pass_offline() -> None:
    report = await run_voice_eval_suite()
    assert report.total_scenarios == 6
    assert report.all_passed is True
    assert report.pass_rate == 1.0
    assert report.total_pii_redactions >= 3
