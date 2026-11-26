import json
import subprocess
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright


ROOT = Path(__file__).resolve().parents[1]
URL = "http://127.0.0.1:8000/feedback-benchmark"
BFS_OUTPUT = "data/raw/feedback_benchmark_crawl.json"
FP_OUTPUT = "data/raw/feedback_benchmark_fp_guided.json"


def button_selector(button_id):
    return f"button[id={json.dumps(button_id)}]:visible"


def run_crawl(strategy, output):
    result = subprocess.run(
        [
            sys.executable,
            "scripts/crawl_journey.py",
            "--url",
            URL,
            "--output",
            output,
            "--max-depth",
            "3",
            "--max-states",
            "30",
            "--strategy",
            strategy,
            "--seed",
            "42"
        ],
        cwd=ROOT,
        text=True,
        capture_output=True
    )

    if result.returncode != 0:
        raise SystemExit(result.stderr or result.stdout)

    return json.loads((ROOT / output).read_text(encoding="utf-8"))


def webgl_available(path):
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        try:
            page = browser.new_page()
            page.goto(URL, wait_until="networkidle")

            for button_id in path:
                page.locator(button_selector(button_id)).click()

            return page.locator("#studioExportResult").text_content() != "WebGL unavailable"
        finally:
            browser.close()


def event_apis(events):
    return [event["api"] for event in events]


def verify_states(evidence, ground_truth, is_webgl_available):
    states = evidence["states"]
    states_by_heading = {state["heading"]: state for state in states}
    expected_states = ground_truth["states"]
    expected_headings = {state["heading"] for state in expected_states}
    expected_api_by_heading = {
        item["heading"]: item for item in ground_truth["api_observations"]
    }

    if len(states) != 17 or len({state["id"] for state in states}) != 17:
        raise SystemExit("Crawler did not discover 17 unique states")
    if set(states_by_heading) != expected_headings:
        raise SystemExit("Crawler did not discover the expected states")
    if evidence["errors"]:
        raise SystemExit("Crawler recorded unexpected errors")
    if evidence["summary"]["states_discovered"] != 17:
        raise SystemExit("Crawler state count is incorrect")

    for expected in expected_states:
        if states_by_heading[expected["heading"]]["path"] != expected["expected_path"]:
            raise SystemExit(f"Unexpected path for {expected['heading']}")

    for heading, expected in expected_api_by_heading.items():
        state = states_by_heading[heading]
        api_names = event_apis(state["events"])

        if state["path"] != expected["expected_trigger_path"]:
            raise SystemExit(f"Unexpected event path for {heading}")
        if heading == "Studio Export" and not is_webgl_available:
            if api_names:
                raise SystemExit("WebGL-unavailable export recorded an API event")
        elif api_names != [expected["expected_api"]] * expected["expected_relevant_api_calls"]:
            raise SystemExit(f"Unexpected events for {heading}")

    for state in states:
        if state["heading"] not in expected_api_by_heading and state["events"]:
            raise SystemExit(f"Unexpected newly attributed events for {state['heading']}")

    raw_events_by_path = {
        tuple(observation["path"]): observation["events"]
        for observation in evidence["raw_replay_observations"]
    }
    descendant_count = 0

    for state in states:
        path = state["path"]
        ancestor_events = [
            item for item in ground_truth["api_observations"]
            if len(path) > len(item["expected_trigger_path"])
            and path[:len(item["expected_trigger_path"])] == item["expected_trigger_path"]
        ]

        if ancestor_events:
            descendant_count += 1
            raw_apis = event_apis(raw_events_by_path[tuple(path)])

            for item in ancestor_events:
                if item["expected_api"] not in raw_apis:
                    raise SystemExit(f"Raw replay evidence omitted an ancestor event for {state['heading']}")

            if state["heading"] not in expected_api_by_heading and state["events"]:
                raise SystemExit(f"Ancestor event was attributed to {state['heading']}")

    if descendant_count == 0:
        raise SystemExit("Benchmark did not exercise ancestor event attribution")
    if len(evidence["api_observations"]) <= len(states):
        raise SystemExit("Benchmark did not exercise duplicate-state handling")
    if len(evidence["unique_api_observations"]) != 17:
        raise SystemExit("Unique observations do not match discovered states")

    return states_by_heading


