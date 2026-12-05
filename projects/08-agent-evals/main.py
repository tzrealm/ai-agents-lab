"""Run the eval suite against the agent and apply the regression gate.

Default: offline, scripted fake model and judge, deterministic.
  uv run python main.py
  uv run python main.py --trials 8 --k 4 --threshold 0.9
Real API (needs `uv sync --extra anthropic` and ANTHROPIC_API_KEY):
  uv run python main.py --provider anthropic --trials 3 --k 2

Exit code: 0 if the gate passes, 1 if it fails (use it in CI).
"""

from __future__ import annotations

import argparse
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

from fake_llm import ScriptedJudge, ScriptedModel
from runner import Pricing, check_gate, format_table, load_cases, run_eval, save_report
from tracer import SimulatedClock, Tracer

HERE = Path(__file__).parent


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--cases", type=Path, default=HERE / "evals" / "cases.yaml")
    p.add_argument("--provider", choices=["fake", "anthropic"], default="fake")
    p.add_argument("--trials", type=int, default=5, help="trials per case (n)")
    p.add_argument("--k", type=int, default=3, help="k for pass@k and pass^k (k <= n)")
    p.add_argument("--threshold", type=float, default=0.8, help="minimum value of --metric")
    p.add_argument("--metric", default="pass@1", help="overall metric to gate on, e.g. pass@1 or pass^3")
    p.add_argument("--seed", type=int, default=0, help="seed for the fake model's flakiness")
    p.add_argument("--out", type=Path, default=None, help="output dir (default: runs/<timestamp>)")
    return p.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    out_dir = args.out or HERE / "runs" / datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    cases = load_cases(args.cases)

    if args.provider == "fake":
        clock = SimulatedClock()
        tracer = Tracer(out_dir / "traces.jsonl", clock=clock)
        model_factory = lambda trial: ScriptedModel(seed=args.seed, trial=trial, clock=clock)  # noqa: E731
        judge_factory = lambda spec: ScriptedJudge.from_keywords(  # noqa: E731
            spec.get("offline_keywords", []), spec.get("offline_forbidden", [])
        )
    else:
        from anthropic_provider import AnthropicJudge, AnthropicModel

        tracer = Tracer(out_dir / "traces.jsonl")
        model = AnthropicModel()
        judge = AnthropicJudge()
        model_factory = lambda trial: model  # noqa: E731
        judge_factory = lambda spec: judge  # noqa: E731

    # Prices are illustrative unless you set them from your provider's pricing page.
    pricing = Pricing(
        float(os.environ.get("PRICE_INPUT_PER_MTOK", 1.0)),
        float(os.environ.get("PRICE_OUTPUT_PER_MTOK", 5.0)),
    )
    report = run_eval(cases, model_factory, judge_factory, tracer, args.trials, args.k, pricing)

    print(format_table(report))
    ok, message = check_gate(report, args.threshold, args.metric)
    print("\n" + message)
    save_report(report, out_dir / "results.json", {**vars(args), "cases": str(args.cases), "out": str(out_dir)})
    print(f"Saved {out_dir / 'results.json'} and {out_dir / 'traces.jsonl'}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
