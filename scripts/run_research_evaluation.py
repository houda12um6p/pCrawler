import argparse
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from agents.exploration_agent import load_configuration


def crawl_action_reservation(expansions, depth):
    return expansions * max(1, depth)


def validation_action_reservation(path_length, repetitions):
    return max(0, 2 * path_length - 1) * repetitions


def fixture_server():
    try:
        with urlopen("http://127.0.0.1:8000/", timeout=1):
            return None
    except Exception:
        process = subprocess.Popen([sys.executable, str(ROOT / "fixtures/app.py")], cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(60):
            if process.poll() is not None:
                raise RuntimeError("Fixture server exited during startup")
            try:
                with urlopen("http://127.0.0.1:8000/", timeout=1):
                    return process
            except (URLError, TimeoutError):
                time.sleep(0.1)
        process.terminate()
        raise RuntimeError("Fixture server did not become ready")


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def run():
    parser = argparse.ArgumentParser()
    parser.add_argument("--split", choices=["development", "held_out", "all"], default="development")
    parser.add_argument("--strategies", default="bfs,random,novelty,fp_guided")
    parser.add_argument("--repetitions", type=int, default=1)
    parser.add_argument("--max-runs", type=int, default=12)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--output-root", default="data/raw/research_evaluation")
    parser.add_argument("--qwen", action="store_true")
    parser.add_argument("--feedback-file")
    parser.add_argument("--max-runtime-seconds", type=int, default=1800)
    parser.add_argument("--max-total-browser-actions", type=int, default=500)
    parser.add_argument("--max-llm-calls", type=int, default=0)
    parser.add_argument("--scenario-ids")
    parser.add_argument("--expansion-budget", type=int)
    parser.add_argument("--validate-discoveries", action="store_true")
    parser.add_argument("--max-validation-experiments", type=int, default=0)
    parser.add_argument("--validation-repetitions", type=int, default=1)
    args = parser.parse_args()
    if args.repetitions < 1 or args.max_runs < 1 or args.max_runtime_seconds < 1 or args.max_total_browser_actions < 1 or args.max_llm_calls < 0 or args.max_validation_experiments < 0 or args.validation_repetitions < 1 or args.validation_repetitions > 5:
        raise SystemExit("Run limits must be positive")
    if args.expansion_budget is not None and args.expansion_budget < 1:
        raise SystemExit("Expansion budget must be positive")
    if args.validate_discoveries and args.max_validation_experiments < 1:
        raise SystemExit("--validate-discoveries requires a positive --max-validation-experiments")
    strategies = [item.strip() for item in args.strategies.split(",") if item.strip()]
    allowed = {"bfs", "random", "novelty", "fp_guided", "evidence_feedback", "agent"}
    if any(item not in allowed for item in strategies):
        raise SystemExit("Unsupported strategy")
    if args.qwen and "agent" not in strategies:
        raise SystemExit("--qwen requires the agent strategy")
    if "agent" in strategies and not args.qwen:
        raise SystemExit("agent strategy requires explicit --qwen")
    if "agent" in strategies and args.max_llm_calls < 1:
        raise SystemExit("agent strategy requires a positive --max-llm-calls")
    feedback_path = None
    if "evidence_feedback" in strategies:
        if not args.feedback_file:
            raise SystemExit("evidence_feedback requires a previously acquired --feedback-file")
        feedback_path = (ROOT / args.feedback_file).resolve()
        feedback_path.relative_to(ROOT)
        feedback_data = read_json(feedback_path)
        if not isinstance(feedback_data, dict) or feedback_data.get("feedback_schema_version") != "1.0":
            raise SystemExit("Unsupported feedback artifact")
    configuration = load_configuration() if args.qwen else None
    manifest = read_json(ROOT / "data/benchmarks/pcrawler_research/manifest.json")
    splits = ["development", "held_out"] if args.split == "all" else [args.split]
    scenarios = [(split, item) for split in splits for item in manifest[split]]
    if args.scenario_ids:
        selected = {item.strip() for item in args.scenario_ids.split(",") if item.strip()}
        scenarios = [(split, item) for split, item in scenarios if item["scenario_id"] in selected]
        if {item["scenario_id"] for _, item in scenarios} != selected:
            raise SystemExit("Unknown scenario ID or scenario outside selected split")
    planned_all = [(split, scenario, strategy, rep) for split, scenario in scenarios for strategy in strategies for rep in range(args.repetitions)]
    planned = planned_all[:args.max_runs]
    omitted_by_run_budget = [{"scenario_id": scenario["scenario_id"], "split": split, "strategy": strategy, "repetition": repetition, "seed": args.seed + repetition, "status": "not_started_run_budget"} for split, scenario, strategy, repetition in planned_all[args.max_runs:]]
    output_root = (ROOT / args.output_root).resolve()
    output_root.relative_to(ROOT)
    output_root.mkdir(parents=True, exist_ok=True)
    run_id = datetime.now(timezone.utc).strftime("phase29_%Y%m%dT%H%M%SZ")
    directory = output_root / run_id
    directory.mkdir(exist_ok=False)
    server = fixture_server()
    began = time.monotonic()
    records = list(omitted_by_run_budget)
    browser_actions = 0
    validation_experiments = 0
    llm_calls_used = 0
    try:
        revision = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True, timeout=2, check=False).stdout.strip() or None
    except Exception:
        revision = None
    try:
        for index, (split, scenario, strategy, repetition) in enumerate(planned):
            expansion_budget = min(scenario["max_expansions"], args.expansion_budget) if args.expansion_budget is not None else scenario["max_expansions"]
            if strategy == "agent":
                remaining_calls = args.max_llm_calls - llm_calls_used
                if remaining_calls <= 0:
                    records.append({"scenario_id": scenario["scenario_id"], "split": split, "strategy": strategy, "repetition": repetition, "seed": args.seed + repetition, "status": "not_started_llm_budget"})
                    continue
                expansion_budget = min(expansion_budget, remaining_calls)
            remaining = args.max_runtime_seconds - (time.monotonic() - began)
            if remaining <= 0:
                records.append({"scenario_id": scenario["scenario_id"], "split": split, "strategy": strategy, "repetition": repetition, "seed": args.seed + repetition, "status": "not_started_runtime_budget"})
                continue
            action_reserve = crawl_action_reservation(expansion_budget, scenario["max_depth"])
            if browser_actions + action_reserve > args.max_total_browser_actions:
                records.append({"scenario_id": scenario["scenario_id"], "split": split, "strategy": strategy, "repetition": repetition, "seed": args.seed + repetition, "status": "not_started_browser_budget", "reserved_browser_actions": action_reserve})
                continue
            artifact = directory / f"{index:03d}_{scenario['scenario_id']}_{strategy}_r{repetition}.json"
            command = [sys.executable, "scripts/crawl_journey.py", "--url", f"http://127.0.0.1:8000{scenario['route']}", "--output", str(artifact), "--strategy", strategy, "--seed", str(args.seed + repetition), "--max-depth", str(scenario["max_depth"]), "--max-states", str(scenario["max_states"]), "--max-expansions", str(expansion_budget), "--navigation-wait", "domcontentloaded"]
            if strategy == "evidence_feedback":
                command.extend(["--evidence-feedback", str(feedback_path)])
            started = time.monotonic()
            status = "completed"
            error = None
            try:
                result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, timeout=max(1, remaining))
                if result.returncode != 0:
                    status = "failed"
                    error = (result.stderr or result.stdout or "crawler exited unsuccessfully")[-1000:]
            except subprocess.TimeoutExpired:
                status = "incomplete_timeout"
                error = "runner runtime budget expired during crawl"
            elapsed = time.monotonic() - started
            try:
                evidence = read_json(artifact) if artifact.is_file() else {}
            except (OSError, json.JSONDecodeError):
                evidence = {}
                if status == "completed":
                    status = "incomplete_output"
                    error = "crawler output was absent or malformed"
            summary = evidence.get("summary", {})
            browser_actions += summary.get("transitions_attempted") or 0
            llm_calls_used += len(evidence.get("agent_decisions", []))
            validation_results = []
            if args.validate_discoveries and status == "completed":
                seen = set()
                for observation in evidence.get("unique_api_observations", []):
                    path = observation.get("path")
                    if not isinstance(path, list) or not path or not observation.get("events"):
                        continue
                    for event in observation["events"]:
                        api = event.get("api")
                        identity = (api, tuple(path))
                        if not isinstance(api, str) or identity in seen:
                            continue
                        seen.add(identity)
                        if validation_experiments >= args.max_validation_experiments:
                            break
                        validation_trials = 3 * args.validation_repetitions
                        trial_actions = validation_action_reservation(len(path), args.validation_repetitions)
                        if browser_actions + trial_actions > args.max_total_browser_actions:
                            validation_results.append({"api": api, "path": path, "status": "not_started_browser_budget"})
                            break
                        report_path = directory / f"{index:03d}_validation_{validation_experiments:03d}.json"
                        validate_command = [sys.executable, "scripts/validate_trigger.py", "--url", evidence.get("starting_url", ""), "--path", json.dumps(path, separators=(",", ":")), "--api", api, "--runs", str(args.validation_repetitions), "--output", str(report_path)]
                        validate_started = time.monotonic()
                        validate_remaining = args.max_runtime_seconds - (time.monotonic() - began)
                        if validate_remaining <= 0:
                            validation_results.append({"api": api, "path": path, "status": "not_started_runtime_budget"})
                            break
                        try:
                            validate_process = subprocess.run(validate_command, cwd=ROOT, capture_output=True, text=True, timeout=validate_remaining)
                            validate_status = "completed" if validate_process.returncode == 0 else "failed"
                            validate_error = None if validate_process.returncode == 0 else (validate_process.stderr or validate_process.stdout or "validator exited unsuccessfully")[-1000:]
                        except subprocess.TimeoutExpired:
                            validate_status = "incomplete_timeout"
                            validate_error = "runner runtime budget expired during validation"
                        try:
                            validation_data = read_json(report_path) if report_path.is_file() else {}
                        except (OSError, json.JSONDecodeError):
                            validation_data = {}
                            validate_status = "incomplete_output"
                            validate_error = "validator output was absent or malformed"
                        browser_actions += trial_actions
                        validation_results.append({"api": api, "path": path, "status": validate_status, "artifact": str(report_path.relative_to(ROOT)) if report_path.is_file() else None, "assessment": validation_data.get("summary", {}).get("assessment"), "completed_trials": validation_data.get("summary", {}).get("completed_trials"), "incomplete_trials": validation_data.get("summary", {}).get("incomplete_trials"), "validation_trials_reserved": validation_trials, "browser_actions_reserved": trial_actions, "wall_seconds": time.monotonic() - validate_started, "error": validate_error})
                        validation_experiments += 1
                    if validation_experiments >= args.max_validation_experiments:
                        break
            records.append({
                "scenario_id": scenario["scenario_id"], "split": split, "route": scenario["route"], "strategy": strategy,
                "repetition": repetition, "seed": args.seed + repetition, "status": status, "artifact": str(artifact.relative_to(ROOT)),
                "wall_seconds": time.monotonic() - started, "wall_seconds_includes_validation": True, "crawl_process_seconds": elapsed, "crawler_seconds": summary.get("elapsed_seconds"),
                "expansion_budget": expansion_budget, "expansions": summary.get("expansions_attempted"),
                "state_budget": scenario["max_states"], "states": summary.get("states_discovered"),
                "browser_transitions": summary.get("transitions_attempted"), "api_events": summary.get("api_events_observed"),
                "llm_calls": len(evidence.get("agent_decisions", [])), "llm_successful_calls": evidence.get("agent_summary", {}).get("successful_calls", 0), "llm_failed_calls": evidence.get("agent_summary", {}).get("failed_calls", 0), "llm_latencies": [item.get("request_latency_seconds") for item in evidence.get("agent_decisions", []) if isinstance(item.get("request_latency_seconds"), (int, float))],
                "llm_tokens": {"prompt": sum((item.get("token_usage") or {}).get("prompt_tokens", 0) for item in evidence.get("agent_decisions", [])), "completion": sum((item.get("token_usage") or {}).get("completion_tokens", 0) for item in evidence.get("agent_decisions", []))},
                "feedback_decisions": len(evidence.get("evidence_feedback_decisions", [])), "feedback_priority_changes": sum(item.get("priority_score", 0) > 0 for item in evidence.get("evidence_feedback_decisions", [])),
                "model": configuration.get("model") if strategy == "agent" and configuration else None, "validation_results": validation_results, "error": error
            })
            print(f"{index + 1}/{len(planned)} {scenario['scenario_id']} {strategy} {status} {records[-1].get('wall_seconds', elapsed):.2f}s", flush=True)
        value = {
            "evaluation_version": "1.0", "run_id": run_id, "benchmark_version": manifest["benchmark_version"],
            "split": args.split, "strategies": strategies, "repetitions_requested": args.repetitions, "runs_requested": len(planned_all), "runs_planned": len(planned),
            "runs_completed": sum(item["status"] == "completed" for item in records), "runs_failed_or_incomplete": sum(item["status"] != "completed" for item in records),
            "budgets": {"max_runs": args.max_runs, "max_runtime_seconds": args.max_runtime_seconds, "max_total_browser_actions": args.max_total_browser_actions, "browser_actions_used": browser_actions, "max_llm_calls": args.max_llm_calls, "llm_calls_used": llm_calls_used, "max_validation_experiments": args.max_validation_experiments, "validation_experiments_used": validation_experiments, "validation_repetitions": args.validation_repetitions, "per_scenario_expansions": "manifest limit", "reservation_rule": "Before each crawl reserve max_expansions multiplied by max_depth; validation reserves its deterministic interaction work."},
            "source_revision": revision,
            "configuration": {"seed_base": args.seed, "model": configuration.get("model") if configuration else None, "llm_endpoint_host": "local configured endpoint" if configuration else None, "network_scope": "existing loopback fixture restrictions", "instrumentation": "existing selected Canvas/WebGL instrumentation", "feedback_artifact": str(feedback_path.relative_to(ROOT)) if feedback_path else None},
            "elapsed_seconds": time.monotonic() - began, "records": records
        }
        (directory / "run_manifest.json").write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")
        print(directory.relative_to(ROOT))
    finally:
        if server is not None:
            server.terminate()
            server.wait(timeout=5)


if __name__ == "__main__":
    run()
