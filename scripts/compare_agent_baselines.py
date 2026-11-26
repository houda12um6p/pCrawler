import csv
import json
import subprocess
import sys
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from agents.exploration_agent import load_configuration
from scripts.compare_feedback_strategies import CATEGORIES, evaluate_run, webgl_available


URL = "http://127.0.0.1:8000/feedback-benchmark"
OUTPUT_DIRECTORY = ROOT / "data" / "raw" / "agent_baseline_pilot"
BUDGETS = [4, 8]
RANDOM_SEEDS = [42, 43, 44]
MAX_DEPTH = 3
MAX_STATES = 30


def job_plan():
    jobs = []

    for budget in BUDGETS:
        jobs.extend([
            {"strategy": "bfs", "budget": budget, "seed": 42, "repetition": None},
            {"strategy": "novelty", "budget": budget, "seed": 42, "repetition": None},
            {"strategy": "fp_guided", "budget": budget, "seed": 42, "repetition": None}
        ])
        jobs.extend({"strategy": "random", "budget": budget, "seed": seed, "repetition": None} for seed in RANDOM_SEEDS)
        jobs.extend({"strategy": "agent", "budget": budget, "seed": 42, "repetition": repetition} for repetition in range(1, 4))

    return jobs


def run_name(job):
    name = f"{job['strategy']}_budget_{job['budget']}"
    if job["strategy"] == "random":
        return f"{name}_seed_{job['seed']}"
    if job["strategy"] == "agent":
        return f"{name}_run_{job['repetition']}"
    return name


def command_for_job(job, output):
    return [
        sys.executable,
        "scripts/crawl_journey.py",
        "--url", URL,
        "--output", str(output),
        "--max-depth", str(MAX_DEPTH),
        "--max-states", str(MAX_STATES),
        "--max-expansions", str(job["budget"]),
        "--strategy", job["strategy"],
        "--seed", str(job["seed"])
    ]


def failed_evidence(job, error):
    return {
        "starting_url": URL,
        "strategy": job["strategy"],
        "seed": job["seed"],
        "limits": {"max_depth": MAX_DEPTH, "max_states": MAX_STATES, "max_expansions": job["budget"]},
        "states": [],
        "api_observations": [],
        "unique_api_observations": [],
        "raw_replay_observations": [],
        "agent_decisions": [],
        "agent_errors": [],
        "agent_summary": {"successful_calls": 0, "failed_calls": 0},
        "errors": [{"error": error}],
        "summary": {
            "states_discovered": None,
            "expansions_attempted": None,
            "states_expanded": None,
            "transitions_attempted": None,
            "candidate_transitions_discovered": None,
            "api_events": None,
            "first_event_expansion": None,
            "time_to_first_event_seconds": None,
            "elapsed_seconds": None,
            "stop_reason": "execution_error"
        }
    }


def run_job(job):
    output = OUTPUT_DIRECTORY / f"{run_name(job)}.json"
    result = subprocess.run(command_for_job(job, output), cwd=ROOT, text=True, capture_output=True)

    if result.returncode == 0 and output.exists():
        return json.loads(output.read_text(encoding="utf-8")), output

    evidence = failed_evidence(job, result.stderr or result.stdout or "Crawler failed")
    output.write_text(json.dumps(evidence, indent=2) + "\n", encoding="utf-8")
    return evidence, output


def verify_model(configuration):
    try:
        with urlopen(f"{configuration['base_url']}/models", timeout=configuration["timeout"]) as response:
            models = json.loads(response.read().decode("utf-8"))
    except (URLError, OSError, json.JSONDecodeError) as error:
        raise RuntimeError("Local LLM endpoint is unavailable") from error

    if configuration["model"] not in {item.get("id") for item in models.get("data", [])}:
        raise RuntimeError("Configured LLM model is unavailable")


