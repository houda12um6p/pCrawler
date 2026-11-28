import json
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
URL = "http://127.0.0.1:8000"
TO_DATA_URL = "HTMLCanvasElement.prototype.toDataURL"
OUTPUT_DIRECTORY = "data/raw/validator_action_paths"


def run(arguments):
    return subprocess.run(
        [sys.executable, *arguments],
        cwd=ROOT,
        text=True,
        capture_output=True
    )


def validate(url, path, api_name, name, runs=5):
    output = f"{OUTPUT_DIRECTORY}/{name}.json"
    result = run([
        "scripts/validate_trigger.py",
        "--url", url,
        "--path", json.dumps(path),
        "--api", api_name,
        "--runs", str(runs),
        "--output", output
    ])
    if result.returncode != 0:
        raise SystemExit(result.stderr or result.stdout)
    return json.loads((ROOT / output).read_text(encoding="utf-8"))


def crawl_dynamic_panels():
    output = f"{OUTPUT_DIRECTORY}/dynamic_panels_crawl.json"
    result = run([
        "scripts/crawl_journey.py",
        "--url", f"{URL}/dynamic-panels",
        "--strategy", "bfs",
        "--max-depth", "3",
        "--max-states", "10",
        "--max-expansions", "10",
        "--output", output
    ])
    if result.returncode != 0:
        raise SystemExit(result.stderr or result.stdout)
    return json.loads((ROOT / output).read_text(encoding="utf-8"))


def reproducible(report, name):
    expected = {
        "full_path_target_trials": 5,
        "prefix_control_target_trials": 0,
        "no_action_control_target_trials": 0,
        "completed_trials": 5,
        "incomplete_trials": 0,
        "assessment": "reproducible_action_associated"
    }
    if report["summary"] != expected:
        raise SystemExit(f"{name} validation did not reproduce the expected action association")


def incomplete(report, reason):
    if report["summary"]["incomplete_trials"] != 1 or report["summary"]["assessment"] != "inconclusive":
        raise SystemExit("Incomplete validation was treated as a negative result")
    if report["trials"][0]["full_path"]["incomplete_reason"] != reason:
        raise SystemExit("Unexpected incomplete validation reason")


def main():
    crawl = crawl_dynamic_panels()
    technical = next(
        state for state in crawl["states"]
        if [event["api"] for event in state["events"]] == [TO_DATA_URL]
    )
    if technical["path"] != ["tab:Specifications", "details:Technical Information"]:
        raise SystemExit("Dynamic-panels Canvas path changed")

    no_id = validate(
        f"{URL}/dialog-flow",
        ["openPreview", "button-name:View Technical Details"],
        TO_DATA_URL,
        "no_id_button"
    )
    dynamic = validate(
        f"{URL}/dynamic-panels",
        technical["path"],
        TO_DATA_URL,
        "dynamic_panels"
    )
    dismissal = validate(
        f"{URL}/overlay-flow",
        ["button-name:Dismiss Welcome Dialog", "runOverlayCanvas"],
        TO_DATA_URL,
        "modal_dismissal"
    )
    missing = validate(
        f"{URL}/dynamic-panels",
        ["button-name:Missing Action"],
        TO_DATA_URL,
        "missing_action",
        runs=1
    )
    reproducible(no_id, "No-ID button")
    reproducible(dynamic, "Tab and details")
    reproducible(dismissal, "Modal dismissal")
    incomplete(missing, "action_replay_failure")

    for report in [no_id, dynamic, dismissal]:
        if any(trial["prefix_control"]["control_target_events"] for trial in report["trials"]):
            raise SystemExit("An earlier event was attributed to the final action")
        if any(trial["no_action_control"]["target_events"] for trial in report["trials"]):
            raise SystemExit("A no-action control reported the target event")
        if report["browser_configuration"]["permitted_origin"] != URL:
            raise SystemExit("Validator scope changed")

    print("Validator action paths check")
    print(f"No-ID button full-path trials: {no_id['summary']['full_path_target_trials']}")
    print(f"Tab and details full-path trials: {dynamic['summary']['full_path_target_trials']}")
    print(f"Modal dismissal full-path trials: {dismissal['summary']['full_path_target_trials']}")
    print(f"Evidence: {ROOT / OUTPUT_DIRECTORY}")


if __name__ == "__main__":
    main()
