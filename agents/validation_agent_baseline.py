import json
from pathlib import Path
import sys
from urllib.parse import urlparse


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from network_safety import DEFAULT_ORIGIN, configured_origin, parsed_origin
from scripts.build_research_evidence import sanitized_path
from scripts.crawl_journey import allowed_link_path, normalize_link_prefix


SUPPORTED_PREFIXES = ("link:", "menu-link:", "menu-button:", "button-name:", "tab:", "details:")
API_NAMES = {
    "HTMLCanvasElement.prototype.toDataURL",
    "CanvasRenderingContext2D.prototype.getImageData",
    "WebGLRenderingContext.prototype.getParameter",
    "WebGL2RenderingContext.prototype.getParameter"
}


def path_reference(finding):
    sources = finding.get("source_references", {})
    crawl = sources.get("crawl_report") if isinstance(sources, dict) else None
    state = sources.get("state_reference") if isinstance(sources, dict) else None
    navigation = sources.get("navigation_reference") if isinstance(sources, dict) else None
    suffix = state or navigation or "unavailable"
    return f"{crawl}#{suffix}" if safe_reference(crawl) else f"unavailable#{suffix}"


def safe_reference(value):
    path = Path(value) if isinstance(value, str) else Path()
    return isinstance(value, str) and bool(value) and len(value) <= 300 and not path.is_absolute() and ".." not in path.parts and not any(item in value for item in ["://", "?", "#", "\r", "\n", "@"])


def source_path(reference):
    if not isinstance(reference, str) or not reference or Path(reference).is_absolute():
        return None
    source = (ROOT / reference).resolve()
    try:
        source.relative_to(ROOT)
    except ValueError:
        return None
    return source if source.is_file() else None


def load_source(reference):
    path = source_path(reference)
    if path is None:
        return None
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    return value if isinstance(value, dict) else None


def supported_action(action):
    if not isinstance(action, str) or not action:
        return False
    if action.startswith(SUPPORTED_PREFIXES):
        prefix = action.split(":", 1)[0] + ":"
        try:
            value = json.loads(action[len(prefix):]) if prefix in {"link:", "menu-link:", "menu-button:"} else action[len(prefix):]
        except json.JSONDecodeError:
            return False
        if prefix in {"link:", "menu-link:"}:
            return isinstance(value, dict) and isinstance(value.get("name"), str) and isinstance(value.get("url"), str) and (prefix != "menu-link:" or isinstance(value.get("menu"), str))
        if prefix == "menu-button:":
            return isinstance(value, dict) and isinstance(value.get("menu"), str) and isinstance(value.get("name"), str)
        return isinstance(value, str) and bool(value)
    return not any(character in action for character in "\r\n")


def permitted_path(path, authorized_origin, allow_link_prefixes):
    for action in path:
        prefix = next((item for item in ["link:", "menu-link:"] if action.startswith(item)), None)
        if prefix is None:
            continue
        value = json.loads(action[len(prefix):])
        target = value.get("url")
        if parsed_origin(target) != parsed_origin(authorized_origin, origin_only=True):
            return False, "link_outside_authorized_origin"
        if not any(allowed_link_path(target, [configured]) for configured in allow_link_prefixes):
            return False, "link_prefix_not_explicitly_configured"
    return True, None


