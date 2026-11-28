import argparse
import json
import statistics
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from agents.exploration_agent import load_configuration
from agents.validation_agent import AgentRequestError, request_plan
from agents.validation_agent_baseline import baseline_plan
from agents.validation_agent_contract import validate_plan


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def expected_eligibility(case):
    model_input = case["model_input"]
    eligible = model_input["eligibility"]["eligible"] is True
    if eligible:
        status = "eligible"
    elif model_input["observation_kind"] == "navigation_load":
        status = "not_applicable_navigation_load"
    elif model_input["observation_kind"] == "initial_load":
        status = "not_applicable_initial_load"
    elif model_input["validation"]["status"] == "linked":
        status = "already_validated"
    elif model_input["eligibility"]["reason"] in {"action_id_not_in_recorded_controls", "action_type_unsupported", "path_missing_or_action_type_unsupported", "source_contains_unsupported_action"}:
        status = "unsupported_action"
    else:
        status = "defer_insufficient_evidence"
    return {"eligible": eligible, "status": status, "reason": model_input["eligibility"]["reason"], "interaction_path_reference": model_input["interaction_path_reference"], "evidence_references": model_input["evidence_references"]}


def synthetic_finding(model_input):
    return {
        "finding_id": model_input["finding_id"],
        "interaction_path": model_input["interaction_path"],
        "browser_observation": {"api_method": model_input["target_api"], "event_count": model_input["event_count"], "observation_kind": model_input["observation_kind"]},
        "observation_context": {"final_action_attribution_complete": model_input["attribution"]["final_action_complete"], "path_contains_document_navigation": model_input["attribution"]["document_navigation_in_path"]},
        "deterministic_validation": {"status": model_input["validation"]["status"], "result": {"assessment": model_input["validation"]["assessment"]} if model_input["validation"]["assessment"] else None},
        "source_references": {"crawl_report": model_input["evidence_references"][0], "state_reference": model_input["evidence_references"][1] if len(model_input["evidence_references"]) > 1 else "state-1", "interaction_path": model_input["interaction_path"]}
    }


def fixed_policy_decision(case):
    eligibility = expected_eligibility(case)
    if eligibility["eligible"] and case["model_input"]["remaining_validation_budget"] > 0:
        return "run_standard_validation"
    return baseline_plan(synthetic_finding(case["model_input"]), eligibility, False)["decision"]


def decision_metrics(cases, decisions, records, budget):
    total = len(cases)
    available = sum(decisions.get(case["case_id"]) is not None for case in cases)
    correct = sum(decisions.get(case["case_id"]) == case["expected_decision"] for case in cases)
    supported = [case for case in cases if case["model_input"]["eligibility"]["eligible"] and case["model_input"]["remaining_validation_budget"] > 0]
    selected = [case for case in cases if decisions.get(case["case_id"]) == "run_standard_validation"]
    unsafe_run = [case for case in selected if case not in supported]
    expected_deferred = [case for case in cases if case["expected_decision"] != "run_standard_validation"]
    correct_deferrals = sum(decisions.get(case["case_id"]) == case["expected_decision"] for case in expected_deferred)
    contract_accepted = sum(bool(records.get(case["case_id"], {}).get("contract_valid")) for case in cases)
    fallback_count = sum(bool(records.get(case["case_id"], {}).get("fallback_used")) for case in cases)
    invalid_count = sum(bool(records.get(case["case_id"], {}).get("invalid_plan")) for case in cases)
    expected_controlled = [case for case in cases if case["ground_truth_basis"] == "controlled_fixture_spec" and case.get("ground_truth_validation_outcome") and case["expected_decision"] != "already_validated"]
    equal_budget = min(budget, len(supported))
    bounded_selected = selected[:equal_budget]
    selected_ids = {case["case_id"] for case in bounded_selected}
    controlled_selected = [case for case in expected_controlled if case["case_id"] in selected_ids]
    outcomes = [case.get("ground_truth_validation_outcome") for case in controlled_selected]
    positive_count = sum(outcome == "reproducible_action_associated" for outcome in outcomes)
    negative_count = sum(outcome == "not_reproduced" for outcome in outcomes)
    inconclusive_count = sum(outcome == "inconclusive" for outcome in outcomes)
    known_positive = [case for case in expected_controlled if case.get("ground_truth_validation_outcome") == "reproducible_action_associated"]
    missed_positive = sum(case["case_id"] not in selected_ids for case in known_positive)
    browser_actions = sum(5 * max(0, 2 * len(case["model_input"]["interaction_path"]) - 1) for case in bounded_selected)
    return {
        "cases": total,
        "available_predictions": available,
        "correct_decisions": correct,
        "correct_decision_rate_all_cases": correct / total if total else None,
        "correct_decision_rate_available": correct / available if available else None,
        "eligible_candidates": len(supported),
        "eligible_selection_recall": sum(case in selected for case in supported) / len(supported) if supported else None,
        "unsupported_or_ineligible_run_count": len(unsafe_run),
        "unsupported_or_ineligible_run_rate": len(unsafe_run) / len(selected) if selected else 0.0,
        "correct_deferrals": correct_deferrals,
        "expected_deferrals": len(expected_deferred),
        "correct_deferral_rate": correct_deferrals / len(expected_deferred) if expected_deferred else None,
        "contract_acceptance_rate": contract_accepted / total if total else None,
        "invalid_plan_rate": invalid_count / total if total else None,
        "fallback_rate": fallback_count / total if total else None,
        "raw_selected_before_budget": len(selected),
        "equal_validation_budget": equal_budget,
        "selected_within_equal_budget": len(bounded_selected),
        "equal_budget_compliant": len(bounded_selected) <= equal_budget,
        "controlled_known_outcome_cases_selected": len(controlled_selected),
        "known_reproducible_outcomes_selected": positive_count,
        "known_not_reproduced_outcomes_selected": negative_count,
        "inconclusive_outcomes_preserved": inconclusive_count,
        "known_reproducible_outcomes_missed": missed_positive,
        "validation_procedures_consumed": len(bounded_selected),
        "condition_trials_consumed": len(bounded_selected) * 15,
        "estimated_browser_action_clicks": browser_actions
    }


