import csv
import json
from collections import defaultdict
from pathlib import Path
from statistics import mean

EXPORT = Path(__file__).resolve().parents[1] / "data" / "evaluation"


def rows(name):
    with (EXPORT / name).open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def supplementary_evaluation():
    """Return derived records only. Raw paths and model response bodies stay private."""
    try:
        summary = json.loads((EXPORT / "numerical_results.json").read_text(encoding="utf-8"))
        resources = {
            (row["agent"], row["model"]): row
            for row in rows("model_resource_usage.csv") if row["status"] == "completed"
        }
        runs = []
        for row in rows("discovery_budget_runs.csv"):
            if row["status"] != "completed":
                continue
            runs.append({
                "route": row["route"], "strategy": row["strategy"], "seed": int(row["seed"]),
                "cap": int(row["effective_budget"]), "hits": int(row["matched_targets"]),
                "opportunities": int(row["expected_targets"]), "recall": float(row["target_recall"]),
                "seconds": float(row["elapsed_seconds"]), "actions": int(row["actual_browser_actions"]),
            })
        groups = defaultdict(list)
        for run in runs:
            groups[run["strategy"]].append(run)
        exploration = [{
            "strategy": name, "crawls": len(group),
            "hits": sum(run["hits"] for run in group),
            "opportunities": sum(run["opportunities"] for run in group),
            "mean_recall": mean(run["recall"] for run in group),
            "mean_seconds": mean(run["seconds"] for run in group),
            "mean_actions": mean(run["actions"] for run in group),
        } for name, group in groups.items()]
        if not runs or len(runs) != summary["D_measured_runs"] or not resources:
            return {"available": False}
        fields = ("agent", "model", "view", "cases", "accuracy", "macro_f1", "coverage",
                  "selective_accuracy", "accepted_proposals", "fallback_count",
                  "substantive_predictions", "selective_correct")
        models = []
        for row in summary["C"]:
            item = {field: row.get(field) for field in fields}
            latency = resources.get((row["agent"], row["model"]), {}).get("mean_request_latency_seconds")
            item["mean_seconds"] = float(latency) if latency else None
            models.append(item)
        return {
            "available": True, "model_requests": sum(int(row["requests"]) for row in resources.values()),
            "measured_crawls": len(runs), "exploration": exploration, "runs": runs, "models": models,
        }
    except (OSError, KeyError, TypeError, ValueError, csv.Error):
        return {"available": False}