def inspect_finding(finding, evidence, authorized_origin=None, allow_link_prefixes=None, confirm_authorization=False):
    allow_link_prefixes = allow_link_prefixes or []
    reference = path_reference(finding)
    result = {
        "eligible": False,
        "status": "defer_insufficient_evidence",
        "reason": "source_or_context_missing",
        "interaction_path_reference": reference,
        "source_path": None,
        "raw_interaction_path": None,
        "starting_url": None,
        "authorized_origin": None,
        "allow_link_prefixes": list(allow_link_prefixes),
        "evidence_references": []
    }
    if not isinstance(finding, dict) or not isinstance(evidence, dict):
        result["reason"] = "finding_or_evidence_invalid"
        return result
    observation = finding.get("browser_observation", {})
    context = finding.get("observation_context", {})
    validation = finding.get("deterministic_validation", {})
    kind = observation.get("observation_kind") if isinstance(observation, dict) else None
    if kind == "navigation_load" or (isinstance(validation, dict) and validation.get("status") == "not_applicable_navigation_load"):
        result.update(status="not_applicable_navigation_load", reason="destination_document_load_only")
        return result
    if kind == "initial_load":
        result.update(status="not_applicable_initial_load", reason="no_action_path")
        return result
    if isinstance(validation, dict) and validation.get("status") == "linked":
        result.update(status="already_validated", reason="validation_report_already_linked")
        return result
    if kind != "newly_attributed_action":
        result["reason"] = "unsupported_observation_kind"
        return result
    if not isinstance(observation, dict) or observation.get("api_method") not in API_NAMES or isinstance(observation.get("event_count"), bool) or not isinstance(observation.get("event_count"), int) or observation.get("event_count") < 1:
        result["reason"] = "target_api_or_event_missing"
        return result
    if not isinstance(context, dict) or context.get("final_action_attribution_complete") is not True:
        result["reason"] = "final_action_attribution_incomplete"
        return result
    path = finding.get("interaction_path")
    if not isinstance(path, list) or not path or not all(supported_action(item) for item in path):
        result.update(status="unsupported_action", reason="path_missing_or_action_type_unsupported")
        return result
    source_references = finding.get("source_references", {})
    referenced_path = source_references.get("interaction_path") if isinstance(source_references, dict) else None
    if not isinstance(referenced_path, list) or referenced_path != path:
        result["reason"] = "finding_path_reference_missing_or_mismatched"
        return result
    crawl_reference = source_references.get("crawl_report") if isinstance(source_references, dict) else None
    state_reference = source_references.get("state_reference") if isinstance(source_references, dict) else None
    global_reference = evidence.get("source_experiment", {}).get("crawl_report") if isinstance(evidence.get("source_experiment"), dict) else None
    if not isinstance(crawl_reference, str) or crawl_reference != global_reference:
        result["reason"] = "crawl_reference_missing_or_mismatched"
        return result
    crawl = load_source(crawl_reference)
    if crawl is None:
        result["reason"] = "source_crawl_missing_or_invalid"
        return result
    try:
        state_index = int(state_reference.removeprefix("state-")) if isinstance(state_reference, str) and state_reference.startswith("state-") else -1
    except ValueError:
        state_index = -1
    states = crawl.get("states", [])
    if state_index < 0 or state_index >= len(states) or not isinstance(states[state_index], dict):
        result["reason"] = "source_state_reference_missing_or_ambiguous"
        return result
    state = states[state_index]
    source_path_value = state.get("path")
    state_id = state.get("id")
    if sanitized_path(source_path_value if isinstance(source_path_value, list) else []) != path:
        result["reason"] = "source_action_path_mismatch"
        return result
    observations = [item for item in crawl.get("api_observations", []) if isinstance(item, dict) and item.get("state_id") == state_id and item.get("path") == source_path_value]
    if len(observations) != 1:
        result["reason"] = "source_observation_missing_or_ambiguous"
        return result
    raw_observation = observations[0]
    target_events = [event for event in raw_observation.get("events", []) if isinstance(event, dict) and event.get("api") == observation.get("api_method")]
    if len(target_events) != observation.get("event_count"):
        result["reason"] = "source_api_event_count_mismatch"
        return result
    trace = state.get("interaction_trace", [])
    final_trace = trace[-1] if isinstance(trace, list) and trace and isinstance(trace[-1], dict) else {}
    if final_trace.get("action_prefix") != source_path_value or final_trace.get("document_changed") is True or not any(isinstance(event, dict) and event.get("api") == observation.get("api_method") for event in final_trace.get("events", [])):
        result["reason"] = "source_final_action_trace_incomplete"
        return result
    if not all(supported_action(action) for action in source_path_value):
        result.update(status="unsupported_action", reason="source_contains_unsupported_action")
        return result
    for index, action in enumerate(source_path_value):
        previous_path = source_path_value[:index]
        action_states = [item for item in states if isinstance(item, dict) and item.get("path") == previous_path]
        if len(action_states) != 1 or action not in action_states[0].get("buttons", []):
            result.update(status="unsupported_action", reason="action_not_recorded_as_supported_in_source_state")
            return result
    network = crawl.get("network_configuration", {})
    starting_url = crawl.get("starting_url")
    parsed_start = urlparse(starting_url or "")
    if parsed_start.query or parsed_start.fragment or parsed_start.username or parsed_start.password:
        result["reason"] = "source_start_url_contains_sensitive_components"
        return result
    configured_source_origin = network.get("permitted_origin") or (f"{parsed_start.scheme}://{parsed_start.netloc}" if parsed_start.netloc else None)
    operator_origin = authorized_origin or (DEFAULT_ORIGIN if configured_source_origin == DEFAULT_ORIGIN else None)
    try:
        resolved_origin = configured_origin(starting_url, operator_origin, confirm_authorization)
    except (ValueError, TypeError):
        result["reason"] = "origin_not_explicitly_authorized"
        return result
    if parsed_origin(configured_source_origin, origin_only=True) != parsed_origin(resolved_origin, origin_only=True):
        result["reason"] = "source_origin_configuration_mismatch"
        return result
    resolved_parts = parsed_origin(resolved_origin, origin_only=True)
    if resolved_parts is None or resolved_parts[0] != "http" or resolved_parts[1] != "127.0.0.1":
        result["reason"] = "validator_requires_loopback_origin"
        return result
    if network.get("allowed_methods") != ["GET", "HEAD"]:
        result["reason"] = "source_network_policy_mismatch"
        return result
    if network.get("service_workers") != "block":
        result["reason"] = "source_service_worker_policy_mismatch"
        return result
    try:
        normalized_prefixes = [normalize_link_prefix(prefix) for prefix in allow_link_prefixes]
    except ValueError:
        result["reason"] = "invalid_operator_link_prefix"
        return result
    permitted, reason = permitted_path(source_path_value, resolved_origin, normalized_prefixes)
    if not permitted:
        result["reason"] = reason
        return result
    result.update(
        eligible=True,
        status="eligible",
        reason="source_and_scope_checks_passed",
        source_path=crawl_reference,
        raw_interaction_path=source_path_value,
        starting_url=starting_url,
        authorized_origin=resolved_origin,
        allow_link_prefixes=normalized_prefixes,
        evidence_references=allowed_references(finding)
    )
    return result


