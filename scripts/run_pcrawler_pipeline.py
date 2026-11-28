import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
from urllib.parse import urlparse


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from agents.orchestrator import run_pipeline


def positive_integer(value):
    try:
        number = int(value)
    except ValueError as error:
        raise argparse.ArgumentTypeError("must be an integer") from error
    if number < 1:
        raise argparse.ArgumentTypeError("must be at least 1")
    return number


def nonnegative_integer(value):
    try:
        number = int(value)
    except ValueError as error:
        raise argparse.ArgumentTypeError("must be an integer") from error
    if number < 0:
        raise argparse.ArgumentTypeError("must be zero or greater")
    return number


def validate_cli(args):
    parsed = urlparse(args.target_url)
    if parsed.scheme != "http" or parsed.hostname not in {"127.0.0.1", "localhost", "::1"} or parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise ValueError("target must be an HTTP loopback fixture URL without credentials, query, or fragment")
    if args.strategy == "agent" and args.max_llm_calls < 1:
        raise ValueError("--strategy agent requires --max-llm-calls greater than zero")
    if args.strategy != "evidence_feedback" and args.feedback_file:
        raise ValueError("--feedback-file is only valid with --strategy evidence_feedback")
    if args.strategy == "evidence_feedback" and not args.feedback_file:
        raise ValueError("--strategy evidence_feedback requires --feedback-file from an earlier measured run")
    if (args.behavior_analysis_qwen or args.validation_planning_qwen) and args.max_llm_calls < 1:
        raise ValueError("Qwen analysis or planning requires --max-llm-calls greater than zero")
    feedback = None
    if args.feedback_file:
        feedback = (ROOT / args.feedback_file).resolve()
        try:
            feedback.relative_to(ROOT)
        except ValueError as error:
            raise ValueError("feedback file must be inside the project directory") from error
        if not feedback.is_file():
            raise ValueError("feedback file does not exist")
    output = (ROOT / args.output_dir).resolve()
    try:
        output.relative_to(ROOT)
    except ValueError as error:
        raise ValueError("output directory must be inside the project directory") from error
    if output.exists():
        raise ValueError("output directory already exists; choose a new run directory")
    for name in ["max_depth"]:
        if getattr(args, name) < 0:
            raise ValueError(f"--{name.replace('_', '-')} must be zero or greater")
    return output, feedback


def make_parser():
    parser = argparse.ArgumentParser(
        description="Run a bounded pCrawler research pipeline against an authorized loopback fixture.",
        epilog="Validation execution is disabled unless --execute-validation is supplied. Optional Qwen agents require a configured local endpoint and a positive LLM-call budget."
    )
    parser.add_argument("--target-url", default="http://127.0.0.1:8000/dynamic-panels", help="HTTP loopback fixture URL (default: dynamic-panels)")
    parser.add_argument("--output-dir", help="new project-relative run directory; defaults to a unique data/raw/pipeline_<UTC> directory")
    parser.add_argument("--strategy", choices=["bfs", "random", "novelty", "fp_guided", "agent", "evidence_feedback"], default="bfs", help="exploration strategy (default: bfs)")
    parser.add_argument("--max-depth", type=nonnegative_integer, default=2, help="maximum interaction depth, at most 10")
    parser.add_argument("--max-expansions", type=positive_integer, default=10, help="maximum exploration expansions")
    parser.add_argument("--max-states", type=positive_integer, default=20, help="maximum discovered states")
    parser.add_argument("--max-findings", type=positive_integer, default=10, help="maximum findings processed downstream")
    parser.add_argument("--max-llm-calls", type=nonnegative_integer, default=0, help="global optional local-model call budget (default: disabled)")
    parser.add_argument("--max-validations", type=nonnegative_integer, default=1, help="maximum deterministic validation procedures")
    parser.add_argument("--max-browser-actions", type=positive_integer, default=120, help="global browser-action budget")
    parser.add_argument("--wall-clock-seconds", type=positive_integer, default=900, help="global elapsed-time limit")
    parser.add_argument("--seed", type=int, default=42, help="random strategy seed")
    parser.add_argument("--navigation-wait", choices=["domcontentloaded", "load", "networkidle"], default="domcontentloaded", help="navigation readiness condition")
    parser.add_argument("--behavior-analysis-qwen", action="store_true", help="request optional Qwen behavior analysis with existing guard and fallback")
    parser.add_argument("--validation-planning-qwen", action="store_true", help="request optional Qwen validation planning with existing guard and fallback")
    parser.add_argument("--execute-validation", action="store_true", help="explicitly permit existing deterministic loopback validation protocol")
    parser.add_argument("--feedback-file", help="project-relative measured evidence from an earlier run; only for evidence_feedback")
    return parser


