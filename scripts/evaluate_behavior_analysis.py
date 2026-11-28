import argparse
import hashlib
import json
from pathlib import Path
import statistics
import sys
import time


LABELS = ["likely_benign", "potentially_fingerprinting_related", "insufficient_evidence"]
PREDICTION_COLUMNS = LABELS + ["unavailable"]


def score_cases(cases, predictions):
    confusion = {actual: {predicted: 0 for predicted in PREDICTION_COLUMNS} for actual in LABELS}
    for case in cases:
        actual = case["ground_truth"]["label"]
        predicted = predictions.get(case["case_id"])
        if predicted not in LABELS:
            predicted = "unavailable"
        confusion[actual][predicted] += 1
    metrics = {}
    f1_values = []
    for label in LABELS:
        tp = confusion[label][label]
        fp = sum(confusion[actual][label] for actual in LABELS if actual != label)
        fn = sum(confusion[label][predicted] for predicted in PREDICTION_COLUMNS if predicted != label)
        precision = tp / (tp + fp) if tp + fp else 0.0
        recall = tp / (tp + fn) if tp + fn else 0.0
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
        metrics[label] = {"precision": precision, "recall": recall, "f1": f1, "support": sum(confusion[label].values())}
        f1_values.append(f1)
    total = sum(sum(row.values()) for row in confusion.values())
    accuracy = sum(confusion[label][label] for label in LABELS) / total if total else None
    available = sum(sum(confusion[label][predicted] for predicted in LABELS) for label in LABELS)
    return {"accuracy": accuracy, "macro_f1": statistics.mean(f1_values) if f1_values else None, "per_class": metrics, "confusion_matrix": confusion, "total": total, "available_predictions": available, "unavailable_predictions": total - available}


def evaluate(benchmark, predictions):
    cases = benchmark["cases"]
    reports = {}
    for name in ["baseline", "raw_qwen", "guarded_qwen"]:
        mapping = predictions.get(name, {})
        reports[name] = score_cases(cases, mapping)
    ground_truth = {case["case_id"]: case["ground_truth"]["label"] for case in cases}
    abstention = {}
    for name in reports:
        mapping = predictions.get(name, {})
        abstained = sum(mapping.get(case_id) == "insufficient_evidence" for case_id in ground_truth)
        supported_ids = {case["case_id"] for case in cases if case["ground_truth"]["label"] != "insufficient_evidence"}
        insufficient_ids = set(ground_truth) - supported_ids
        accepted_substantive = [case_id for case_id in ground_truth if mapping.get(case_id) in LABELS[:2]]
        abstention[name] = {
            "correct_abstentions_on_insufficient": sum(mapping.get(case_id) == "insufficient_evidence" for case_id in insufficient_ids),
            "incorrect_abstentions_on_supported": sum(mapping.get(case_id) == "insufficient_evidence" for case_id in supported_ids),
            "unsupported_substantive_on_insufficient": sum(mapping.get(case_id) in LABELS[:2] for case_id in insufficient_ids),
            "substantive_coverage_on_supported": sum(mapping.get(case_id) in LABELS[:2] for case_id in supported_ids) / len(supported_ids) if supported_ids else None,
            "accuracy_among_accepted_substantive": sum(mapping.get(case_id) == ground_truth[case_id] for case_id in accepted_substantive) / len(accepted_substantive) if accepted_substantive else None,
            "abstentions_total": abstained
        }
    return {"dataset_version": benchmark.get("dataset_version"), "case_count": len(cases), "models": reports, "abstention": abstention}


def baseline_predictions(cases):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from agents.behavior_analysis_baseline import annotate
    return {case["case_id"]: annotate(case["input_finding"])[0]["classification"] for case in cases}


