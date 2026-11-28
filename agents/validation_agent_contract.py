import copy
import json
import re


VALIDATION_PLAN_SCHEMA_VERSION = "1.0"
DECISIONS = {
    "run_standard_validation",
    "defer_insufficient_evidence",
    "unsupported_action",
    "not_applicable_navigation_load",
    "not_applicable_initial_load",
    "already_validated"
}
PROCEDURES = {"three_condition_replay", "none"}
REPETITIONS = 5
MAX_TEXT = 300
MAX_LIST_ITEMS = 8
REQUIRED_FIELDS = {
    "validation_plan_schema_version",
    "finding_id",
    "decision",
    "target_api",
    "interaction_path_reference",
    "validation_procedure",
    "requested_repetitions",
    "evidence_references",
    "missing_information",
    "rationale",
    "limitations"
}
SENSITIVE_TEXT = re.compile(r"(?i)(https?://|(?:password|cookie|token|authorization|api[_-]?key)\s*[:=])")


def validate_plan(plan, finding, eligibility, allowed_references, max_repetitions=REPETITIONS):
    if not isinstance(plan, dict) or set(plan) != REQUIRED_FIELDS:
        raise ValueError("Plan fields do not match the contract")
    if plan["validation_plan_schema_version"] != VALIDATION_PLAN_SCHEMA_VERSION:
        raise ValueError("Unsupported validation plan schema version")
    if not isinstance(plan["finding_id"], str) or plan["finding_id"] != finding.get("finding_id"):
        raise ValueError("Plan finding_id is missing or mismatched")
    if plan["decision"] not in DECISIONS:
        raise ValueError("Unsupported validation decision")
    observation = finding.get("browser_observation", {})
    expected_api = observation.get("api_method") if isinstance(observation, dict) else None
    if not isinstance(plan["target_api"], str) or plan["target_api"] != expected_api:
        raise ValueError("Plan target API does not match the finding")
    if not isinstance(plan["interaction_path_reference"], str) or plan["interaction_path_reference"] != eligibility.get("interaction_path_reference"):
        raise ValueError("Plan interaction path reference is missing or mismatched")
    if plan["validation_procedure"] not in PROCEDURES:
        raise ValueError("Unsupported validation procedure")
    repetitions = plan["requested_repetitions"]
    if isinstance(repetitions, bool) or not isinstance(repetitions, int) or repetitions < 0 or repetitions > max_repetitions:
        raise ValueError("Requested repetitions exceed the configured limit")
    if plan["decision"] == "run_standard_validation":
        if not eligibility.get("eligible"):
            raise ValueError("Finding is not eligible for validation")
        if plan["validation_procedure"] != "three_condition_replay" or repetitions != REPETITIONS:
            raise ValueError("Standard validation requires the full three-condition protocol and five repetitions")
    elif plan["validation_procedure"] != "none" or repetitions != 0:
        raise ValueError("Non-execution decisions must not request a validation procedure")
    references = plan["evidence_references"]
    if not isinstance(references, list) or len(references) > MAX_LIST_ITEMS:
        raise ValueError("Invalid evidence references")
    if any(not isinstance(item, str) or item not in allowed_references for item in references):
        raise ValueError("Evidence reference is absent from the finding")
    if plan["decision"] == "run_standard_validation" and not references:
        raise ValueError("Validation requests require supporting evidence references")
    for field in ["missing_information", "limitations"]:
        values = plan[field]
        if not isinstance(values, list) or len(values) > MAX_LIST_ITEMS:
            raise ValueError(f"Invalid {field}")
        if any(not valid_text(value) for value in values):
            raise ValueError(f"Invalid {field} text")
    if not valid_text(plan["rationale"]):
        raise ValueError("Invalid rationale")
    decision = plan["decision"]
    if decision == "unsupported_action" and eligibility.get("status") != "unsupported_action":
        raise ValueError("Unsupported-action decision does not match source evidence")
    if decision == "not_applicable_navigation_load" and eligibility.get("status") != "not_applicable_navigation_load":
        raise ValueError("Navigation-load decision does not match source evidence")
    if decision == "not_applicable_initial_load" and eligibility.get("status") != "not_applicable_initial_load":
        raise ValueError("Initial-load decision does not match source evidence")
    if decision == "already_validated" and eligibility.get("status") != "already_validated":
        raise ValueError("Already-validated decision does not match source evidence")
    if decision == "defer_insufficient_evidence" and eligibility.get("eligible"):
        if eligibility.get("status") != "eligible":
            raise ValueError("Deferral does not match source evidence")
    if not eligibility.get("eligible") and decision == "run_standard_validation":
        raise ValueError("Ineligible finding cannot be scheduled")
    return copy.deepcopy(plan)


def valid_text(value):
    return isinstance(value, str) and bool(value.strip()) and len(value) <= MAX_TEXT and not SENSITIVE_TEXT.search(value)


def parse_model_content(content):
    if not isinstance(content, str) or not content.strip():
        raise ValueError("Model response is empty")
    try:
        plan = json.loads(content)
    except json.JSONDecodeError as error:
        raise ValueError("Model response is not valid JSON") from error
    if not isinstance(plan, dict):
        raise ValueError("Model response must be a JSON object")
    return plan
