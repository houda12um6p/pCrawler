import json
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.compare_agent_baselines import BUDGETS, MAX_DEPTH, MAX_STATES, command_for_job, job_plan, row_from_evidence, summarize


def main():
    jobs = job_plan()

    if len(jobs) != 18 or {job["budget"] for job in jobs} != set(BUDGETS):
        raise SystemExit("Experiment plan is incomplete")
    if any(job["budget"] not in BUDGETS for job in jobs):
        raise SystemExit("Experiment plan contains an invalid budget")

    for job in jobs:
        command = command_for_job(job, Path("result.json"))
        if command[0] != sys.executable or "scripts/crawl_journey.py" not in command:
            raise SystemExit("Comparison does not invoke the existing crawler")
        if command[command.index("--max-depth") + 1] != str(MAX_DEPTH) or command[command.index("--max-states") + 1] != str(MAX_STATES):
            raise SystemExit("Comparison limits are inconsistent")

    failure = {
        "strategy": "agent",
        "seed": 42,
        "states": [],
        "api_observations": [],
        "unique_api_observations": [],
        "raw_replay_observations": [],
        "agent_decisions": [],
        "agent_errors": ["LLM selected an unavailable candidate index"],
        "agent_summary": {"failed_calls": 1},
        "errors": [{"error": "LLM selected an unavailable candidate index"}],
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
            "stop_reason": "agent_error"
        }
    }
    job = {"strategy": "agent", "budget": 4, "seed": 42, "repetition": 1}
    counts = {
        "synthetic_fingerprinting_test": 0,
        "benign_graphics": 0,
        "hardware_query_test": 0
    }
    row = row_from_evidence(job, failure, counts, [])

    if row["status"] != "failed" or row["ground_truth_targets"] != 0 or row["raw_replay_api_events"] != 0:
        raise SystemExit("Failure metrics are incorrect")

    summary = summarize([row], {"model": "test", "base_url": "http://127.0.0.1", "timeout": 15.0})
    if summary["runs_attempted"] != 1 or summary["failed_runs"] != 1:
        raise SystemExit("Summary does not match individual metrics")

    print("Agent baseline comparison check")
    print("Runs planned: 18")
    print("Failure parsing: passed")


if __name__ == "__main__":
    main()
