import argparse
import csv
import json
import statistics
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
BENCHMARK = ROOT / "data/benchmarks/pcrawler_research"


def score_record(record, truth):
    artifact_path = ROOT / record["artifact"] if record.get("artifact") else None
    artifact_available = bool(artifact_path and artifact_path.is_file())
    artifact_parseable = False
    try:
        evidence = json.loads(artifact_path.read_text(encoding="utf-8")) if artifact_available else {}
        artifact_parseable = artifact_available
    except (OSError, json.JSONDecodeError):
        evidence = {}
    found = set()
    for item in evidence.get("unique_api_observations", []):
        path = tuple(item.get("path") or [])
        for event in item.get("events", []):
            found.add((event.get("api"), path, "initial_load" if not path else "action_associated"))
    for item in evidence.get("navigation_observations", []):
        path = tuple(item.get("action_prefix") or [])
        for event in item.get("events", []):
            found.add((event.get("api"), path, "navigation_load"))
    targets = truth.get("targets", [])
    expected = {(item["api"], tuple(item["path"]), item["context"]) for item in targets}
    matched = expected & found
    validation_seconds = sum(item.get("wall_seconds", 0) for item in record.get("validation_results", []) if isinstance(item.get("wall_seconds"), (int, float)))
    validation_actions = sum(item.get("browser_actions_reserved", 0) for item in record.get("validation_results", []) if isinstance(item.get("browser_actions_reserved"), int))
    total_wall = record.get("wall_seconds", 0) if record.get("wall_seconds_includes_validation") else (record.get("wall_seconds", 0) or 0) + validation_seconds
    return {
        **record,
        "artifact_available": artifact_available,
        "artifact_parseable": artifact_parseable,
        "scoring_status": record.get("status") if artifact_parseable or not record.get("artifact") else "missing_artifact" if not artifact_available else "malformed_artifact",
        "total_wall_seconds": total_wall,
        "browser_actions_including_validation": (record.get("browser_transitions") or 0) + validation_actions,
        "expected_targets": len(expected), "matched_targets": len(matched),
        "target_recall": len(matched) / len(expected) if expected else None,
        "missed_targets": [{"api": api, "path": list(path), "context": context} for api, path, context in sorted(expected - found)],
        "unexpected_observed_api_paths": [{"api": api, "path": list(path), "context": context} for api, path, context in sorted(found - expected)],
        "distinct_api_paths_observed": len(found), "duplicate_api_events": max(0, int(record.get("api_events") or 0) - len(found))
    }


