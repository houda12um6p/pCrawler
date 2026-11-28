import json
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
URL = "http://127.0.0.1:8000"
TO_DATA_URL = "HTMLCanvasElement.prototype.toDataURL"
OUTPUT_DIRECTORY = "data/raw/validator_navigation_menu"


def run(arguments):
    return subprocess.run(
        [sys.executable, *arguments],
        cwd=ROOT,
        text=True,
        capture_output=True
    )


def crawl(url, name, prefixes=None):
    output = f"{OUTPUT_DIRECTORY}/{name}_crawl.json"
    arguments = [
        "scripts/crawl_journey.py",
        "--url", url,
        "--max-depth", "3",
        "--max-states", "10",
        "--max-expansions", "10",
        "--output", output
    ]
    for prefix in prefixes or []:
        arguments.extend(["--allow-link-prefix", prefix])
    result = run(arguments)
    if result.returncode != 0:
        raise SystemExit(result.stderr or result.stdout)
    return json.loads((ROOT / output).read_text(encoding="utf-8"))


def validate(url, path, name, prefixes=None, runs=5):
    output = f"{OUTPUT_DIRECTORY}/{name}.json"
    arguments = [
        "scripts/validate_trigger.py",
        "--url", url,
        "--path", json.dumps(path),
        "--api", TO_DATA_URL,
        "--runs", str(runs),
        "--output", output
    ]
    for prefix in prefixes or []:
        arguments.extend(["--allow-link-prefix", prefix])
    result = run(arguments)
    if result.returncode != 0:
        raise SystemExit(result.stderr or result.stdout)
    return json.loads((ROOT / output).read_text(encoding="utf-8"))


def action(state, prefix):
    return next(item for item in state["buttons"] if item.startswith(prefix))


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
        raise SystemExit(f"{name} did not reproduce the expected association")


def incomplete(report, reason):
    if report["summary"]["completed_trials"] != 0 or report["summary"]["incomplete_trials"] != 1:
        raise SystemExit("Incomplete navigation result was counted as a completed observation")
    if report["summary"]["assessment"] != "inconclusive":
        raise SystemExit("Incomplete navigation result was not inconclusive")
    if report["trials"][0]["full_path"]["incomplete_reason"] != reason:
        raise SystemExit("Incorrect incomplete navigation reason")


def main():
    interaction = crawl(f"{URL}/interaction-surface", "interaction_surface")
    interaction_states = {state["heading"]: state for state in interaction["states"]}
    product_link = action(interaction_states["Interaction Surface Home"], "link:")
    details_button = action(interaction_states["Interaction Products"], "button-name:")
    link_prefix = validate(
        f"{URL}/interaction-surface",
        [product_link, details_button, "runCanvas"],
        "safe_link_prefix"
    )
    unauthorized = validate(
        f"{URL}/interaction-surface",
        ['link:{"name":"Allowed Information","url":"http://127.0.0.1:8000/interaction-surface/allowed-info"}'],
        "unauthorized_link",
        runs=1
    )

    menu = crawl(f"{URL}/menu-flow", "menu_flow")
    menu_state = next(state for state in menu["states"] if state["path"] == ["openOptions"])
    menu_button = action(menu_state, "menu-button:")
    menu_button_report = validate(
        f"{URL}/menu-flow",
        ["openOptions", menu_button],
        "safe_menu_button"
    )

    menu_allowlisted = crawl(f"{URL}/menu-flow", "menu_flow_allowlisted", ["/menu-flow/info"])
    menu_allowlisted_state = next(state for state in menu_allowlisted["states"] if state["path"] == ["openOptions"])
    menu_link = action(menu_allowlisted_state, "menu-link:")
    menu_link_report = validate(
        f"{URL}/menu-flow",
        ["openOptions", menu_link, "runInformationCanvas"],
        "safe_menu_link",
        ["/menu-flow/info"]
    )
    unauthorized_menu_link = validate(
        f"{URL}/menu-flow",
        ["openOptions", menu_link, "runInformationCanvas"],
        "unauthorized_menu_link",
        runs=1
    )

    navigation = validate(
        f"{URL}/validator-navigation",
        ['link:{"name":"Open Navigation Observation","url":"http://127.0.0.1:8000/validator-navigation/observed"}'],
        "final_navigation",
        runs=1
    )
    changed = validate(
        f"{URL}/interaction-surface",
        ['link:{"name":"Browse Products","url":"http://127.0.0.1:8000/interaction-surface/changed"}'],
        "changed_link",
        runs=1
    )

    reproducible(link_prefix, "Safe link prefix")
    reproducible(menu_button_report, "Safe menu button")
    reproducible(menu_link_report, "Safe menu link")
    incomplete(unauthorized, "action_replay_failure")
    incomplete(unauthorized_menu_link, "action_replay_failure")
    incomplete(navigation, "document_navigation")
    incomplete(changed, "action_replay_failure")

    for report in [link_prefix, menu_link_report]:
        for trial in report["trials"]:
            navigation_trace = next(entry for entry in trial["full_path"]["action_trace"] if entry["document_changed"])
            if navigation_trace["events"]:
                raise SystemExit("Navigation-load events leaked into final-action attribution")
            if trial["prefix_control"]["control_target_events"] or trial["no_action_control"]["target_events"]:
                raise SystemExit("A control condition reported the final target event")

    for trial in navigation["trials"]:
        full_path = trial["full_path"]
        if full_path["final_target_events"] or [event["api"] for event in full_path["action_trace"][-1]["navigation_load_events"]] != [TO_DATA_URL]:
            raise SystemExit("Final navigation observation was attributed to the clicked link")

    if menu_link_report["allowed_link_prefixes"] != ["/menu-flow/info"]:
        raise SystemExit("Validator did not record the link allowlist")
    if any(report["browser_configuration"]["permitted_origin"] != URL for report in [link_prefix, menu_button_report, menu_link_report]):
        raise SystemExit("Validator origin scope changed")

    invalid_prefix = run([
        "scripts/validate_trigger.py",
        "--url", f"{URL}/interaction-surface",
        "--path", json.dumps([product_link]),
        "--api", TO_DATA_URL,
        "--output", f"{OUTPUT_DIRECTORY}/invalid_prefix.json",
        "--allow-link-prefix", "/"
    ])
    if invalid_prefix.returncode == 0 or "Link prefixes" not in (invalid_prefix.stdout + invalid_prefix.stderr):
        raise SystemExit("Validator accepted an unsafe link prefix")

    print("Validator navigation and menu check")
    print(f"Safe link prefix full-path trials: {link_prefix['summary']['full_path_target_trials']}")
    print(f"Safe menu button full-path trials: {menu_button_report['summary']['full_path_target_trials']}")
    print(f"Safe menu link full-path trials: {menu_link_report['summary']['full_path_target_trials']}")
    print(f"Final navigation assessment: {navigation['summary']['assessment']}")
    print(f"Evidence: {ROOT / OUTPUT_DIRECTORY}")


if __name__ == "__main__":
    main()