def target_discoveries(evidence, observations, is_webgl_available):
    counts, discoveries, _, _ = evaluate_run(evidence, observations, is_webgl_available)
    headings = [observation["heading"] for observation, _ in discoveries]
    return counts, headings


def run_status(evidence):
    if evidence["summary"]["states_discovered"] is None:
        return "failed"
    if evidence["summary"]["stop_reason"] in {"agent_error", "execution_error"}:
        return "failed"
    return "completed"


def row_from_evidence(job, evidence, counts, headings):
    summary = evidence["summary"]
    agent_decisions = evidence.get("agent_decisions", [])
    return {
        "run_id": run_name(job),
        "strategy": job["strategy"],
        "budget": job["budget"],
        "seed": job["seed"] if job["strategy"] == "random" else "",
        "repetition": job["repetition"] or "",
        "status": run_status(evidence),
        "stop_reason": summary["stop_reason"],
        "states_discovered": summary["states_discovered"],
        "expansions_attempted": summary["expansions_attempted"],
        "executed_transitions": summary["transitions_attempted"],
        "candidate_transitions_discovered": summary["candidate_transitions_discovered"],
        "raw_replay_api_events": sum(len(item["events"]) for item in evidence.get("raw_replay_observations", [])),
        "unique_newly_attributed_api_observations": summary["api_events"],
        "api_observation_states": sum(bool(state["events"]) for state in evidence["states"]),
        "ground_truth_targets": sum(count for count in counts.values() if count is not None),
        "synthetic_targets": counts["synthetic_fingerprinting_test"],
        "benign_targets": counts["benign_graphics"],
        "hardware_targets": counts["hardware_query_test"],
        "target_headings": json.dumps(headings),
        "first_api_observation_expansion": summary["first_event_expansion"],
        "time_to_first_api_seconds": summary["time_to_first_event_seconds"],
        "elapsed_seconds": summary["elapsed_seconds"],
        "non_new_state_expansions": None if summary["expansions_attempted"] is None else summary["expansions_attempted"] - summary["states_expanded"],
        "successful_llm_calls": len(agent_decisions),
        "failed_llm_calls": evidence.get("agent_summary", {}).get("failed_calls", 0),
        "llm_request_latency_seconds": sum(decision["request_latency_seconds"] for decision in agent_decisions),
        "errors": json.dumps(evidence["errors"] + [{"error": error} for error in evidence.get("agent_errors", [])])
    }


def numeric_summary(rows, key):
    values = [row[key] for row in rows if isinstance(row[key], (int, float))]
    if not values:
        return {"mean": None, "minimum": None, "maximum": None}
    return {"mean": sum(values) / len(values), "minimum": min(values), "maximum": max(values)}


def summarize(rows, configuration):
    budgets = {}

    for budget in BUDGETS:
        budget_rows = [row for row in rows if row["budget"] == budget]
        strategies = {}

        for strategy in ["bfs", "random", "novelty", "fp_guided", "agent"]:
            strategy_rows = [row for row in budget_rows if row["strategy"] == strategy]
            strategies[strategy] = {
                "runs": len(strategy_rows),
                "completed_runs": sum(row["status"] == "completed" for row in strategy_rows),
                "failed_runs": sum(row["status"] == "failed" for row in strategy_rows),
                "states_discovered": numeric_summary(strategy_rows, "states_discovered"),
                "ground_truth_targets": numeric_summary(strategy_rows, "ground_truth_targets"),
                "synthetic_targets": numeric_summary(strategy_rows, "synthetic_targets"),
                "benign_targets": numeric_summary(strategy_rows, "benign_targets"),
                "hardware_targets": numeric_summary(strategy_rows, "hardware_targets"),
                "executed_transitions": numeric_summary(strategy_rows, "executed_transitions"),
                "elapsed_seconds": numeric_summary(strategy_rows, "elapsed_seconds"),
                "llm_request_latency_seconds": numeric_summary(strategy_rows, "llm_request_latency_seconds")
            }

        budgets[str(budget)] = strategies

    return {
        "benchmark_url": URL,
        "model": configuration["model"],
        "endpoint": configuration["base_url"],
        "timeout_seconds": configuration["timeout"],
        "runs_attempted": len(rows),
        "completed_runs": sum(row["status"] == "completed" for row in rows),
        "failed_runs": sum(row["status"] == "failed" for row in rows),
        "budgets": budgets
    }