def score_directory(directory):
    manifest = json.loads((directory / "run_manifest.json").read_text(encoding="utf-8"))
    ground_truth = json.loads((BENCHMARK / "ground_truth.json").read_text(encoding="utf-8"))
    scored = []
    for record in manifest.get("records", []):
        truth = ground_truth.get(record["split"], {}).get(record["scenario_id"], {})
        scored.append(score_record(record, truth))
    groups = {}
    for strategy in manifest.get("strategies", []):
        runs = [item for item in scored if item.get("strategy") == strategy]
        by_scenario = {}
        for item in runs:
            by_scenario.setdefault(item["scenario_id"], []).append(item)
        scenario_recalls = {scenario: sum(item.get("matched_targets", 0) for item in items) / sum(item.get("expected_targets", 0) for item in items) if sum(item.get("expected_targets", 0) for item in items) else None for scenario, items in by_scenario.items()}
        scenario_values = [value for value in scenario_recalls.values() if value is not None]
        replicated_values = [item["target_recall"] for item in runs if item.get("target_recall") is not None]
        latencies = [latency for item in runs for latency in item.get("llm_latencies", []) if isinstance(latency, (int, float))]
        prompt_tokens = sum((item.get("llm_tokens") or {}).get("prompt", 0) for item in runs)
        completion_tokens = sum((item.get("llm_tokens") or {}).get("completion", 0) for item in runs)
        groups[strategy] = {
            "runs": len(runs), "completed": sum(item.get("scoring_status", item.get("status")) == "completed" for item in runs),
            "failed_or_incomplete": sum(item.get("scoring_status", item.get("status")) != "completed" for item in runs),
            "target_hits": sum(item.get("matched_targets", 0) for item in runs), "target_opportunities": sum(item.get("expected_targets", 0) for item in runs),
            "target_recall": sum(item.get("matched_targets", 0) for item in runs) / sum(item.get("expected_targets", 0) for item in runs) if sum(item.get("expected_targets", 0) for item in runs) else None,
            "scenario_recall_mean": statistics.mean(scenario_values) if scenario_values else None,
            "scenario_recall_stdev": statistics.stdev(scenario_values) if len(scenario_values) > 1 else 0 if scenario_values else None,
            "scenario_recall": scenario_recalls,
            "replicated_run_recall_stdev": statistics.stdev(replicated_values) if len(replicated_values) > 1 and len(by_scenario) == 1 else None,
            "mean_wall_seconds": statistics.mean([item["total_wall_seconds"] for item in runs if isinstance(item.get("total_wall_seconds"), (int, float))]) if any(isinstance(item.get("total_wall_seconds"), (int, float)) for item in runs) else None,
            "browser_transitions": sum(item.get("browser_transitions") or 0 for item in runs), "expansions": sum(item.get("expansions") or 0 for item in runs),
            "browser_actions_including_validation": sum(item.get("browser_actions_including_validation", 0) for item in runs),
            "validation_experiments": sum(len(item.get("validation_results", [])) for item in runs),
            "reproducible_action_associations": sum(result.get("assessment") == "reproducible_action_associated" for item in runs for result in item.get("validation_results", [])),
            "inconclusive_or_incomplete_validations": sum(result.get("status") != "completed" or result.get("assessment") not in {"reproducible_action_associated", "not_reproducible"} for item in runs for result in item.get("validation_results", [])),
            "validation_trials_completed": sum(result.get("completed_trials") or 0 for item in runs for result in item.get("validation_results", [])),
            "llm_calls": sum(item.get("llm_calls") or 0 for item in runs), "llm_successful_calls": sum(item.get("llm_successful_calls") or 0 for item in runs), "llm_failed_calls": sum(item.get("llm_failed_calls") or 0 for item in runs),
            "llm_mean_latency_seconds": statistics.mean(latencies) if latencies else None, "llm_total_latency_seconds": sum(latencies), "llm_prompt_tokens": prompt_tokens, "llm_completion_tokens": completion_tokens,
            "feedback_priority_changes": sum(item.get("feedback_priority_changes", 0) for item in runs),
            "matched_targets_per_second": sum(item.get("matched_targets", 0) for item in runs) / sum(item.get("total_wall_seconds", 0) for item in runs) if sum(item.get("total_wall_seconds", 0) for item in runs) > 0 else None
        }
    return {"evaluation_version": manifest["evaluation_version"], "run_id": manifest["run_id"], "benchmark_version": manifest["benchmark_version"], "scored_records": scored, "per_strategy": groups, "limitations": ["Fixture behavior is constructed ground truth, not evidence of real-site purpose.", "Unvalidated observations are discovery evidence only."]}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("run_directory")
    args = parser.parse_args()
    directory = (ROOT / args.run_directory).resolve()
    directory.relative_to(ROOT)
    result = score_directory(directory)
    out = directory / "scored_results.json"
    with out.open("x", encoding="utf-8") as stream:
        stream.write(json.dumps(result, indent=2) + "\n")
    with (directory / "strategy_summary.csv").open("x", newline="", encoding="utf-8") as stream:
        rows = list(result["per_strategy"].items())
        writer = csv.DictWriter(stream, fieldnames=["strategy"] + (list(rows[0][1]) if rows else []))
        writer.writeheader()
        for strategy, metrics in rows:
            writer.writerow({"strategy": strategy, **metrics})
    print(json.dumps(result["per_strategy"], indent=2))


if __name__ == "__main__":
    main()
