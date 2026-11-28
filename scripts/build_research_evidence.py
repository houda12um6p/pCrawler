import argparse
import hashlib
import json
from pathlib import Path
from urllib.parse import urlparse, urlunparse


ROOT = Path(__file__).resolve().parents[1]
SCHEMA_VERSION = "1.0"


def sanitized_url(url):
    parsed = urlparse(url or "")
    if not parsed.scheme or not parsed.hostname:
        return None
    host = parsed.hostname
    try:
        port = parsed.port
    except ValueError:
        return None
    netloc = f"{host}:{port}" if port else host
    return urlunparse((parsed.scheme.lower(), netloc, parsed.path or "/", "", "", ""))


def origin(url):
    clean = sanitized_url(url)
    if clean is None:
        return None
    parsed = urlparse(clean)
    netloc = parsed.netloc
    return f"{parsed.scheme}://{netloc}"


def source_reference(path):
    source = Path(path).resolve()
    try:
        return str(source.relative_to(ROOT))
    except ValueError:
        return source.name


def sanitized_action(action):
    if not isinstance(action, str):
        return action
    for prefix in ["link:", "menu-link:"]:
        if action.startswith(prefix):
            try:
                target = json.loads(action.removeprefix(prefix))
            except json.JSONDecodeError:
                return action
            if isinstance(target, dict) and isinstance(target.get("url"), str):
                target["url"] = sanitized_url(target["url"])
                return f"{prefix}{json.dumps(target, sort_keys=True, separators=(',', ':'))}"
    return action


def sanitized_path(path):
    return [sanitized_action(action) for action in path if isinstance(action, str)]


def stable_id(value):
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()[:20]


def read_json(path):
    try:
        value = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise SystemExit(f"Unable to read JSON evidence: {error}") from error
    if not isinstance(value, dict):
        raise SystemExit("Evidence must be a JSON object")
    return value


def events_by_api(events):
    result = {}
    for event in events if isinstance(events, list) else []:
        if not isinstance(event, dict) or not isinstance(event.get("api"), str):
            continue
        result.setdefault(event["api"], []).append(event)
    return result


def callsite_context(events, document_url):
    clean_document_url = sanitized_url(document_url)
    document_origin = origin(clean_document_url)
    for event in events:
        sample = event.get("callsite_sample") if isinstance(event, dict) else None
        if not isinstance(sample, dict):
            continue
        status = sample.get("status")
        if status == "measured" and sample.get("measured") is True:
            script_url = sanitized_url(sample.get("script_url"))
            if script_url is None or document_origin is None:
                return {"status": "ambiguous", "measured": True, "kind": "unknown", "origin_relationship": "unknown", "script_url": script_url}
            relationship = "same_origin" if origin(script_url) == document_origin else "cross_origin"
            kind = "inline" if relationship == "same_origin" and script_url == clean_document_url else relationship
            return {
                "status": "measured",
                "measured": True,
                "kind": kind,
                "origin_relationship": relationship,
                "script_url": script_url
            }
        if status == "unavailable" and sample.get("measured") is True:
            return {"status": "unavailable", "measured": True, "kind": "unknown", "origin_relationship": "unknown", "script_url": None}
        if status == "unknown" and sample.get("measured") is True:
            return {"status": "unknown", "measured": True, "kind": "unknown", "origin_relationship": "unknown", "script_url": None}
    return {"status": "unknown", "measured": False, "kind": "unknown", "origin_relationship": "unknown", "script_url": None}


def state_for_id(crawl, state_id, path):
    for index, state in enumerate(crawl.get("states", [])):
        if isinstance(state, dict) and state.get("id") == state_id and state.get("path") == path:
            return index, state
    for index, state in enumerate(crawl.get("states", [])):
        if isinstance(state, dict) and state.get("id") == state_id:
            return index, state
    return None, {}


