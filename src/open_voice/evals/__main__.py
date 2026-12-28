"""CLI entrypoint for running Open Voice evaluation & regression benchmarks."""

from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

from .runner import render_markdown_report, run_full_evaluation


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Open Voice automated evaluation & RAG ablation benchmarks.")
    parser.add_argument(
        "--out",
        type=Path,
        default=Path("reports/benchmark.md"),
        help="Path to write Markdown benchmark report.",
    )
    parser.add_argument(
        "--json",
        type=Path,
        default=Path("reports/benchmark.json"),
        help="Path to write JSON benchmark report.",
    )
    parser.add_argument(
        "--fail-on-regression",
        action="store_true",
        help="Exit with code 1 if any CI regression gate fails.",
    )
    args = parser.parse_args()

    report = asyncio.run(run_full_evaluation())
    md = render_markdown_report(report)

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(md, encoding="utf-8")
    args.json.parent.mkdir(parents=True, exist_ok=True)
    args.json.write_text(report.model_dump_json(indent=2), encoding="utf-8")

    print(md)
    if args.fail_on_regression and not report.regression_gates_passed:
        sys.exit(1)


if __name__ == "__main__":
    main()
