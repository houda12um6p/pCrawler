import json
import subprocess
import sys
import threading
from pathlib import Path

from werkzeug.serving import make_server


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "fixtures"))

from app import app


DEFAULT_URL = "http://127.0.0.1:8000/attribution"
ALTERNATE_ORIGIN = "http://127.0.0.1:9002"
ALTERNATE_URL = f"{ALTERNATE_ORIGIN}/validator-portability"
TO_DATA_URL = "HTMLCanvasElement.prototype.toDataURL"
GET_IMAGE_DATA = "CanvasRenderingContext2D.prototype.getImageData"


def command(arguments):
    return subprocess.run(
        [sys.executable, "scripts/validate_trigger.py", *arguments],
        cwd=ROOT,
        text=True,
        capture_output=True
    )


def validate(url, path, api_name, output, origin=None, runs=5):
    arguments = [
        "--url", url,
        "--path", json.dumps(path),
        "--api", api_name,
        "--runs", str(runs),
        "--output", output
    ]
    if origin:
        arguments.extend(["--authorized-origin", origin, "--confirm-authorization"])
    result = command(arguments)
    if result.returncode != 0:
        raise SystemExit(result.stderr or result.stdout)
    return json.loads((ROOT / output).read_text(encoding="utf-8"))


def crawl_alternate(output):
    result = subprocess.run([
        sys.executable,
        "scripts/crawl_journey.py",
        "--url", ALTERNATE_URL,
        "--authorized-origin", ALTERNATE_ORIGIN,
        "--confirm-authorization",
        "--max-depth", "2",
        "--max-states", "10",
        "--max-expansions", "5",
        "--output", output
    ], cwd=ROOT, text=True, capture_output=True)
    if result.returncode != 0:
        raise SystemExit(result.stderr or result.stdout)
    return json.loads((ROOT / output).read_text(encoding="utf-8"))


def rejected(arguments, message):
    result = command(arguments)
    if result.returncode == 0 or message not in (result.stdout + result.stderr):
        raise SystemExit("Validator accepted an unsafe scope")


def main():
    default = validate(
        DEFAULT_URL,
        ["openPanel"],
        TO_DATA_URL,
        "data/raw/validator_portability/default_port.json",
        runs=1
    )
    if default["browser_configuration"]["permitted_origin"] != "http://127.0.0.1:8000":
        raise SystemExit("Default validator origin changed")
    if default["summary"]["full_path_target_trials"] != 1:
        raise SystemExit("Default port-8000 validation changed")

    rejected([
        "--url", ALTERNATE_URL,
        "--path", '["openValidatorPanel", "runValidatorCanvas"]',
        "--api", TO_DATA_URL,
        "--output", "data/raw/validator_portability/rejected.json"
    ], "Non-default targets")
    rejected([
        "--url", ALTERNATE_URL,
        "--authorized-origin", "http://127.0.0.1:9003",
        "--confirm-authorization",
        "--path", '["openValidatorPanel", "runValidatorCanvas"]',
        "--api", TO_DATA_URL,
        "--output", "data/raw/validator_portability/rejected_mismatch.json"
    ], "exactly match")
    rejected([
        "--url", "https://authorized.example/",
        "--authorized-origin", "https://authorized.example",
        "--confirm-authorization",
        "--path", '["openValidatorPanel"]',
        "--api", TO_DATA_URL,
        "--output", "data/raw/validator_portability/rejected_public.json"
    ], "only http://127.0.0.1")
    rejected([
        "--url", "http://192.168.1.10/",
        "--authorized-origin", "http://192.168.1.10",
        "--confirm-authorization",
        "--path", '["openValidatorPanel"]',
        "--api", TO_DATA_URL,
        "--output", "data/raw/validator_portability/rejected_private.json"
    ], "only http://127.0.0.1")

    server = make_server("127.0.0.1", 9002, app)
    thread = threading.Thread(target=server.serve_forever)
    thread.start()

    try:
        crawl = crawl_alternate("data/raw/validator_portability/alternate_crawl.json")
        canvas_state = next(
            state for state in crawl["states"]
            if [event["api"] for event in state["events"]] == [TO_DATA_URL]
        )
        report = validate(
            ALTERNATE_URL,
            canvas_state["path"],
            TO_DATA_URL,
            "data/raw/validator_portability/alternate_validation.json",
            ALTERNATE_ORIGIN
        )
        failed = validate(
            ALTERNATE_URL,
            ["openValidatorPanel", "missingValidatorButton"],
            TO_DATA_URL,
            "data/raw/validator_portability/failed_replay.json",
            ALTERNATE_ORIGIN,
            runs=1
        )
    finally:
        server.shutdown()
        server.server_close()
        thread.join()

    if crawl["network_configuration"]["permitted_origin"] != ALTERNATE_ORIGIN:
        raise SystemExit("Alternate crawl did not use the configured origin")
    if not any(request["reason"] == "origin_not_allowed" and request["port"] == 8000 for request in crawl["blocked_requests"]):
        raise SystemExit("Alternate crawl reached the default origin")
    if report["browser_configuration"]["permitted_origin"] != ALTERNATE_ORIGIN:
        raise SystemExit("Validator did not use the configured origin")
    if report["browser_configuration"]["navigation_wait"] != "domcontentloaded":
        raise SystemExit("Validator did not use bounded readiness")
    if report["summary"] != {
        "full_path_target_trials": 5,
        "prefix_control_target_trials": 0,
        "no_action_control_target_trials": 0,
        "completed_trials": 5,
        "incomplete_trials": 0,
        "assessment": "reproducible_action_associated"
    }:
        raise SystemExit("Alternate validation summary is incorrect")
    if not all(
        [event["api"] for event in trial["full_path"]["initial_load_events"]] == [GET_IMAGE_DATA]
        and [event["api"] for event in trial["full_path"]["final_action_events"]] == [TO_DATA_URL]
        and not trial["prefix_control"]["control_target_events"]
        and not trial["no_action_control"]["target_events"]
        for trial in report["trials"]
    ):
        raise SystemExit("Validator attribution controls are incorrect")
    if not all(
        any(request["reason"] == "origin_not_allowed" and request["port"] == 8000 for request in condition["blocked_requests"])
        for trial in report["trials"]
        for condition in [trial["full_path"], trial["prefix_control"], trial["no_action_control"]]
    ):
        raise SystemExit("Network restriction was not installed in every validation context")
    if failed["summary"]["incomplete_trials"] != 1 or failed["summary"]["assessment"] != "inconclusive":
        raise SystemExit("Failed replay was treated as a negative validation")
    if failed["trials"][0]["full_path"]["incomplete_reason"] != "action_replay_failure":
        raise SystemExit("Failed replay reason is incorrect")

    print("Validator scope check")
    print(f"Default full-path trials: {default['summary']['full_path_target_trials']}")
    print(f"Alternate full-path trials: {report['summary']['full_path_target_trials']}")
    print(f"Alternate prefix trials: {report['summary']['prefix_control_target_trials']}")
    print(f"Alternate no-action trials: {report['summary']['no_action_control_target_trials']}")
    print(f"Alternate assessment: {report['summary']['assessment']}")


if __name__ == "__main__":
    main()
