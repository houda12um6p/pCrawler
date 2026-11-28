import argparse
import csv
import json
import statistics
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default="data/raw/research_evaluation")
    args = parser.parse_args()
    root = (ROOT / args.root).resolve()
    root.relative_to(ROOT)
    runs = []
    for manifest_path in sorted(root.glob("*/run_manifest.json")):
        score_path = manifest_path.parent / "scored_results.json"
        if not score_path.is_file():
            continue
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        scored = json.loads(score_path.read_text(encoding="utf-8"))
        runs.append({"run_id": manifest["run_id"], "manifest": str(manifest_path.relative_to(ROOT)), "scored_results": str(score_path.relative_to(ROOT)), "completed_runs": manifest.get("runs_completed", 0), "failed_or_incomplete_runs": manifest.get("runs_failed_or_incomplete", 0), "per_strategy": scored["per_strategy"], "limitations": scored.get("limitations", [])})
    strategies = sorted({name for run in runs for name in run["per_strategy"]})
    summary = {}
    for name in strategies:
        rows = [run["per_strategy"][name] for run in runs if name in run["per_strategy"]]
        recalls = [row["target_recall"] for row in rows if isinstance(row.get("target_recall"), (int, float))]
        summary[name] = {
            "evaluated_run_groups": len(rows), "runs": sum(row.get("runs", 0) for row in rows),
            "failed_or_incomplete_runs": sum(row.get("failed_or_incomplete", 0) for row in rows),
            "target_hits": sum(row.get("target_hits", 0) for row in rows), "target_opportunities": sum(row.get("target_opportunities", 0) for row in rows),
            "pooled_target_recall": sum(row.get("target_hits", 0) for row in rows) / sum(row.get("target_opportunities", 0) for row in rows) if sum(row.get("target_opportunities", 0) for row in rows) else None,
            "run_group_recall_mean": statistics.mean(recalls) if recalls else None,
            "run_group_recall_stdev": statistics.stdev(recalls) if len(recalls) > 1 else 0 if recalls else None,
            "browser_transitions": sum(row.get("browser_transitions", 0) for row in rows), "expansions": sum(row.get("expansions", 0) for row in rows),
            "browser_actions_including_validation": sum(row.get("browser_actions_including_validation", 0) for row in rows),
            "validation_experiments": sum(row.get("validation_experiments", 0) for row in rows),
            "reproducible_action_associations": sum(row.get("reproducible_action_associations", 0) for row in rows),
            "inconclusive_or_incomplete_validations": sum(row.get("inconclusive_or_incomplete_validations", 0) for row in rows),
            "validation_trials_completed": sum(row.get("validation_trials_completed", 0) for row in rows),
            "llm_calls": sum(row.get("llm_calls", 0) for row in rows),
            "llm_successful_calls": sum(row.get("llm_successful_calls", 0) for row in rows),
            "llm_failed_calls": sum(row.get("llm_failed_calls", 0) for row in rows),
            "llm_total_latency_seconds": sum(row.get("llm_total_latency_seconds", 0) for row in rows),
            "llm_prompt_tokens": sum(row.get("llm_prompt_tokens", 0) for row in rows),
            "llm_completion_tokens": sum(row.get("llm_completion_tokens", 0) for row in rows),
            "feedback_priority_changes": sum(row.get("feedback_priority_changes", 0) for row in rows),
            "mean_wall_seconds_across_groups": statistics.mean([row["mean_wall_seconds"] for row in rows if isinstance(row.get("mean_wall_seconds"), (int, float))]) if any(isinstance(row.get("mean_wall_seconds"), (int, float)) for row in rows) else None
        }
    output = {"aggregate_version": "1.0", "created_at_utc": datetime.now(timezone.utc).isoformat(), "benchmark_version": "1.0", "run_groups": runs, "per_strategy": summary, "limitations": ["Only scored Phase 29 run directories are included.", "Do not pool dissimilar fixture budgets as a causal strategy comparison.", "Constructed fixture labels do not establish real-site intent."]}
    ablations = list((ROOT / "data/raw/orchestrator").glob("ablation_*/summary.json")) + list((ROOT / "data/raw/orchestrator").glob("ablation_*/ablation_summary.json"))
    ablations.sort(key=lambda path: path.stat().st_mtime, reverse=True)
    if ablations:
        output["latest_orchestrator_ablation"] = {"summary": str(ablations[0].relative_to(ROOT)), "data": json.loads(ablations[0].read_text(encoding="utf-8"))}
    pipeline_runs = []
    for report_path in sorted((ROOT / "data/raw/research_evaluation").glob("*/pipeline_report.json")):
        report = json.loads(report_path.read_text(encoding="utf-8"))
        pipeline_runs.append({"report": str(report_path.relative_to(ROOT)), "status": report.get("status"), "elapsed_seconds": report.get("elapsed_seconds"), "configuration": report.get("configuration"), "findings": len(report.get("findings", [])), "exploration_summary": report.get("exploration_summary"), "model_usage": report.get("model_usage"), "global_usage": report.get("global_usage"), "errors": report.get("errors", [])})
    output["pipeline_runs"] = pipeline_runs
    target = root / f"aggregate_{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}.json"
    with target.open("x", encoding="utf-8") as stream:
        stream.write(json.dumps(output, indent=2) + "\n")
    csv_path = target.with_suffix(".csv")
    with csv_path.open("x", newline="", encoding="utf-8") as stream:
        fields = ["strategy"] + list(next(iter(summary.values())).keys()) if summary else ["strategy"]
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        for strategy, metrics in summary.items():
            writer.writerow({"strategy": strategy, **metrics})
    print(target.relative_to(ROOT))


if __name__ == "__main__":
    main()