def raw_context(crawl, path):
    entries = [
        item for item in crawl.get("raw_replay_observations", [])
        if isinstance(item, dict) and item.get("path") == path
    ]
    methods = []
    for entry in entries:
        methods.extend(event.get("api") for event in entry.get("events", []) if isinstance(event, dict) and isinstance(event.get("api"), str))
    return {
        "raw_replay_event_count": len(methods),
        "raw_replay_api_methods": sorted(set(methods)),
        "raw_replay_available": bool(entries),
        "path_attribution_complete": entries[0].get("attribution_complete") if entries else "not recorded"
    }


def validation_summary(report):
    summary = report.get("summary", {}) if isinstance(report, dict) else {}
    conditions = {
        "full_path": {"completed_trials": 0, "target_event_trials": 0, "incomplete_reasons": []},
        "prefix_control": {"completed_trials": 0, "target_event_trials": 0, "incomplete_reasons": []},
        "no_action_control": {"completed_trials": 0, "target_event_trials": 0, "incomplete_reasons": []}
    }
    fields = {
        "full_path": "final_target_events",
        "prefix_control": "control_target_events",
        "no_action_control": "target_events"
    }
    for trial in report.get("trials", []) if isinstance(report, dict) else []:
        if not isinstance(trial, dict):
            continue
        for name, field in fields.items():
            condition = trial.get(name, {})
            if not isinstance(condition, dict):
                continue
            if condition.get("complete"):
                conditions[name]["completed_trials"] += 1
            if condition.get(field):
                conditions[name]["target_event_trials"] += 1
            reason = condition.get("incomplete_reason")
            if isinstance(reason, str) and reason:
                conditions[name]["incomplete_reasons"].append(reason)
    for condition in conditions.values():
        condition["incomplete_reasons"] = sorted(set(condition["incomplete_reasons"]))
    return {
        "assessment": summary.get("assessment", "not recorded"),
        "requested_runs": report.get("requested_runs", "not recorded"),
        "completed_trials": summary.get("completed_trials", "not recorded"),
        "incomplete_trials": summary.get("incomplete_trials", "not recorded"),
        "conditions": conditions
    }


def matching_validations(validations, path, api):
    return [
        item for item in validations
        if item["report"].get("interaction_path") == path and item["report"].get("target_api") == api
    ]


def validation_result(validations, path, api, observation_kind):
    if observation_kind == "navigation_load":
        return {"status": "not_applicable_navigation_load", "result": None, "references": []}
    matches = matching_validations(validations, path, api)
    if not matches:
        return {"status": "missing", "result": None, "references": []}
    if len(matches) > 1:
        return {
            "status": "ambiguous_match",
            "result": None,
            "references": [item["reference"] for item in matches]
        }
    match = matches[0]
    return {
        "status": "linked",
        "result": validation_summary(match["report"]),
        "references": [match["reference"]]
    }


def finding(crawl, validations, observation, api, events, kind, context, reference):
    path = observation.get("path", observation.get("action_prefix", []))
    if not isinstance(path, list):
        path = []
    public_path = sanitized_path(path)
    public_reference = {**reference, "interaction_path": public_path}
    target = origin(crawl.get("network_configuration", {}).get("permitted_origin") or crawl.get("starting_url"))
    identity = {
        "origin": target,
        "path": public_path,
        "api": api,
        "observation_kind": kind,
        "source": reference
    }
    return {
        "finding_id": f"finding-{stable_id(identity)}",
        "interaction_path": public_path,
        "browser_observation": {
            "api_method": api,
            "event_count": len(events),
            "observation_kind": kind,
            "timestamps_ms": [event.get("timestamp_ms") for event in events if isinstance(event.get("timestamp_ms"), (int, float))]
        },
        "observation_context": {**context, "callsite_provenance": callsite_context(events, context.get("state_url") or context.get("destination_url") or context.get("source_url"))},
        "deterministic_validation": validation_result(validations, path, api, kind),
        "behavior_purpose": {
            "classification": "unknown",
            "evaluation_status": "not_evaluated"
        },
        "uncertainty": {
            "association": "navigation_load" if kind == "navigation_load" else "observed",
            "purpose": "not_evaluated"
        },
        "source_references": public_reference
    }


