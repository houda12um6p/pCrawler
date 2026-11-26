import json
import subprocess
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright


ROOT = Path(__file__).resolve().parents[1]
OUTPUT_DIRECTORY = ROOT / "data" / "raw" / "trigger_validation"
ATTRIBUTION_URL = "http://127.0.0.1:8000/attribution"
TO_DATA_URL = "HTMLCanvasElement.prototype.toDataURL"
GET_IMAGE_DATA = "CanvasRenderingContext2D.prototype.getImageData"
WEBGL_GET_PARAMETER = "WebGLRenderingContext.prototype.getParameter"


def button_selector(button_id):
    return f"button[id={json.dumps(button_id)}]:visible"


def run_validation(name, url, path, api_name):
    output = OUTPUT_DIRECTORY / f"{name}.json"
    result = subprocess.run(
        [
            sys.executable,
            "scripts/validate_trigger.py",
            "--url",
            url,
            "--path",
            json.dumps(path),
            "--api",
            api_name,
            "--runs",
            "5",
            "--output",
            str(output)
        ],
        cwd=ROOT,
        text=True,
        capture_output=True
    )

    if result.returncode != 0:
        raise SystemExit(result.stderr or result.stdout)

    return json.loads(output.read_text(encoding="utf-8"))


def webgl_available(url, path):
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        try:
            page = browser.new_page()
            page.goto(url, wait_until="networkidle")

            for button_id in path:
                page.locator(button_selector(button_id)).click()

            return page.locator("#viewerResult").text_content() != "WebGL unavailable"
        finally:
            browser.close()


def event_apis(events):
    return [event["api"] for event in events]


def verify_summary(report):
    completed_trials = [trial for trial in report["trials"] if trial["complete"]]
    summary = report["summary"]

    if report["requested_runs"] != 5 or len(report["trials"]) != 5:
        raise SystemExit("Validator did not run five trials")
    if not report["browser_configuration"]["fresh_context_per_condition"]:
        raise SystemExit("Validator did not record fresh contexts")
    if summary["completed_trials"] != len(completed_trials):
        raise SystemExit("Completed trial count is incorrect")
    if summary["incomplete_trials"] != len(report["trials"]) - len(completed_trials):
        raise SystemExit("Incomplete trial count is incorrect")
    if summary["full_path_target_trials"] != sum(
        bool(trial["full_path"]["final_target_events"]) for trial in completed_trials
    ):
        raise SystemExit("Full-path summary count is incorrect")
    if summary["prefix_control_target_trials"] != sum(
        bool(trial["prefix_control"]["control_target_events"]) for trial in completed_trials
    ):
        raise SystemExit("Prefix-control summary count is incorrect")
    if summary["no_action_control_target_trials"] != sum(
        bool(trial["no_action_control"]["target_events"]) for trial in completed_trials
    ):
        raise SystemExit("No-action summary count is incorrect")

    for trial in report["trials"]:
        if not all(trial[condition]["complete"] for condition in ["full_path", "prefix_control", "no_action_control"]):
            raise SystemExit("Controlled fixture produced an incomplete trial")
        if trial["no_action_control"]["observation_duration_milliseconds"] != (
            report["observation_interval_milliseconds"] * len(report["interaction_path"])
        ):
            raise SystemExit("No-action control duration is incorrect")


def verify_positive(report, expected_api):
    verify_summary(report)

    if report["summary"]["assessment"] != "reproducible_action_associated":
        raise SystemExit("Positive trigger did not receive the expected assessment")
    if (
        report["summary"]["full_path_target_trials"] != 5
        or report["summary"]["prefix_control_target_trials"] != 0
        or report["summary"]["no_action_control_target_trials"] != 0
    ):
        raise SystemExit("Positive trigger counts are incorrect")

    for trial in report["trials"]:
        if event_apis(trial["full_path"]["final_action_events"]) != [expected_api]:
            raise SystemExit("Positive trigger final-action evidence is incorrect")


def main():
    OUTPUT_DIRECTORY.mkdir(parents=True, exist_ok=True)
    panel = run_validation("attribution_panel", ATTRIBUTION_URL, ["openPanel"], TO_DATA_URL)
    analysis = run_validation(
        "attribution_analysis",
        ATTRIBUTION_URL,
        ["openPanel", "openAnalysis"],
        GET_IMAGE_DATA
    )
    ancestor = run_validation(
        "attribution_ancestor_control",
        ATTRIBUTION_URL,
        ["openPanel", "openDetails"],
        TO_DATA_URL
    )
    ground_truth = json.loads(
        (ROOT / "fixtures" / "research_store_ground_truth.json").read_text(encoding="utf-8")
    )
    viewer = next(
        item for item in ground_truth["api_observations"]
        if item["expected_api"] == WEBGL_GET_PARAMETER
    )
    viewer_url = f"http://127.0.0.1:8000{ground_truth['url_path']}"
    viewer_report = run_validation(
        "research_store_webgl",
        viewer_url,
        viewer["expected_trigger_path"],
        WEBGL_GET_PARAMETER
    )

    verify_positive(panel, TO_DATA_URL)
    verify_positive(analysis, GET_IMAGE_DATA)
    verify_summary(ancestor)

    if ancestor["summary"]["assessment"] != "not_reproduced":
        raise SystemExit("Ancestor event was incorrectly treated as a final-action trigger")
    if ancestor["summary"]["full_path_target_trials"] != 0:
        raise SystemExit("Ancestor target was incorrectly counted after the final action")
    if ancestor["summary"]["prefix_control_target_trials"] != 0:
        raise SystemExit("Prefix control interval recorded an unexpected target")
    if ancestor["summary"]["no_action_control_target_trials"] != 0:
        raise SystemExit("No-action control recorded an unexpected target")

    for trial in ancestor["trials"]:
        if event_apis(trial["full_path"]["action_trace"][0]["events"]) != [TO_DATA_URL]:
            raise SystemExit("Ancestor event is missing from the first replay action")
        if trial["full_path"]["final_action_events"]:
            raise SystemExit("Ancestor event appeared in the final-action interval")

    for trial in analysis["trials"]:
        if event_apis(trial["full_path"]["action_trace"][0]["events"]) != [TO_DATA_URL]:
            raise SystemExit("Analysis replay lost the Panel event")
        if event_apis(trial["full_path"]["final_action_events"]) != [GET_IMAGE_DATA]:
            raise SystemExit("Analysis final action is not separated from the Panel event")
        if event_apis(trial["full_path"]["raw_replay_events"]) != [TO_DATA_URL, GET_IMAGE_DATA]:
            raise SystemExit("Analysis raw replay evidence is incorrect")

    is_webgl_available = webgl_available(viewer_url, viewer["expected_trigger_path"])
    verify_summary(viewer_report)

    if is_webgl_available:
        verify_positive(viewer_report, WEBGL_GET_PARAMETER)
    elif viewer_report["summary"]["full_path_target_trials"] != 0:
        raise SystemExit("WebGL-unavailable browser recorded a WebGL target")

    print("Trigger validation check")
    print(f"Panel: {panel['summary']['assessment']}")
    print(f"Analysis: {analysis['summary']['assessment']}")
    print(f"Ancestor control: {ancestor['summary']['assessment']}")
    print(f"WebGL available: {is_webgl_available}")
    print(f"WebGL: {viewer_report['summary']['assessment']}")

    if not is_webgl_available:
        print("WebGL limitation: WebGL target could not be reproduced in this environment")

    print(f"Evidence: {OUTPUT_DIRECTORY}")


if __name__ == "__main__":
    main()
