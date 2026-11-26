import argparse
import json
import random
import sys
import time
from collections import deque
from pathlib import Path
from urllib.parse import urlparse, urlunparse

from playwright.sync_api import sync_playwright


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from agents.exploration_agent import load_configuration, request_decision

DEFAULT_URL = "http://127.0.0.1:8000/journey"
DEFAULT_OUTPUT = "data/raw/journey_crawl.json"
OBSERVATION_MILLISECONDS = 200


def button_selector(button_id):
    return f"button[id={json.dumps(button_id)}]:visible"


def local_url(url):
    parsed_url = urlparse(url)
    return (
        parsed_url.scheme == "http"
        and parsed_url.hostname == "127.0.0.1"
        and parsed_url.port == 8000
    )


def normalized_url(url):
    parsed_url = urlparse(url)
    return urlunparse((
        parsed_url.scheme.lower(),
        parsed_url.netloc.lower(),
        parsed_url.path or "/",
        "",
        parsed_url.query,
        ""
    ))


def discover_buttons(page):
    buttons = page.locator("button")
    visible_buttons = []

    for index in range(buttons.count()):
        button = buttons.nth(index)
        button_id = button.get_attribute("id")

        if button_id and button_id.strip() and button.is_visible() and button.is_enabled():
            visible_buttons.append((button_id, button.text_content() or ""))

    visible_ids = [button_id for button_id, _ in visible_buttons]
    button_ids = [button_id for button_id in visible_ids if visible_ids.count(button_id) == 1]
    button_texts = {
        button_id: text for button_id, text in visible_buttons if button_id in button_ids
    }
    return button_ids, button_texts


def explore_path(browser, monitor_script, url, path, headed):
    context = None
    transitions_executed = 0

    try:
        context = browser.new_context()
        context.add_init_script(monitor_script)
        page = context.new_page()
        page.goto(url, wait_until="networkidle")
        page.wait_for_timeout(OBSERVATION_MILLISECONDS)
        replay_events = page.evaluate("window.__pcrawlerEvents.slice()")
        document_id = page.evaluate("window.__pcrawlerDocumentId")

        if not document_id:
            raise RuntimeError("Instrumentation document identifier is unavailable")

        current_url = normalized_url(page.url)
        interaction_trace = [{
            "action_prefix": [],
            "phase": "initial_load",
            "events": replay_events,
            "document_changed": False,
            "document_id": document_id,
            "url": current_url
        }]
        attribution_complete = True
        navigation_observations = []

        for index, button_id in enumerate(path, start=1):
            event_boundary = len(replay_events)
            source_url = current_url
            source_document_id = document_id
            if headed:
                print(f"Executing action: {button_id}")
            page.locator(button_selector(button_id)).click()
            page.wait_for_load_state("networkidle")
            transitions_executed += 1
            page.wait_for_timeout(OBSERVATION_MILLISECONDS)
            replay_events = page.evaluate("window.__pcrawlerEvents.slice()")
            document_id = page.evaluate("window.__pcrawlerDocumentId")

            if not document_id:
                raise RuntimeError("Instrumentation document identifier is unavailable")

            current_url = normalized_url(page.url)

            if not local_url(page.url):
                raise ValueError(f"Navigation outside the local origin: {page.url}")

            document_changed = document_id != source_document_id
            action_events = [] if document_changed else replay_events[event_boundary:]
            trace_entry = {
                "action_prefix": path[:index],
                "phase": "action",
                "events": action_events,
                "document_changed": document_changed,
                "source_url": source_url,
                "destination_url": current_url,
                "source_document_id": source_document_id,
                "destination_document_id": document_id
            }

            if document_changed:
                navigation_type = "different_url" if source_url != current_url else "same_url_reload"
                trace_entry["document_change_type"] = navigation_type
                trace_entry["navigation_load_events"] = replay_events
                attribution_complete = False
                navigation_observations.append({
                    "action_prefix": path[:index],
                    "source_url": source_url,
                    "destination_url": current_url,
                    "source_document_id": source_document_id,
                    "destination_document_id": document_id,
                    "document_change_type": navigation_type,
                    "events": replay_events,
                    "attribution_complete": False
                })

            interaction_trace.append(trace_entry)

        heading = page.locator("h1:visible").first.text_content()
        buttons, button_texts = discover_buttons(page)
        state_id = json.dumps({"url": current_url, "heading": heading, "buttons": buttons}, sort_keys=True)
        return {
            "id": state_id,
            "url": current_url,
            "heading": heading,
            "buttons": buttons,
            "button_texts": button_texts,
            "path": path,
            "events": interaction_trace[-1]["events"],
            "interaction_trace": interaction_trace,
            "raw_replay_events": replay_events,
            "attribution_complete": attribution_complete,
            "document_id": document_id,
            "navigation_observations": navigation_observations
        }, None, transitions_executed
    except Exception as error:
        return None, str(error), transitions_executed
    finally:
        if context:
            context.close()


