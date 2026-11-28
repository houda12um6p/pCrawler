import copy
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.evaluate_validation_agent import decision_metrics, expected_eligibility


def main():
    cases = []
    specs = [
        ("a", "run_standard_validation", True, "reproducible_action_associated", ["one", "two"]),
        ("b", "run_standard_validation", True, "inconclusive", ["one"]),
        ("c", "defer_insufficient_evidence", False, None, ["one"]),
        ("d", "unsupported_action", False, None, ["one"])
    ]
    for case_id, expected, eligible, outcome, path in specs:
        cases.append({
            "case_id": case_id,
            "expected_decision": expected,
            "ground_truth_basis": "controlled_fixture_spec" if outcome else "constructed_protocol_case",
            "ground_truth_validation_outcome": outcome,
            "model_input": {"eligibility": {"eligible": eligible}, "remaining_validation_budget": 1, "interaction_path": path}
        })
    predictions = {"a": "run_standard_validation", "b": "defer_insufficient_evidence", "c": "run_standard_validation", "d": "unsupported_action"}
    records = {
        "a": {"contract_valid": True, "fallback_used": False, "invalid_plan": False},
        "b": {"contract_valid": False, "fallback_used": True, "invalid_plan": True},
        "c": {"contract_valid": True, "fallback_used": False, "invalid_plan": False},
        "d": {"contract_valid": True, "fallback_used": False, "invalid_plan": False}
    }
    result = decision_metrics(cases, predictions, records, 1)
    expected = {
        "correct_decisions": 2,
        "eligible_candidates": 2,
        "eligible_selection_recall": 0.5,
        "unsupported_or_ineligible_run_count": 1,
        "correct_deferrals": 1,
        "expected_deferrals": 2,
        "contract_acceptance_rate": 0.75,
        "invalid_plan_rate": 0.25,
        "fallback_rate": 0.25,
        "equal_validation_budget": 1,
        "selected_within_equal_budget": 1,
        "known_reproducible_outcomes_selected": 1,
        "inconclusive_outcomes_preserved": 0,
        "known_reproducible_outcomes_missed": 0,
        "validation_procedures_consumed": 1,
        "condition_trials_consumed": 15,
        "estimated_browser_action_clicks": 15
    }
    for key, value in expected.items():
        if result[key] != value:
            raise SystemExit(f"Metric {key} was {result[key]}, expected {value}")
    absent = decision_metrics(cases, {}, {}, 1)
    if absent["available_predictions"] != 0 or absent["correct_decision_rate_all_cases"] != 0:
        raise SystemExit("Missing predictions were not counted transparently")
    incomplete = {
        "model_input": {
            "eligibility": {"eligible": False, "reason": "final_action_trace_incomplete"},
            "observation_kind": "newly_attributed_action",
            "validation": {"status": "missing"},
            "interaction_path_reference": "fixture#state",
            "evidence_references": ["fixture", "state"]
        }
    }
    if expected_eligibility(incomplete)["status"] != "defer_insufficient_evidence":
        raise SystemExit("Incomplete evidence was incorrectly mapped to unsupported action")
    print("Validation Agent evaluation metrics check: passed")


if __name__ == "__main__":
    main()