def allowed_references(finding):
    references = []
    source = finding.get("source_references", {})
    if isinstance(source, dict):
        for key, value in source.items():
            if key == "interaction_path":
                continue
            if isinstance(value, str):
                if safe_reference(value):
                    references.append(value)
            elif isinstance(value, list):
                references.extend(item for item in value if safe_reference(item))
    return sorted(set(references))


def baseline_plan(finding, eligibility, budget_available=True):
    status = eligibility.get("status", "defer_insufficient_evidence")
    decision = status if status in {"unsupported_action", "not_applicable_navigation_load", "not_applicable_initial_load", "already_validated"} else "run_standard_validation" if eligibility.get("eligible") and budget_available else "defer_insufficient_evidence"
    run = decision == "run_standard_validation"
    return {
        "validation_plan_schema_version": "1.0",
        "finding_id": finding.get("finding_id"),
        "decision": decision,
        "target_api": finding.get("browser_observation", {}).get("api_method"),
        "interaction_path_reference": eligibility.get("interaction_path_reference", path_reference(finding)),
        "validation_procedure": "three_condition_replay" if run else "none",
        "requested_repetitions": 5 if run else 0,
        "evidence_references": eligibility.get("evidence_references", []),
        "missing_information": [] if run else ["validation_budget_exhausted" if eligibility.get("eligible") and not budget_available else eligibility.get("reason", "source_or_context_missing")],
        "rationale": "Run the existing controlled protocol for an eligible final-action observation." if run else f"Defer or skip because deterministic eligibility status is {eligibility.get('status', 'unknown')}.",
        "limitations": ["Validation tests action association under the configured fixture and conditions; it does not establish behavior purpose."]
    }