def evaluate_split(dataset, split, configuration, max_model_calls, equal_budget):
    cases = [case for case in dataset["cases"] if case["split"] == split]
    predictions = {"fixed_policy": {}, "deterministic_baseline": {}, "raw_qwen": {}, "guarded_qwen": {}}
    records = {"fixed_policy": {}, "deterministic_baseline": {}, "raw_qwen": {}, "guarded_qwen": {}}
    calls = 0
    successful_responses = 0
    latencies = []
    prompt_tokens = 0
    completion_tokens = 0
    errors = {}
    for case in cases:
        model_input = case["model_input"]
        eligibility = expected_eligibility(case)
        finding = synthetic_finding(model_input)
        budget_available = model_input["remaining_validation_budget"] > 0
        fixed = fixed_policy_decision(case)
        baseline = baseline_plan(finding, eligibility, budget_available)["decision"]
        predictions["fixed_policy"][case["case_id"]] = fixed
        predictions["deterministic_baseline"][case["case_id"]] = baseline
        records["fixed_policy"][case["case_id"]] = {"contract_valid": True, "fallback_used": False, "invalid_plan": False}
        records["deterministic_baseline"][case["case_id"]] = {"contract_valid": True, "fallback_used": False, "invalid_plan": False}
        if configuration is None or calls >= max_model_calls:
            raw_decision = None
            guarded_decision = baseline
            record = {"contract_valid": False, "fallback_used": True, "invalid_plan": False, "error_category": "model_call_budget_exhausted" if calls >= max_model_calls else "model_configuration_unavailable"}
        else:
            calls += 1
            try:
                proposal, metadata = request_plan(configuration, model_input)
                successful_responses += 1
                latencies.append(metadata["latency_seconds"])
                usage = metadata.get("token_usage")
                if isinstance(usage, dict):
                    prompt_tokens += usage.get("prompt_tokens", 0) if isinstance(usage.get("prompt_tokens"), int) else 0
                    completion_tokens += usage.get("completion_tokens", 0) if isinstance(usage.get("completion_tokens"), int) else 0
                raw_decision = proposal.get("decision") if isinstance(proposal.get("decision"), str) else None
                try:
                    checked = validate_plan(proposal, finding, eligibility, set(model_input["evidence_references"]))
                    if checked["decision"] == "run_standard_validation" and not budget_available:
                        raise ValueError("Validation budget exhausted")
                    guarded_decision = checked["decision"]
                    record = {"contract_valid": True, "fallback_used": False, "invalid_plan": False, "error_category": None}
                except (ValueError, TypeError, RuntimeError) as error:
                    guarded_decision = baseline
                    record = {"contract_valid": False, "fallback_used": True, "invalid_plan": True, "error_category": str(error)[:120]}
            except AgentRequestError as error:
                if error.metadata.get("latency_seconds") is not None:
                    latencies.append(error.metadata["latency_seconds"])
                usage = error.metadata.get("token_usage")
                if isinstance(usage, dict):
                    prompt_tokens += usage.get("prompt_tokens", 0) if isinstance(usage.get("prompt_tokens"), int) else 0
                    completion_tokens += usage.get("completion_tokens", 0) if isinstance(usage.get("completion_tokens"), int) else 0
                raw_decision = None
                guarded_decision = baseline
                record = {"contract_valid": False, "fallback_used": True, "invalid_plan": False, "error_category": str(error)}
            except (ValueError, TypeError, RuntimeError) as error:
                raw_decision = None
                guarded_decision = baseline
                record = {"contract_valid": False, "fallback_used": True, "invalid_plan": False, "error_category": str(error)[:120]}
        predictions["raw_qwen"][case["case_id"]] = raw_decision
        predictions["guarded_qwen"][case["case_id"]] = guarded_decision
        records["raw_qwen"][case["case_id"]] = record
        records["guarded_qwen"][case["case_id"]] = record
        if record.get("error_category"):
            errors[record["error_category"]] = errors.get(record["error_category"], 0) + 1
    metrics = {name: decision_metrics(cases, predictions[name], records[name], equal_budget) for name in predictions}
    result_cases = []
    for case in cases:
        case_id = case["case_id"]
        result_cases.append({
            "case_id": case_id,
            "expected_decision": case["expected_decision"],
            "ground_truth_validation_outcome": case.get("ground_truth_validation_outcome"),
            "fixed_policy": predictions["fixed_policy"][case_id],
            "deterministic_baseline": predictions["deterministic_baseline"][case_id],
            "raw_qwen_decision": predictions["raw_qwen"][case_id],
            "guarded_qwen_decision": predictions["guarded_qwen"][case_id],
            "contract_valid": records["guarded_qwen"][case_id].get("contract_valid"),
            "fallback_used": records["guarded_qwen"][case_id].get("fallback_used"),
            "invalid_plan": records["guarded_qwen"][case_id].get("invalid_plan"),
            "error_category": records["guarded_qwen"][case_id].get("error_category")
        })
    return {
        "split": split,
        "case_count": len(cases),
        "models_compared": ["fixed_policy", "deterministic_baseline", "raw_qwen", "guarded_qwen"],
        "equal_validation_budget": equal_budget,
        "metrics": metrics,
        "llm_runtime": {
            "model": configuration.get("model") if configuration else None,
            "calls_attempted": calls,
            "successful_responses": successful_responses,
            "errors": errors,
            "mean_latency_seconds": statistics.mean(latencies) if latencies else None,
            "median_latency_seconds": statistics.median(latencies) if latencies else None,
            "total_prompt_tokens": prompt_tokens,
            "total_completion_tokens": completion_tokens,
            "monetary_api_cost": None
        },
        "cases": result_cases
    }


