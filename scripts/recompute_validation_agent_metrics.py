import argparse
import json
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.evaluate_validation_agent import decision_metrics, expected_eligibility, fixed_policy_decision, synthetic_finding
from agents.validation_agent_baseline import baseline_plan


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--benchmark", required=True)
    parser.add_argument("--input", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    input_path = Path(args.input).resolve()
    output_path = Path(args.output).resolve()
    if output_path.exists():
        raise SystemExit(f"Output already exists: {output_path}")
    report = json.loads(input_path.read_text(encoding="utf-8"))
    benchmark = json.loads(Path(args.benchmark).read_text(encoding="utf-8"))
    split = report["split"]
    case_lookup = {case["case_id"]: case for case in benchmark["cases"] if case["split"] == split}
    cases = [case_lookup[item["case_id"]] for item in report["cases"]]
    names = ["fixed_policy", "deterministic_baseline", "raw_qwen", "guarded_qwen"]
    predictions = {name: {} for name in names}
    records = {name: {} for name in names}
    for case, row in zip(cases, report["cases"]):
        case_id = case["case_id"]
        eligibility = expected_eligibility(case)
        budget_available = case["model_input"]["remaining_validation_budget"] > 0
        baseline = baseline_plan(synthetic_finding(case["model_input"]), eligibility, budget_available)["decision"]
        predictions["fixed_policy"][case_id] = fixed_policy_decision(case)
        predictions["deterministic_baseline"][case_id] = baseline
        predictions["raw_qwen"][case_id] = row.get("raw_qwen_decision")
        predictions["guarded_qwen"][case_id] = baseline if row.get("fallback_used") else row.get("guarded_qwen_decision")
        for name in ["fixed_policy", "deterministic_baseline"]:
            records[name][case_id] = {"contract_valid": True, "fallback_used": False, "invalid_plan": False}
        metadata = {"contract_valid": row.get("contract_valid", False), "fallback_used": row.get("fallback_used", False), "invalid_plan": row.get("invalid_plan", False)}
        records["raw_qwen"][case_id] = metadata
        records["guarded_qwen"][case_id] = metadata
    report["metrics"] = {name: decision_metrics(cases, predictions[name], records[name], report["equal_validation_budget"]) for name in names}
    for row in report["cases"]:
        case_id = row["case_id"]
        row["fixed_policy"] = predictions["fixed_policy"][case_id]
        row["deterministic_baseline"] = predictions["deterministic_baseline"][case_id]
        row["guarded_qwen_decision"] = predictions["guarded_qwen"][case_id]
    report["posthoc_metric_reanalysis"] = {
        "reason": "Incomplete-source reasons map to deferral, and already-validated findings are excluded from missed-new-outcome counts.",
        "additional_model_calls": 0,
        "raw_qwen_responses_changed": False,
        "benchmark_expected_decisions_changed": False
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"Recomputed saved {split} metrics without model calls")
    print(f"Output: {output_path}")


if __name__ == "__main__":
    main()
