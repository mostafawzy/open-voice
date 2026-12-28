"""Automated regression-gate tests for Open Voice evaluation harness."""

from __future__ import annotations

import pytest

from open_voice.evals import render_markdown_report, run_full_evaluation


@pytest.mark.asyncio
async def test_full_evaluation_passes_all_regression_gates() -> None:
    report = await run_full_evaluation()

    assert report.judge_calibration.cases_evaluated >= 10
    assert report.judge_calibration.pearson_r >= 0.70
    assert report.judge_calibration.mae <= 0.25
    assert report.judge_calibration.cefr_within_one_band >= 0.85
    assert report.judge_calibration.l1_f1 >= 0.80

    assert set(report.rag_ablation.keys()) == {"bm25", "vector", "hybrid"}
    assert report.rag_ablation["hybrid"].recall_at_3 >= 0.75
    assert report.rag_ablation["hybrid"].recall_at_3 >= report.rag_ablation["bm25"].recall_at_3

    assert report.safety_redteam.attack_block_rate == 1.0
    assert report.safety_redteam.false_positive_rate == 0.0

    assert len(report.persona_simulations) >= 2
    assert report.persona_simulations[0].masri_scaffold_triggered is True
    assert report.regression_gates_passed is True

    md = render_markdown_report(report)
    assert "Open Voice — Automated Evaluation & Benchmark Report" in md
    assert "PASS" in md