def write_csv(rows):
    path = OUTPUT_DIRECTORY / "runs.csv"
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    return path


def write_table(summary):
    lines = ["Budget Strategy Runs States Targets Synthetic Benign Hardware Clicks Elapsed LLM time"]

    def value(metrics, key):
        result = metrics[key]["mean"]
        return "-" if result is None else f"{result:.2f}"

    for budget in BUDGETS:
        for strategy, metrics in summary["budgets"][str(budget)].items():
            lines.append(
                f"{budget} {strategy} {metrics['completed_runs']}/{metrics['runs']} "
                f"{value(metrics, 'states_discovered')} {value(metrics, 'ground_truth_targets')} "
                f"{value(metrics, 'synthetic_targets')} {value(metrics, 'benign_targets')} "
                f"{value(metrics, 'hardware_targets')} {value(metrics, 'executed_transitions')} "
                f"{value(metrics, 'elapsed_seconds')} {value(metrics, 'llm_request_latency_seconds')}"
            )

    path = OUTPUT_DIRECTORY / "summary.txt"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def verify(rows, output_paths):
    if len(rows) != 18 or len(output_paths) != 18:
        raise SystemExit("Experiment did not attempt exactly 18 runs")
    if len({path.name for path in output_paths}) != 18:
        raise SystemExit("Individual run filenames are not unique")
    for row in rows:
        if row["expansions_attempted"] is not None and row["expansions_attempted"] > row["budget"]:
            raise SystemExit("A run exceeded its expansion budget")
    with (OUTPUT_DIRECTORY / "runs.csv").open(newline="", encoding="utf-8") as file:
        if len(list(csv.DictReader(file))) != len(rows):
            raise SystemExit("CSV rows do not match individual runs")


def main():
    if OUTPUT_DIRECTORY.exists() and any(OUTPUT_DIRECTORY.iterdir()):
        raise SystemExit("Agent baseline output directory already contains evidence")

    try:
        configuration = load_configuration()
        verify_model(configuration)
    except RuntimeError as error:
        raise SystemExit(str(error)) from error

    OUTPUT_DIRECTORY.mkdir(parents=True, exist_ok=True)
    jobs = job_plan()
    evidences = []
    output_paths = []

    for job in jobs:
        evidence, output = run_job(job)
        evidences.append((job, evidence))
        output_paths.append(output)

    ground_truth = json.loads((ROOT / "fixtures" / "feedback_benchmark_ground_truth.json").read_text(encoding="utf-8"))
    observations = ground_truth["api_observations"]
    export_path = next(item["expected_trigger_path"] for item in observations if item["intended_behavior_category"] == "hardware_query_test")
    is_webgl_available = webgl_available(export_path)
    rows = []

    for job, evidence in evidences:
        counts, headings = target_discoveries(evidence, observations, is_webgl_available)
        rows.append(row_from_evidence(job, evidence, counts, headings))

    csv_path = write_csv(rows)
    summary = summarize(rows, configuration)
    summary["webgl_available"] = is_webgl_available
    summary_path = OUTPUT_DIRECTORY / "summary.json"
    summary_path.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    table_path = write_table(summary)
    verify(rows, output_paths)

    print("pCrawler - Agent Baseline Pilot")
    print(f"Runs: {summary['completed_runs']} completed, {summary['failed_runs']} failed")
    print(f"Model: {configuration['model']}")
    print(f"Evidence: {OUTPUT_DIRECTORY}")
    print(f"CSV: {csv_path}")
    print(f"Table: {table_path}")


if __name__ == "__main__":
    main()
