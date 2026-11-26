import inspect
import json
import subprocess
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

import crawl_journey


ROOT = Path(__file__).resolve().parents[1]
URL = "http://127.0.0.1:8000/research-store"
OUTPUT = "data/raw/research_store_novelty.json"
REPEAT_OUTPUT = "data/raw/research_store_novelty_repeat.json"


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
            "novelty",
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


def main():
    ground_truth = json.loads((ROOT / "fixtures" / "research_store_ground_truth.json").read_text(encoding="utf-8"))
    crawler_source = (ROOT / "scripts" / "crawl_journey.py").read_text(encoding="utf-8")
    scoring_source = inspect.getsource(crawl_journey.novelty_components)

    if "research_store_ground_truth" in crawler_source or "Canvas" in scoring_source or "WebGL" in scoring_source or "events" in scoring_source:
        raise SystemExit("Novelty scoring uses disallowed information")

    evidence = run_crawl(OUTPUT)
    repeated_evidence = run_crawl(REPEAT_OUTPUT)
    states = evidence["states"]
    states_by_heading = {state["heading"]: state for state in states}

    if evidence["strategy"] != "novelty" or evidence["seed"] != 42:
        raise SystemExit("Novelty strategy metadata is incorrect")
    if len(states) != 11 or len({state["id"] for state in states}) != 11:
        raise SystemExit("Novelty strategy did not discover 11 unique states")
    if evidence["summary"]["expansions_attempted"] > evidence["limits"]["max_expansions"]:
        raise SystemExit("Novelty strategy exceeded the expansion limit")
    if evidence["errors"]:
        raise SystemExit("Novelty strategy recorded exploration errors")
    if evidence["exploration_order"] != repeated_evidence["exploration_order"]:
        raise SystemExit("Novelty strategy did not reproduce its exploration order")
    if len(evidence["novelty_decisions"]) != evidence["summary"]["expansions_attempted"]:
        raise SystemExit("Novelty decisions do not match expansion attempts")

    for decision, path in zip(evidence["novelty_decisions"], evidence["exploration_order"]):
        components = decision["score_components"]
        score = (
            3 * components["new_parent_button_ids"]
            + components["parent_button_count"]
            + 2 * components["parent_new_child_states"]
            - 2 * components["parent_known_child_states"]
            - components["path_depth"]
        )

        if decision["path"] != path or decision["priority_score"] != score:
            raise SystemExit("Novelty decision score is incorrect")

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
                raise SystemExit("Novelty strategy did not record the WebGL event")
            if not viewer_available and matching_events:
                raise SystemExit("WebGL-unavailable Viewer recorded WebGL events")
        elif len(matching_events) != expected_api["expected_relevant_api_calls"]:
            raise SystemExit(f"Novelty strategy did not record the expected event for {expected_api['heading']}")

    print("Novelty strategy check")
    print(f"States discovered: {len(states)}")
    print(f"API events: {evidence['summary']['api_events']}")
    print(f"WebGL available: {viewer_available}")
    print(f"Evidence: {ROOT / OUTPUT}")


if __name__ == "__main__":
    main()
