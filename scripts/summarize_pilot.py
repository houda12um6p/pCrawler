import argparse
import json
import sys
from collections import Counter
from pathlib import Path
from urllib.parse import urlparse, urlunparse


ROOT = Path(__file__).resolve().parents[1]


def sanitized_url(url):
    parsed_url = urlparse(url)

    if not parsed_url.scheme or not parsed_url.hostname:
        return "not recorded"

    netloc = parsed_url.hostname
    try:
        port = parsed_url.port
    except ValueError:
        return "not recorded"

    if port:
        netloc = f"{netloc}:{port}"

    return urlunparse((parsed_url.scheme, netloc, parsed_url.path or "/", "", "", ""))


def scope_kind(evidence):
    origin = evidence.get("network_configuration", {}).get("permitted_origin")
    parsed_url = urlparse(origin or evidence.get("starting_url", ""))

    if parsed_url.hostname != "127.0.0.1":
        return "explicitly_configured_external_origin"
    if parsed_url.port == 8000:
        return "local_fixture"
    return "configured_local_origin"


def event_count(observations):
    return sum(len(observation.get("events", [])) for observation in observations if isinstance(observation, dict))


def error_summary(errors):
    if not isinstance(errors, list):
        return "not recorded"

    result = []
    for error in errors:
        if not isinstance(error, dict):
            continue
        message = str(error.get("error", "not recorded")).split(":", 1)[0]
        result.append({
            "path_length": len(error["path"]) if isinstance(error.get("path"), list) else "not recorded",
            "error_type": message
        })

    return result


def build_summary(evidence):
    summary = evidence.get("summary", {})
    unique_observations = evidence.get("unique_api_observations")
    navigation_observations = evidence.get("navigation_observations")
    raw_replay_observations = evidence.get("raw_replay_observations")
    blocked_requests = evidence.get("blocked_requests")
    agent_decisions = evidence.get("agent_decisions")
    agent_summary = evidence.get("agent_summary")

    if not isinstance(unique_observations, list):
        unique_observations = []
        attributed_events = "not recorded"
    else:
        attributed_events = event_count(unique_observations)

    if not isinstance(navigation_observations, list):
        navigation_observations = []
        navigation_events = "not recorded"
    else:
        navigation_events = event_count(navigation_observations)

    if not isinstance(raw_replay_observations, list):
        raw_replay_observations = []
        raw_events = "not recorded"
        inconclusive = "not recorded"
    else:
        raw_events = event_count(raw_replay_observations)
        inconclusive = sum(not item.get("attribution_complete", True) for item in raw_replay_observations if isinstance(item, dict))

    if not isinstance(blocked_requests, list):
        blocked_count = "not recorded"
        blocked_reasons = "not recorded"
    else:
        blocked_count = len(blocked_requests)
        blocked_reasons = dict(sorted(Counter(
            request.get("reason", "not recorded") for request in blocked_requests if isinstance(request, dict)
        ).items()))

    if not isinstance(agent_decisions, list):
        agent_decisions = []
    latencies = [decision.get("request_latency_seconds") for decision in agent_decisions if isinstance(decision, dict) and isinstance(decision.get("request_latency_seconds"), (int, float))]

    return {
        "starting_url": sanitized_url(evidence.get("starting_url", "")),
        "scope": scope_kind(evidence),
        "authorized_origin": evidence.get("network_configuration", {}).get("permitted_origin", "not recorded"),
        "strategy": evidence.get("strategy", "not recorded"),
        "stop_reason": summary.get("stop_reason", "not recorded"),
        "states_discovered": summary.get("states_discovered", "not recorded"),
        "expansions_attempted": summary.get("expansions_attempted", "not recorded"),
        "successful_action_executions": "not recorded",
        "executed_action_transitions": summary.get("transitions_attempted", "not recorded"),
        "recorded_state_transitions": summary.get("transitions_recorded", "not recorded"),
        "candidate_transitions": summary.get("candidate_transitions_discovered", "not recorded"),
        "failed_actions": error_summary(evidence.get("errors")),
        "blocked_requests": blocked_count,
        "blocked_request_reasons": blocked_reasons,
        "newly_attributed_api_observations": attributed_events,
        "raw_replay_api_observations": raw_events,
        "navigation_load_observations": navigation_events,
        "inconclusive_attribution_cases": inconclusive,
        "elapsed_seconds": summary.get("elapsed_seconds", "not recorded"),
        "agent": {
            "model": agent_summary.get("model", "not recorded") if isinstance(agent_summary, dict) else "not recorded",
            "successful_calls": agent_summary.get("successful_calls", "not recorded") if isinstance(agent_summary, dict) else "not recorded",
            "failed_calls": agent_summary.get("failed_calls", "not recorded") if isinstance(agent_summary, dict) else "not recorded",
            "total_request_latency_seconds": sum(latencies) if latencies else "not recorded"
        }
    }


def print_summary(summary):
    print("pCrawler pilot summary")
    print(f"Starting URL: {summary['starting_url']}")
    print(f"Scope: {summary['scope']}")
    print(f"Authorized origin: {summary['authorized_origin']}")
    print(f"Strategy: {summary['strategy']}")
    print(f"Stop reason: {summary['stop_reason']}")
    print(f"States discovered: {summary['states_discovered']}")
    print(f"Expansions attempted: {summary['expansions_attempted']}")
    print(f"Successful action executions: {summary['successful_action_executions']}")
    print(f"Executed action transitions: {summary['executed_action_transitions']}")
    print(f"Recorded state transitions: {summary['recorded_state_transitions']}")
    print(f"Candidate transitions: {summary['candidate_transitions']}")
    print(f"Failed actions: {summary['failed_actions']}")
    print(f"Blocked requests: {summary['blocked_requests']}")
    print(f"Blocked request reasons: {summary['blocked_request_reasons']}")
    print(f"Newly attributed API observations: {summary['newly_attributed_api_observations']}")
    print(f"Raw replay API observations: {summary['raw_replay_api_observations']}")
    print(f"Navigation-load observations: {summary['navigation_load_observations']}")
    print(f"Inconclusive attribution cases: {summary['inconclusive_attribution_cases']}")
    print(f"Elapsed seconds: {summary['elapsed_seconds']}")
    print(f"Agent: {summary['agent']}")
    print("Browser API observations are not validated findings or confirmed fingerprinting.")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("input")
    parser.add_argument("--output")
    args = parser.parse_args()

    try:
        evidence = json.loads(Path(args.input).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise SystemExit(f"Unable to read crawler evidence: {error}")

    if not isinstance(evidence, dict):
        raise SystemExit("Crawler evidence must be a JSON object")

    summary = build_summary(evidence)
    print_summary(summary)

    if args.output:
        Path(args.output).write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
