"""CLI: uv run python -m dojo.evals --model qwen2.5:7b --runs 2"""

import argparse
import sys
from pathlib import Path

from dojo.core.config import get_settings
from dojo.evals.dataset import DATASET, load_cases
from dojo.evals.metrics import CaseResult
from dojo.evals.report import write_report
from dojo.evals.runner import OllamaEvalAgents, run_eval

RESULTS = DATASET.parents[1] / "results"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Evaluate the AI agents on the reference dataset.")
    parser.add_argument("--model", default=None, help="Ollama model (default: the configured one)")
    parser.add_argument("--runs", type=int, default=2, help="Evaluator runs per case (stability)")
    parser.add_argument("--no-coach", action="store_true", help="Skip the Coach checks")
    parser.add_argument("--only", default=None, help="Run cases whose id contains this text")
    parser.add_argument("--out", type=Path, default=RESULTS, help="Results directory")
    parser.add_argument("--check", action="store_true", help="Exit 1 if a quality gate fails")
    args = parser.parse_args(argv)

    model = args.model or get_settings().ollama_model
    cases = [c for c in load_cases() if not args.only or args.only in c.id]
    print(f"Evaluating {model} on {len(cases)} cases × {args.runs} runs…", flush=True)

    def progress(r: CaseResult) -> None:
        mark = "ok" if r.in_range else "OUT"
        print(f"  {r.case.id:28} {r.mean_overall!s:>5}  {mark}  {r.errors or ''}", flush=True)

    report = run_eval(
        OllamaEvalAgents(model),
        cases,
        model=model,
        runs=args.runs,
        coach=not args.no_coach,
        progress=progress,
    )
    json_path, md_path = write_report(report, args.out)
    metrics = report["metrics"]
    print(f"\nGates {'PASSED' if metrics['passed'] else 'FAILED'}: {metrics['gates']}")
    print(f"Wrote {json_path} and {md_path}")
    return 1 if args.check and not metrics["passed"] else 0


if __name__ == "__main__":
    sys.exit(main())