def novelty_components(entry, parent_feedback):
    feedback = parent_feedback.get(entry["from_state"], {})
    components = {
        "new_parent_button_ids": entry["parent_new_button_count"],
        "parent_button_count": entry["parent_button_count"],
        "parent_new_child_states": feedback.get("new_child_states", 0),
        "parent_known_child_states": feedback.get("known_child_states", 0),
        "path_depth": len(entry["path"])
    }
    score = (
        3 * components["new_parent_button_ids"]
        + components["parent_button_count"]
        + 2 * components["parent_new_child_states"]
        - 2 * components["parent_known_child_states"]
        - components["path_depth"]
    )
    return score, components


def fp_guided_components(entry, parent_feedback):
    novelty_score, novelty_score_components = novelty_components(entry, parent_feedback)
    feedback = parent_feedback.get(entry["from_state"], {})
    observed_api_methods = sorted(feedback.get("observed_api_methods", set()))
    positive_sibling_paths = sorted(feedback.get("event_positive_sibling_paths", set()))
    parent_api_method_count = len(observed_api_methods)
    positive_sibling_count = len(positive_sibling_paths)
    api_feedback_bonus = 5 * parent_api_method_count + 4 * positive_sibling_count
    priority_score = novelty_score + api_feedback_bonus
    components = {
        "generic_novelty_score": novelty_score,
        "novelty_score_components": novelty_score_components,
        "distinct_parent_api_method_count": parent_api_method_count,
        "previous_event_positive_sibling_count": positive_sibling_count,
        "api_feedback_bonus": api_feedback_bonus,
        "previously_available_evidence": {
            "parent_observed_api_methods": observed_api_methods,
            "event_positive_sibling_paths": [list(path) for path in positive_sibling_paths]
        }
    }
    return priority_score, components


def parse_arguments():
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default=DEFAULT_URL)
    parser.add_argument("--output", default=DEFAULT_OUTPUT)
    parser.add_argument("--max-depth", type=int, default=2)
    parser.add_argument("--max-states", type=int, default=10)
    parser.add_argument("--strategy", choices=["bfs", "random", "novelty", "fp_guided", "agent"], default="bfs")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--max-expansions", type=int)
    parser.add_argument("--headed", action="store_true")
    parser.add_argument("--slow-mo", type=int, default=0)
    return parser.parse_args()


def validate_arguments(args):
    parsed_url = urlparse(args.url)

    if parsed_url.scheme != "http" or parsed_url.hostname != "127.0.0.1" or parsed_url.port != 8000:
        raise SystemExit("Crawler URLs must use http://127.0.0.1:8000")
    if args.max_depth < 0 or args.max_states < 1 or args.slow_mo < 0 or (args.max_expansions is not None and args.max_expansions < 1):
        raise SystemExit("Crawler limits must be positive")


