"""Automated evaluation & benchmarking harness for Open Voice."""

from .runner import EvaluationReport, render_markdown_report, run_full_evaluation

__all__ = ["EvaluationReport", "render_markdown_report", "run_full_evaluation"]
