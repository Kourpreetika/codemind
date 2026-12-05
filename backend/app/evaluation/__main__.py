"""Run the fixed retrieval evaluation and exit nonzero when a case misses."""

import asyncio
import sys

from app.evaluation.runner import run_gold_evaluation


def main() -> None:
    report = asyncio.run(run_gold_evaluation())
    print(report.render())
    if not report.passed:
        sys.exit(1)


if __name__ == "__main__":
    main()