def main():
    args = parse_arguments()
    validate_arguments(args)
    agent_configuration = load_configuration() if args.strategy == "agent" else None
    monitor_script = (ROOT / "instrumentation" / "monitor.js").read_text(encoding="utf-8")
    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    initial_entry = {
        "path": [],
        "from_state": None,
        "action": None,
        "action_text": "",
        "parent_heading": "",
        "parent_new_button_count": 0,
        "parent_button_count": 0
    }
    frontier = deque([initial_entry]) if args.strategy == "bfs" else [initial_entry]
    random_generator = random.Random(args.seed)
    queued_paths = {()}
    discovered_ids = set()
    states = []
    transitions = []
    api_observations = []
    unique_api_observations = []
    raw_replay_observations = []
    navigation_observations = []
    errors = []
    exploration_order = []
    novelty_decisions = []
    fp_guided_decisions = []
    agent_decisions = []
    agent_errors = []
    seen_button_ids = set()
    parent_feedback = {}
    states_expanded = 0
    transitions_attempted = 0
    candidate_transitions_discovered = 0
    paths_queued = 1
    expansions_attempted = 0
    first_event_path = None
    first_event_expansion = None
    time_to_first_event_seconds = None
    stop_reason = "frontier_empty"
    started_at = time.perf_counter()

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=not args.headed, slow_mo=args.slow_mo)
        try:
            while frontier:
                if args.max_expansions is not None and expansions_attempted >= args.max_expansions:
                    stop_reason = "max_expansions"
                    break
                if len(states) >= args.max_states:
                    stop_reason = "max_states"
                    break

                if args.strategy == "bfs":
                    entry = frontier.popleft()
                elif args.strategy == "random":
                    entry = frontier.pop(random_generator.randrange(len(frontier)))
                elif args.strategy == "novelty":
                    scored_entries = [novelty_components(candidate, parent_feedback) for candidate in frontier]
                    highest_score = max(score for score, _ in scored_entries)
                    tied_indexes = [
                        index for index, (score, _) in enumerate(scored_entries) if score == highest_score
                    ]
                    selected_index = tied_indexes[random_generator.randrange(len(tied_indexes))]
                    entry = frontier.pop(selected_index)
                    score, components = scored_entries[selected_index]
                    novelty_decisions.append({
                        "expansion": expansions_attempted + 1,
                        "path": entry["path"],
                        "priority_score": score,
                        "score_components": components
                    })
                elif args.strategy == "fp_guided":
                    frontier_entries = list(frontier)
                    scored_entries = [fp_guided_components(candidate, parent_feedback) for candidate in frontier_entries]
                    highest_score = max(score for score, _ in scored_entries)
                    tied_indexes = [
                        index for index, (score, _) in enumerate(scored_entries) if score == highest_score
                    ]
                    selected_index = tied_indexes[random_generator.randrange(len(tied_indexes))]
                    entry = frontier.pop(selected_index)
                    score, components = scored_entries[selected_index]
                    fp_guided_decisions.append({
                        "selection": expansions_attempted + 1,
                        "path": entry["path"],
                        "generic_novelty_score": components["generic_novelty_score"],
                        "distinct_parent_api_method_count": components["distinct_parent_api_method_count"],
                        "previous_event_positive_sibling_count": components["previous_event_positive_sibling_count"],
                        "api_feedback_bonus": components["api_feedback_bonus"],
                        "priority_score": score,
                        "previously_available_evidence": components["previously_available_evidence"],
                        "novelty_score_components": components["novelty_score_components"],
                        "frontier_priorities": [
                            {
                                "path": candidate["path"],
                                "generic_novelty_score": candidate_components["generic_novelty_score"],
                                "api_feedback_bonus": candidate_components["api_feedback_bonus"],
                                "priority_score": candidate_score
                            }
                            for candidate, (candidate_score, candidate_components) in zip(frontier_entries, scored_entries)
                        ]
                    })
                else:
                    if len(agent_decisions) >= 100:
                        error = "Agent call limit reached"
                        agent_errors.append(error)
                        errors.append({"path": None, "expansion": expansions_attempted, "error": error})
                        stop_reason = "agent_error"
                        break

                    remaining_budget = (
                        args.max_expansions - expansions_attempted
                        if args.max_expansions is not None
                        else args.max_states - len(states)
                    )
                    candidates = []

                    for candidate_index, candidate in enumerate(frontier):
                        feedback = parent_feedback.get(candidate["from_state"], {})
                        candidates.append({
                            "index": candidate_index,
                            "path": candidate["path"],
                            "last_action_text": candidate["action_text"],
                            "parent_heading": candidate["parent_heading"],
                            "depth": len(candidate["path"]),
                            "observed_api_methods": sorted(feedback.get("observed_api_methods", set())),
                            "parent_new_child_states": feedback.get("new_child_states", 0),
                            "parent_known_child_states": feedback.get("known_child_states", 0)
                        })

                    try:
                        decision = request_decision(agent_configuration, candidates, remaining_budget)
                    except RuntimeError as error:
                        agent_errors.append(str(error))
                        errors.append({
                            "path": None,
                            "expansion": expansions_attempted,
                            "error": str(error)
                        })
                        stop_reason = "agent_error"
                        break

                    entry = frontier.pop(decision["selected_candidate_index"])
                    decision["chosen_path"] = entry["path"]
                    agent_decisions.append(decision)
                    if args.headed:
                        print(f"Agent selected candidate {decision['selected_candidate_index']}: {entry['path']}")

                path = entry["path"]
                if args.headed:
                    print(f"Selected path: {path}")
                exploration_order.append(path)
                expansions_attempted += 1

                state, error, executed_transitions = explore_path(browser, monitor_script, args.url, path, args.headed)
                transitions_attempted += executed_transitions

                if error:
                    errors.append({
                        "path": path,
                        "expansion": expansions_attempted,
                        "transitions_executed": executed_transitions,
                        "error": error
                    })
                    continue

                if entry["from_state"] is not None:
                    transitions.append({
                        "from": entry["from_state"],
                        "action": entry["action"],
                        "to": state["id"]
                    })

                observation = {
                    "state_id": state["id"],
                    "path": path,
                    "events": state["events"],
                    "expansion": expansions_attempted,
                    "observed_at_seconds": time.perf_counter() - started_at
                }
                api_observations.append(observation)
                raw_replay_observations.append({
                    "state_id": state["id"],
                    "path": path,
                    "events": state["raw_replay_events"],
                    "attribution_complete": state["attribution_complete"],
                    "url": state["url"],
                    "document_id": state["document_id"]
                })
                navigation_observations.extend(state["navigation_observations"])

                if state["events"] and first_event_path is None:
                    first_event_path = path
                    first_event_expansion = expansions_attempted
                    time_to_first_event_seconds = time.perf_counter() - started_at

                if entry["from_state"] is not None:
                    feedback = parent_feedback[entry["from_state"]]

                    if state["id"] in discovered_ids:
                        feedback["known_child_states"] += 1
                    else:
                        feedback["new_child_states"] += 1

                    if state["events"]:
                        feedback["event_positive_sibling_paths"].add(tuple(path))

                if state["id"] in discovered_ids:
                    continue

                discovered_ids.add(state["id"])
                unique_api_observations.append(observation)
                states.append(state)
                states_expanded += 1
                candidate_transitions_discovered += len(state["buttons"])
                new_button_count = sum(button_id not in seen_button_ids for button_id in state["buttons"])
                seen_button_ids.update(state["buttons"])
                parent_feedback[state["id"]] = {
                    "new_child_states": 0,
                    "known_child_states": 0,
                    "observed_api_methods": {event["api"] for event in state["events"]},
                    "event_positive_sibling_paths": set()
                }

                if len(path) == args.max_depth:
                    continue

                for button_id in state["buttons"]:
                    next_path = path + [button_id]

                    if tuple(next_path) not in queued_paths and len(states) + len(frontier) < args.max_states:
                        frontier.append({
                            "path": next_path,
                            "from_state": state["id"],
                            "action": button_id,
                            "action_text": state["button_texts"].get(button_id, ""),
                            "parent_heading": state["heading"],
                            "parent_new_button_count": new_button_count,
                            "parent_button_count": len(state["buttons"])
                        })
                        queued_paths.add(tuple(next_path))
                        paths_queued += 1
        finally:
            browser.close()

    elapsed_seconds = time.perf_counter() - started_at
    api_events_observed = sum(len(observation["events"]) for observation in unique_api_observations)
    evidence = {
        "starting_url": args.url,
        "strategy": args.strategy,
        "seed": args.seed,
        "limits": {
            "max_depth": args.max_depth,
            "max_states": args.max_states,
            "max_expansions": args.max_expansions
        },
        "states": states,
        "transitions": transitions,
        "exploration_order": exploration_order,
        "novelty_decisions": novelty_decisions,
        "fp_guided_decisions": fp_guided_decisions,
        "agent_decisions": agent_decisions,
        "agent_errors": agent_errors,
        "agent_summary": {
            "model": None if agent_configuration is None else agent_configuration["model"],
            "successful_calls": len(agent_decisions),
            "failed_calls": len(agent_errors)
        },
        "api_observations": api_observations,
        "unique_api_observations": unique_api_observations,
        "raw_replay_observations": raw_replay_observations,
        "navigation_observations": navigation_observations,
        "errors": errors,
        "summary": {
            "states_discovered": len(states),
            "expansions_attempted": expansions_attempted,
            "states_expanded": states_expanded,
            "candidate_transitions_discovered": candidate_transitions_discovered,
            "paths_queued": paths_queued,
            "transitions_attempted": transitions_attempted,
            "action_transitions_attempted": transitions_attempted,
            "transitions_recorded": len(transitions),
            "api_events_recorded": api_events_observed,
            "api_events_observed": api_events_observed,
            "api_events": api_events_observed,
            "event_discovered": first_event_path is not None,
            "first_event_path": first_event_path,
            "first_event_expansion": first_event_expansion,
            "time_to_first_event_seconds": time_to_first_event_seconds,
            "elapsed_seconds": elapsed_seconds,
            "stop_reason": stop_reason,
            "errors_recorded": len(errors)
        }
    }
    output_path.write_text(json.dumps(evidence, indent=2) + "\n", encoding="utf-8")

    if args.strategy == "bfs":
        print("pCrawler - BFS Exploration")
    elif args.strategy == "random":
        print("pCrawler - Random Frontier Exploration")
    elif args.strategy == "novelty":
        print("pCrawler - Novelty-Guided Exploration")
    elif args.strategy == "fp_guided":
        print("pCrawler - Fingerprinting-Signal-Guided Exploration")
    else:
        print("pCrawler - LLM Exploration Agent")

    print()
    print(f"Starting URL: {args.url}")
    print(f"Seed: {args.seed}")

    for index, state in enumerate(states, start=1):
        print()
        print(f"State {index}: {state['heading']}")
        print(f"Path: {state['path']}")
        print(f"Canvas events: {len(state['events'])}")

    print()
    print(f"States discovered: {len(states)}")
    print(f"Expansions attempted: {expansions_attempted}")
    print(f"States expanded: {states_expanded}")
    print(f"Candidate transitions discovered: {candidate_transitions_discovered}")
    print(f"Executed transitions: {transitions_attempted}")
    print(f"Monitored API events: {api_events_observed}")
    print(f"Event discovered: {first_event_path is not None}")
    print(f"First event path: {first_event_path}")
    print(f"First event expansion: {first_event_expansion}")
    print(f"Time to first event: {time_to_first_event_seconds}")
    print(f"Elapsed wall-clock time: {elapsed_seconds:.3f} seconds")
    print(f"Stop reason: {stop_reason}")
    print(f"Evidence saved: {output_path}")


if __name__ == "__main__":
    main()
