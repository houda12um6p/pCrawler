import json
import subprocess
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright


ROOT = Path(__file__).resolve().parents[1]
URL = "http://127.0.0.1:8000/research-store"
OUTPUT = "data/raw/research_store_crawl.json"


def button_selector(button_id):
    return f"button[id={json.dumps(button_id)}]:visible"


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
    result = subprocess.run(
        [
            sys.executable,
            "scripts/crawl_journey.py",
            "--url",
            URL,
            "--output",
            OUTPUT,
            "--max-depth",
            "3",
            "--max-states",
            "20"
        ],
        cwd=ROOT,
        text=True,
        capture_output=True
    )

    if result.returncode != 0:
        raise SystemExit(result.stderr or result.stdout)

    evidence = json.loads((ROOT / OUTPUT).read_text(encoding="utf-8"))
    states = evidence["states"]
    states_by_heading = {state["heading"]: state for state in states}
    expected_headings = {state["heading"] for state in ground_truth["states"]}

    if len(states) != 11 or len({state["id"] for state in states}) != 11:
        raise SystemExit("Crawler did not discover 11 unique states")
    if set(states_by_heading) != expected_headings:
        raise SystemExit("Crawler did not discover the expected headings")
    if evidence["errors"]:
        raise SystemExit("Crawler recorded exploration errors")

    for expected_state in ground_truth["states"]:
        state = states_by_heading[expected_state["heading"]]

        if state["path"] != expected_state["expected_path"]:
            raise SystemExit(f"Unexpected path for {expected_state['heading']}")

    api_headings = set()
    webgl_available = None

    for expected_api in ground_truth["api_observations"]:
        heading = expected_api["heading"]
        state = states_by_heading[heading]
        matching_events = [event for event in state["events"] if event["api"] == expected_api["expected_api"]]
        api_headings.add(heading)

        if state["path"] != expected_api["expected_trigger_path"]:
            raise SystemExit(f"Unexpected API trigger path for {heading}")

        if heading == "Research Viewer Active":
            webgl_available = viewer_status(expected_api["expected_trigger_path"]) != "WebGL unavailable"

            if webgl_available and len(matching_events) != expected_api["expected_relevant_api_calls"]:
                raise SystemExit("Activated Viewer did not record one WebGL event")
            if not webgl_available and matching_events:
                raise SystemExit("WebGL-unavailable Viewer recorded WebGL events")
        elif len(matching_events) != expected_api["expected_relevant_api_calls"]:
            raise SystemExit(f"Unexpected API event count for {heading}")

    for state in states:
        if state["heading"] not in api_headings and state["events"]:
            raise SystemExit(f"Unexpected API events for {state['heading']}")

    comparison_events = len(states_by_heading["Research Comparison"]["events"])
    drawing_events = len(states_by_heading["Research Drawing Demo"]["events"])
    viewer_events = len(states_by_heading["Research Viewer Active"]["events"])

    print("Research store check")
    print(f"States discovered: {len(states)}")
    print(f"Comparison events: {comparison_events}")
    print(f"Drawing events: {drawing_events}")
    print(f"Viewer events: {viewer_events}")
    print(f"WebGL available: {webgl_available}")
    print(f"Evidence: {ROOT / OUTPUT}")


if __name__ == "__main__":
    main()
