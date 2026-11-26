import inspect
import json
import subprocess
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

import crawl_journey


ROOT = Path(__file__).resolve().parents[1]
URL = "http://127.0.0.1:8000/research-store"
OUTPUT = "data/raw/research_store_fp_guided.json"
REPEAT_OUTPUT = "data/raw/research_store_fp_guided_repeat.json"


def button_selector(button_id):
    return f"button[id={json.dumps(button_id)}]:visible"


def run_crawl(output):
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
            "20",
            "--max-expansions",
            "20",
            "--strategy",
            "fp_guided",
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


def viewer_status(path):
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        try:
            page = browser.new_page()
            page.goto(URL, wait_until="networkidle")

            for button_id in path:
                page.locator(button_selector(button_id)).click()

            return page.locator("#viewerResult").text_content()
        finally:
            browser.close()


def feedback(methods=None, siblings=None):
    return {
        "parent": {
            "new_child_states": 0,
            "known_child_states": 0,
            "observed_api_methods": set(methods or []),
            "event_positive_sibling_paths": set(siblings or [])
        }
    }


def check_scoring():
    entry = {
        "path": ["candidate"],
        "from_state": "parent",
        "parent_new_button_count": 2,
        "parent_button_count": 3
    }
    generic_score, _ = crawl_journey.novelty_components(entry, feedback())
    no_feedback_score, no_feedback_components = crawl_journey.fp_guided_components(entry, feedback())
    one_api_score, one_api_components = crawl_journey.fp_guided_components(entry, feedback(["api.one"]))
    one_sibling_score, one_sibling_components = crawl_journey.fp_guided_components(
        entry,
        feedback(siblings=[("sibling",)])
    )
    repeated_sibling_score, repeated_sibling_components = crawl_journey.fp_guided_components(
        entry,
        feedback(siblings=[("sibling",), ("sibling",)])
    )
    future_feedback = feedback()
    before_future_score, before_future_components = crawl_journey.fp_guided_components(entry, future_feedback)
    future_feedback["parent"]["event_positive_sibling_paths"].add(("future",))
    after_future_score, _ = crawl_journey.fp_guided_components(entry, future_feedback)

    assert no_feedback_score == generic_score
    assert no_feedback_components["api_feedback_bonus"] == 0
    assert one_api_score == generic_score + 5
    assert one_api_components["distinct_parent_api_method_count"] == 1
    assert one_sibling_score == generic_score + 4
    assert one_sibling_components["previous_event_positive_sibling_count"] == 1
    assert repeated_sibling_score == generic_score + 4
    assert repeated_sibling_components["previous_event_positive_sibling_count"] == 1
    assert before_future_score == generic_score
    assert before_future_components["previous_event_positive_sibling_count"] == 0
    assert after_future_score == generic_score + 4


def main():
    ground_truth = json.loads((ROOT / "fixtures" / "research_store_ground_truth.json").read_text(encoding="utf-8"))
    crawler_source = (ROOT / "scripts" / "crawl_journey.py").read_text(encoding="utf-8")
    scoring_source = inspect.getsource(crawl_journey.fp_guided_components)

    if "research_store_ground_truth" in crawler_source or "Research " in scoring_source:
        raise SystemExit("Fingerprint-guided scoring uses benchmark-specific information")

    check_scoring()
    evidence = run_crawl(OUTPUT)
    repeated_evidence = run_crawl(REPEAT_OUTPUT)
    states = evidence["states"]
    states_by_heading = {state["heading"]: state for state in states}

    if evidence["strategy"] != "fp_guided" or evidence["seed"] != 42:
        raise SystemExit("Fingerprint-guided strategy metadata is incorrect")
    if len(states) != 11 or len({state["id"] for state in states}) != 11:
        raise SystemExit("Fingerprint-guided strategy did not discover 11 unique states")
    if evidence["summary"]["expansions_attempted"] > evidence["limits"]["max_expansions"]:
        raise SystemExit("Fingerprint-guided strategy exceeded the expansion limit")
    if any(len(state["path"]) > evidence["limits"]["max_depth"] for state in states):
        raise SystemExit("Fingerprint-guided strategy exceeded the depth limit")
    if evidence["errors"]:
        raise SystemExit("Fingerprint-guided strategy recorded exploration errors")
    if evidence["exploration_order"] != repeated_evidence["exploration_order"]:
        raise SystemExit("Fingerprint-guided strategy did not reproduce its exploration order")
    if len(evidence["fp_guided_decisions"]) != evidence["summary"]["expansions_attempted"]:
        raise SystemExit("Fingerprint-guided decisions do not match expansion attempts")

    for decision, path in zip(evidence["fp_guided_decisions"], evidence["exploration_order"]):
        evidence_used = decision["previously_available_evidence"]
        expected_bonus = (
            5 * decision["distinct_parent_api_method_count"]
            + 4 * decision["previous_event_positive_sibling_count"]
        )

        if decision["path"] != path:
            raise SystemExit("Fingerprint-guided decision path is incorrect")
        if decision["api_feedback_bonus"] != expected_bonus:
            raise SystemExit("Fingerprint-guided API bonus is incorrect")
        if decision["priority_score"] != decision["generic_novelty_score"] + expected_bonus:
            raise SystemExit("Fingerprint-guided priority is incorrect")
        if len(evidence_used["parent_observed_api_methods"]) != decision["distinct_parent_api_method_count"]:
            raise SystemExit("Fingerprint-guided parent API evidence is incorrect")
        if len(evidence_used["event_positive_sibling_paths"]) != decision["previous_event_positive_sibling_count"]:
            raise SystemExit("Fingerprint-guided sibling evidence is incorrect")
        if path in evidence_used["event_positive_sibling_paths"]:
            raise SystemExit("Fingerprint-guided decision used future sibling evidence")

    for expected_state in ground_truth["states"]:
        state = states_by_heading.get(expected_state["heading"])

        if state is None or state["path"] != expected_state["expected_path"]:
            raise SystemExit(f"Unexpected state result for {expected_state['heading']}")

    viewer_available = None

    for expected_api in ground_truth["api_observations"]:
        state = states_by_heading[expected_api["heading"]]
        matching_events = [event for event in state["events"] if event["api"] == expected_api["expected_api"]]

        if expected_api["heading"] == "Research Viewer Active":
            viewer_available = viewer_status(expected_api["expected_trigger_path"]) != "WebGL unavailable"

            if viewer_available and len(matching_events) != expected_api["expected_relevant_api_calls"]:
                raise SystemExit("Fingerprint-guided strategy did not record the WebGL event")
            if not viewer_available and matching_events:
                raise SystemExit("WebGL-unavailable Viewer recorded WebGL events")
        elif len(matching_events) != expected_api["expected_relevant_api_calls"]:
            raise SystemExit(f"Fingerprint-guided strategy did not record the expected event for {expected_api['heading']}")

    print("Fingerprint-guided strategy check")
    print(f"States discovered: {len(states)}")
    print(f"API events: {evidence['summary']['api_events']}")
    print(f"WebGL available: {viewer_available}")
    print(f"Evidence: {ROOT / OUTPUT}")


if __name__ == "__main__":
    main()