def build_evidence(crawl, crawl_reference, validations):
    network = crawl.get("network_configuration", {}) if isinstance(crawl.get("network_configuration"), dict) else {}
    summary = crawl.get("summary", {}) if isinstance(crawl.get("summary"), dict) else {}
    findings = []
    source_target = network.get("permitted_origin") or origin(crawl.get("starting_url"))

    for observation in crawl.get("api_observations", []) if isinstance(crawl.get("api_observations"), list) else []:
        if not isinstance(observation, dict):
            continue
        path = observation.get("path", []) if isinstance(observation.get("path"), list) else []
        state_index, state = state_for_id(crawl, observation.get("state_id"), path)
        trace = state.get("interaction_trace", []) if isinstance(state, dict) else []
        final_trace = trace[-1] if isinstance(trace, list) and trace and isinstance(trace[-1], dict) else {}
        kind = "initial_load" if not path else "newly_attributed_action"
        raw = raw_context(crawl, path)
        context = {
            "state_reference": f"state-{state_index}" if state_index is not None else "not recorded",
            "state_signature": stable_id(observation.get("state_id", "")) if observation.get("state_id") else "not recorded",
            "state_url": sanitized_url(state.get("url")) if isinstance(state, dict) else None,
            "final_action_attribution_complete": True if path else False,
            "path_contains_document_navigation": not raw["path_attribution_complete"] if isinstance(raw["path_attribution_complete"], bool) else "not recorded",
            **raw
        }
        reference = {"crawl_report": crawl_reference, "state_reference": context["state_reference"], "interaction_path": path}
        for api, events in events_by_api(observation.get("events")).items():
            findings.append(finding(crawl, validations, observation, api, events, kind, context, reference))

    for index, observation in enumerate(crawl.get("navigation_observations", []) if isinstance(crawl.get("navigation_observations"), list) else []):
        if not isinstance(observation, dict):
            continue
        path = observation.get("action_prefix", []) if isinstance(observation.get("action_prefix"), list) else []
        context = {
            "state_reference": "not recorded",
            "state_signature": "not recorded",
            "source_url": sanitized_url(observation.get("source_url")),
            "destination_url": sanitized_url(observation.get("destination_url")),
            "document_change_type": observation.get("document_change_type", "not recorded"),
            "final_action_attribution_complete": False,
            "path_contains_document_navigation": True,
            "raw_replay_event_count": "not recorded",
            "raw_replay_api_methods": [],
            "raw_replay_available": False
        }
        reference = {"crawl_report": crawl_reference, "navigation_reference": f"navigation-{index}", "interaction_path": path}
        for api, events in events_by_api(observation.get("events")).items():
            findings.append(finding(crawl, validations, observation, api, events, "navigation_load", context, reference))

    return {
        "schema_version": SCHEMA_VERSION,
        "source_experiment": {
            "crawl_report": crawl_reference,
            "authorized_target_origin": source_target,
            "starting_url": sanitized_url(crawl.get("starting_url")),
            "strategy": crawl.get("strategy", "not recorded"),
            "limits": crawl.get("limits", "not recorded"),
            "stop_reason": summary.get("stop_reason", "not recorded"),
            "network_configuration": {
                "allowed_methods": network.get("allowed_methods", "not recorded"),
                "service_workers": network.get("service_workers", "not recorded")
            }
        },
        "findings": findings,
        "source_references": {
            "crawl_report": crawl_reference,
            "validation_reports": [item["reference"] for item in validations]
        },
        "limitations": [
            "Behavior purpose is not evaluated.",
            "Browser API observations do not establish fingerprinting or tracking intent.",
            "Navigation-load observations are not action-attributed findings."
        ]
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--crawl", required=True)
    parser.add_argument("--validation", action="append", default=[])
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    crawl = read_json(args.crawl)
    validations = [{"reference": source_reference(path), "report": read_json(path)} for path in args.validation]
    evidence = build_evidence(crawl, source_reference(args.crawl), validations)
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(evidence, indent=2) + "\n", encoding="utf-8")
    print(f"Research findings: {len(evidence['findings'])}")
    print(f"Evidence saved: {output}")


if __name__ == "__main__":
    main()
