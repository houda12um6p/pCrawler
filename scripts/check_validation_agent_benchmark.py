import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DATASET_PATH = ROOT / "data" / "benchmarks" / "validation_agent" / "benchmark_v1.json"
DECISIONS = {
    "run_standard_validation",
    "defer_insufficient_evidence",
    "unsupported_action",
    "not_applicable_navigation_load",
    "not_applicable_initial_load",
    "already_validated"
}


def assert_true(condition, message):
    if not condition:
        raise SystemExit(message)


def main():
    dataset = json.loads(DATASET_PATH.read_text(encoding="utf-8"))
    cases = dataset.get("cases")
    assert_true(dataset.get("benchmark_version") == "1.0", "Unsupported benchmark version")
    assert_true(isinstance(cases, list) and 24 <= len(cases) <= 30, "Benchmark size is outside the planned range")
    assert_true(dataset.get("case_count") == len(cases), "Case count metadata does not match")
    assert_true(len({case.get("case_id") for case in cases}) == len(cases), "Case IDs are not unique")
    assert_true(dataset.get("decision_options") == sorted(DECISIONS), "Decision options do not match the agent contract")
    splits = {split: [case for case in cases if case.get("split") == split] for split in ["development", "held_out"]}
    assert_true(len(splits["development"]) >= 6 and len(splits["held_out"]) >= 12, "Development or held-out split is too small")
    assert_true(dataset.get("development_case_count") == len(splits["development"]), "Development case count is incorrect")
    assert_true(dataset.get("held_out_case_count") == len(splits["held_out"]), "Held-out case count is incorrect")
    inputs_by_hash = {}
    allowed_kinds = {"initial_load", "newly_attributed_action", "navigation_load"}
    for case in cases:
        assert_true(case.get("expected_decision") in DECISIONS, f"Invalid expected decision in {case.get('case_id')}")
        assert_true(case.get("ground_truth_basis") in {"controlled_fixture_spec", "constructed_protocol_case"}, "Ground-truth basis is not explicit")
        assert_true(case.get("case_source") in {"controlled_fixture_spec", "constructed_protocol_scenario"}, "Case source is not explicit")
        model_input = case.get("model_input")
        assert_true(isinstance(model_input, dict), "Model input must be an object")
        for key in ["expected_decision", "ground_truth_rationale", "ground_truth_validation_outcome", "scenario_description", "case_id", "split"]:
            assert_true(key not in model_input, f"Ground-truth metadata leaked into model input: {key}")
        assert_true(model_input.get("observation_kind") in allowed_kinds, "Invalid observation category")
        assert_true(isinstance(model_input.get("finding_id"), str) and model_input["finding_id"], "Missing model finding ID")
        assert_true(isinstance(model_input.get("interaction_path"), list), "Interaction path is malformed")
        assert_true(isinstance(model_input.get("evidence_references"), list) and model_input["evidence_references"], "Evidence references are missing")
        assert_true(0 <= model_input.get("remaining_validation_budget", -1) <= 10, "Invalid planning budget")
        assert_true("http://" not in json.dumps(model_input) and "https://" not in json.dumps(model_input), "Raw URLs appeared in model-facing benchmark input")
        fingerprint = hashlib.sha256(json.dumps(model_input, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
        assert_true(fingerprint not in inputs_by_hash, f"Duplicate model-facing input across cases: {case['case_id']} and {inputs_by_hash.get(fingerprint)}")
        inputs_by_hash[fingerprint] = case["case_id"]
    expected_order = [f"dev-{index:02d}" for index in range(1, 9)] + [f"heldout-{index:02d}" for index in range(9, 25)]
    assert_true([case["case_id"] for case in cases] == expected_order, "Dataset case ordering is not reproducible")
    descriptions = " ".join(case["scenario_description"].lower() for case in cases)
    for required in ["allowlisted", "navigation", "prefix", "background", "intermittent", "ambiguous", "budget", "fingerprinting", "benign", "unsupported"]:
        assert_true(required in descriptions, f"Benchmark is missing scenario category: {required}")
    print(f"Validation Agent benchmark check: {len(cases)} cases")
    print(f"Development: {len(splits['development'])}; held out: {len(splits['held_out'])}")
    print("No duplicate model inputs or ground-truth fields in model context")


if __name__ == "__main__":
    main()