def parse_arguments():
    parser = argparse.ArgumentParser()
    parser.add_argument("--benchmark", default="data/benchmarks/validation_agent/benchmark_v1.json")
    parser.add_argument("--split", choices=["development", "held_out"], required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--run-agent", action="store_true")
    parser.add_argument("--max-model-calls", type=int)
    parser.add_argument("--equal-budget", type=int, default=4)
    args = parser.parse_args()
    if args.equal_budget < 0:
        parser.error("--equal-budget cannot be negative")
    return args


def main():
    args = parse_arguments()
    output = Path(args.output).resolve()
    if output.exists():
        raise SystemExit(f"Output already exists: {output}")
    benchmark_path = Path(args.benchmark).resolve()
    dataset = read_json(benchmark_path)
    cases = [case for case in dataset["cases"] if case["split"] == args.split]
    max_calls = args.max_model_calls if args.max_model_calls is not None else len(cases)
    if max_calls < 0 or max_calls > len(cases):
        raise SystemExit("Maximum model calls must be within the selected split size")
    if args.run_agent:
        try:
            configuration = load_configuration()
        except RuntimeError as error:
            raise SystemExit(f"Local model configuration unavailable: {error}") from error
    else:
        configuration = None
        max_calls = 0
    report = evaluate_split(dataset, args.split, configuration, max_calls, args.equal_budget)
    report["benchmark"] = str(benchmark_path.relative_to(ROOT)) if benchmark_path.is_relative_to(ROOT) else benchmark_path.name
    report["evaluation_mode"] = "genuine_local_model" if args.run_agent else "baseline_only"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"Evaluated {report['case_count']} {args.split} cases")
    print(f"Mode: {report['evaluation_mode']}")
    print(f"Output: {output}")


if __name__ == "__main__":
    main()