def write_interrupted(output_dir, target_url, strategy):
    output_dir.mkdir(parents=True, exist_ok=True)
    report_path = output_dir / "pipeline_report.json"
    if report_path.exists():
        return
    partial_artifacts = [path.name for path in output_dir.iterdir() if path.is_file()]
    report = {
        "pipeline_version": "1.0",
        "run_id": output_dir.name,
        "status": "interrupted",
        "configuration": {"target_url": "[loopback target]", "exploration_strategy": strategy},
        "artifacts": {"partial_files": partial_artifacts},
        "stages": [{"name": "pipeline", "status": "interrupted", "continued": False, "error": "KeyboardInterrupt"}],
        "errors": [{"stage": "pipeline", "category": "KeyboardInterrupt", "message": "Run interrupted by user; partial artifacts were preserved."}]
    }
    with report_path.open("x", encoding="utf-8") as stream:
        json.dump(report, stream, indent=2)
        stream.write("\n")


def main(argv=None):
    parser = make_parser()
    args = parser.parse_args(argv)
    if args.max_depth > 10:
        parser.error("--max-depth must be at most 10")
    if not args.output_dir:
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        args.output_dir = f"data/raw/pipeline_{timestamp}"
    try:
        output, feedback = validate_cli(args)
    except ValueError as error:
        parser.error(str(error))
    config = {
        "target_url": args.target_url,
        "output_dir": str(output),
        "exploration_strategy": args.strategy,
        "max_depth": args.max_depth,
        "seed": args.seed,
        "navigation_wait": args.navigation_wait,
        "behavior_analysis_qwen": args.behavior_analysis_qwen,
        "validation_planning_qwen": args.validation_planning_qwen,
        "execute_validation": args.execute_validation,
        "feedback_file": str(feedback) if feedback else None,
        "budgets": {
            "max_expansions": args.max_expansions,
            "max_states": args.max_states,
            "max_findings": args.max_findings,
            "max_llm_calls": args.max_llm_calls,
            "max_validations": args.max_validations,
            "max_browser_actions": args.max_browser_actions,
            "wall_clock_seconds": args.wall_clock_seconds
        }
    }
    try:
        report = run_pipeline(config)
    except KeyboardInterrupt:
        write_interrupted(output, args.target_url, args.strategy)
        print(f"Run interrupted; partial evidence preserved at {output}", file=sys.stderr)
        raise SystemExit(130)
    summary = report.get("global_usage", {})
    exploration = report.get("exploration_summary") or {}
    model = report.get("model_usage", {})
    accepted = sum(item.get("accepted", 0) for item in model.values() if isinstance(item, dict))
    fallbacks = sum(item.get("fallbacks", 0) for item in model.values() if isinstance(item, dict))
    assessments = []
    completed_validations = 0
    for finding in report.get("findings", []):
        validation = finding.get("deterministic_validation") or {}
        plan = finding.get("validation_plan") or {}
        execution = plan.get("deterministic_execution") or {}
        result = validation.get("result") or {}
        assessment = result.get("assessment", execution.get("assessment"))
        if assessment:
            assessments.append(assessment)
        completed_validations += int(execution.get("status") == "completed")
    inconclusive = sum(value in {"inconclusive", "incomplete"} for value in assessments)
    print(f"Run: {report.get('run_id', output.name)}")
    print(f"Status: {report.get('status', 'unknown')}")
    print(f"Target origin: {urlparse(args.target_url).scheme}://{urlparse(args.target_url).netloc}")
    print(f"Exploration strategy: {report.get('configuration', {}).get('strategy_used', args.strategy)}")
    print(f"States: {exploration.get('states', 0)} | Actions: {summary.get('browser_actions', 0)} | API observations: {exploration.get('api_events', 0)} | Findings: {len(report.get('findings', []))}")
    print(f"Validation procedures started: {summary.get('validation_count', 0)} | completed: {completed_validations} | condition trials: {summary.get('validation_condition_trials', 0)} | inconclusive findings: {inconclusive}")
    print(f"Accepted LLM decisions: {accepted} | Deterministic fallbacks: {fallbacks}")
    print(f"Elapsed: {report.get('elapsed_seconds', 0):.2f}s")
    print(f"Output: {output}")
    if report.get("status") != "completed":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