def verify_fp_decisions(evidence, expected_api_by_heading):
    decisions = evidence["fp_guided_decisions"]
    observations = {
        tuple(item["path"]): item["events"]
        for item in evidence["api_observations"]
    }
    selections = {tuple(item["path"]): item["selection"] for item in decisions}

    if len(decisions) != evidence["summary"]["expansions_attempted"]:
        raise SystemExit("FP-Guided decisions do not match expansions")

    for decision in decisions:
        parent_methods = decision["previously_available_evidence"]["parent_observed_api_methods"]
        sibling_paths = decision["previously_available_evidence"]["event_positive_sibling_paths"]
        expected_bonus = (
            5 * decision["distinct_parent_api_method_count"]
            + 4 * decision["previous_event_positive_sibling_count"]
        )

        if decision["api_feedback_bonus"] != expected_bonus:
            raise SystemExit("FP-Guided feedback bonus is incorrect")
        if decision["priority_score"] != decision["generic_novelty_score"] + expected_bonus:
            raise SystemExit("FP-Guided priority score is incorrect")

        if parent_methods:
            parent_path = tuple(decision["path"][:-1])

            if selections[parent_path] >= decision["selection"]:
                raise SystemExit("FP-Guided used parent evidence before its expansion")
            if sorted(event_apis(observations[parent_path])) != parent_methods:
                raise SystemExit("FP-Guided parent evidence does not match attributed events")

        for sibling_path in sibling_paths:
            sibling_path = tuple(sibling_path)

            if selections[sibling_path] >= decision["selection"]:
                raise SystemExit("FP-Guided used future sibling feedback")
            if not observations[sibling_path]:
                raise SystemExit("FP-Guided recorded a non-positive sibling")

    for expected in ground_truth_api_paths(expected_api_by_heading):
        parent_path = tuple(expected["path"])
        api_name = expected["api"]
        child_decisions = [
            decision for decision in decisions
            if len(decision["path"]) == len(parent_path) + 1
            and tuple(decision["path"][:-1]) == parent_path
        ]

        if parent_path in {( "openCatalog", ), ( "openStudio", )}:
            if not child_decisions:
                raise SystemExit("FP-Guided did not expand an API-positive parent")
            for decision in child_decisions:
                if decision["distinct_parent_api_method_count"] != 1:
                    raise SystemExit("FP-Guided did not use parent API feedback")
                if decision["previously_available_evidence"]["parent_observed_api_methods"] != [api_name]:
                    raise SystemExit("FP-Guided used incorrect parent API feedback")


def ground_truth_api_paths(expected_api_by_heading):
    return [
        {"path": item["expected_trigger_path"], "api": item["expected_api"]}
        for item in expected_api_by_heading.values()
    ]


def main():
    crawler_source = (ROOT / "scripts" / "crawl_journey.py").read_text(encoding="utf-8")
    ground_truth = json.loads(
        (ROOT / "fixtures" / "feedback_benchmark_ground_truth.json").read_text(encoding="utf-8")
    )

    if "feedback_benchmark_ground_truth" in crawler_source or "openCatalog" in crawler_source:
        raise SystemExit("Crawler contains feedback-benchmark knowledge")

    export_path = next(
        item["expected_trigger_path"]
        for item in ground_truth["api_observations"]
        if item["heading"] == "Studio Export"
    )
    is_webgl_available = webgl_available(export_path)
    bfs_evidence = run_crawl("bfs", BFS_OUTPUT)
    fp_evidence = run_crawl("fp_guided", FP_OUTPUT)
    expected_api_by_heading = {
        item["heading"]: item for item in ground_truth["api_observations"]
    }

    bfs_states = verify_states(bfs_evidence, ground_truth, is_webgl_available)
    verify_states(fp_evidence, ground_truth, is_webgl_available)
    verify_fp_decisions(fp_evidence, expected_api_by_heading)

    print("Feedback benchmark check")
    print(f"States discovered: {len(bfs_states)}")
    print(f"API observations: {bfs_evidence['summary']['api_events']}")
    print(f"WebGL available: {is_webgl_available}")

    if not is_webgl_available:
        print("WebGL limitation: Studio Export could not issue a WebGL query")

    print(f"BFS evidence: {ROOT / BFS_OUTPUT}")
    print(f"FP-Guided evidence: {ROOT / FP_OUTPUT}")


if __name__ == "__main__":
    main()