def run_model(cases):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from agents.behavior_analysis_agent import analyze_finding
    from agents.exploration_agent import load_configuration
    configuration = load_configuration()
    raw = {}
    guarded = {}
    executions = []
    started = time.perf_counter()
    for case in cases:
        result = analyze_finding(configuration, case["input_finding"])
        proposal = result["proposed_classification"]
        if proposal in LABELS:
            raw[case["case_id"]] = proposal
        guarded[case["case_id"]] = result["accepted_classification"]
        executions.append({"case_id": case["case_id"], "proposed_classification": proposal, "proposed_evidence_fields": result["proposed_evidence_fields"], "proposed_source_references": result["proposed_source_references"], "accepted_classification": result["accepted_classification"], "accepted_annotation": result["annotation"], "execution": result["execution"]})
    latencies = [item["execution"]["latency_seconds"] for item in executions if isinstance(item["execution"].get("latency_seconds"), (int, float))]
    tokens = [item["execution"]["token_usage"] for item in executions if isinstance(item["execution"].get("token_usage"), dict)]
    usage_keys = {key for value in tokens for key, amount in value.items() if isinstance(amount, (int, float)) and not isinstance(amount, bool)}
    usage = {key: sum(value.get(key, 0) for value in tokens if isinstance(value.get(key, 0), (int, float)) and not isinstance(value.get(key, 0), bool)) for key in usage_keys}
    metadata = {
        "model": configuration["model"],
        "endpoint_type": "local_openai_compatible",
        "prompt_version": "behavior-analysis-v1",
        "temperature": 0.1,
        "timeout_seconds": configuration["timeout"],
        "attempted_calls": len(executions),
        "successful_http_responses": sum(item["execution"]["request_success"] for item in executions),
        "parsing_success": sum(item["execution"]["parsing_success"] for item in executions),
        "contract_valid": sum(item["execution"]["contract_valid"] for item in executions),
        "guard_accepted": sum(item["execution"]["sufficiency_accepted"] for item in executions),
        "fallback_count": sum(item["execution"]["fallback_used"] for item in executions),
        "error_categories": {category: sum(item["execution"]["error_category"] == category for item in executions) for category in sorted({item["execution"]["error_category"] for item in executions if item["execution"]["error_category"]})},
        "total_latency_seconds": sum(latencies),
        "mean_latency_seconds": statistics.mean(latencies) if latencies else None,
        "median_latency_seconds": statistics.median(latencies) if latencies else None,
        "total_evaluation_seconds": time.perf_counter() - started,
        "token_usage": usage or None
    }
    return {"baseline": baseline_predictions(cases), "raw_qwen": raw, "guarded_qwen": guarded}, {"model_metadata": metadata, "case_results": executions}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--benchmark", required=True)
    parser.add_argument("--predictions")
    parser.add_argument("--output", required=True)
    parser.add_argument("--run-agent", action="store_true")
    parser.add_argument("--split", choices=["development", "held_out"])
    args = parser.parse_args()
    benchmark = json.loads(Path(args.benchmark).read_text(encoding="utf-8"))
    cases = [case for case in benchmark["cases"] if not args.split or case["split"] == args.split]
    selected_benchmark = {**benchmark, "cases": cases}
    execution_evidence = None
    if args.run_agent:
        predictions, execution_evidence = run_model(cases)
    elif args.predictions:
        predictions = json.loads(Path(args.predictions).read_text(encoding="utf-8"))
    else:
        raise SystemExit("Provide --predictions or use --run-agent")
    report = evaluate(selected_benchmark, predictions)
    report["evaluation_split"] = args.split or "all"
    report["benchmark_sha256"] = hashlib.sha256(Path(args.benchmark).read_bytes()).hexdigest()
    report["model_evaluated"] = bool(args.run_agent)
    if execution_evidence:
        report.update(execution_evidence)
    destination = Path(args.output)
    if destination.exists():
        raise SystemExit("Output exists; choose a new path")
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"Evaluated {report['case_count']} cases")
    print(f"Report: {destination}")


if __name__ == "__main__":
    main()
