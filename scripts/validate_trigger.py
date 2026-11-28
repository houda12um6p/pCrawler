import argparse
import json
from pathlib import Path
import sys

from playwright.sync_api import sync_playwright


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from network_safety import configured_origin, install_network_restriction, parsed_origin, permitted_request
from scripts.crawl_journey import NAVIGATION_TIMEOUT_MILLISECONDS, OBSERVATION_MILLISECONDS, PAGE_RENDER_MILLISECONDS, action_locator, document_ready, normalize_link_prefix


def parse_arguments():
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", required=True)
    parser.add_argument("--path", required=True)
    parser.add_argument("--api", required=True)
    parser.add_argument("--runs", type=int, default=5)
    parser.add_argument("--output", required=True)
    parser.add_argument("--authorized-origin")
    parser.add_argument("--confirm-authorization", action="store_true")
    parser.add_argument("--allow-link-prefix", action="append", default=[])
    parser.add_argument("--navigation-wait", choices=["domcontentloaded", "load", "networkidle"], default="domcontentloaded")
    return parser.parse_args()


def validate_arguments(args):
    if args.runs < 1:
        raise SystemExit("Runs must be positive")

    target_origin = parsed_origin(args.url)
    authorized_origin = parsed_origin(args.authorized_origin, origin_only=True) if args.authorized_origin else None
    if target_origin is None:
        raise SystemExit("Validator target URL must use a complete HTTP or HTTPS origin without credentials")
    if target_origin[0] != "http" or target_origin[1] != "127.0.0.1":
        raise SystemExit("Validator supports only http://127.0.0.1 loopback origins")
    if args.authorized_origin and (authorized_origin is None or authorized_origin[0] != "http" or authorized_origin[1] != "127.0.0.1"):
        raise SystemExit("Validator supports only http://127.0.0.1 loopback origins")

    try:
        args.authorized_origin = configured_origin(args.url, args.authorized_origin, args.confirm_authorization)
    except ValueError as error:
        raise SystemExit(str(error)) from error

    authorized_origin = parsed_origin(args.authorized_origin, origin_only=True)
    if target_origin is None or authorized_origin is None or target_origin != authorized_origin:
        raise SystemExit("Validator target URL and authorized origin must exactly match")

    try:
        path = json.loads(args.path)
    except json.JSONDecodeError as error:
        raise SystemExit(f"Path must be a JSON array: {error}")

    if not isinstance(path, list) or not path or not all(isinstance(item, str) and item for item in path):
        raise SystemExit("Path must be a nonempty JSON array of button IDs")

    try:
        args.allow_link_prefix = [normalize_link_prefix(prefix) for prefix in args.allow_link_prefix]
    except ValueError as error:
        raise SystemExit(str(error)) from error

    return path


def matching_events(events, api_name):
    return [event for event in events if event["api"] == api_name]


def replay_failure_reason(error, stage):
    if stage == "navigation":
        return "navigation_failure"
    return "action_replay_failure"


def new_context(browser, monitor_script, authorized_origin):
    context = browser.new_context(service_workers="block")
    context.add_init_script(monitor_script)
    blocked_requests = []
    install_network_restriction(context, blocked_requests, authorized_origin)
    return context, blocked_requests


def open_page(context, url, authorized_origin, navigation_wait):
    page = context.new_page()
    page.goto(url, wait_until=navigation_wait, timeout=NAVIGATION_TIMEOUT_MILLISECONDS)
    document_ready(page, navigation_wait, PAGE_RENDER_MILLISECONDS)
    page.wait_for_timeout(OBSERVATION_MILLISECONDS)
    if not permitted_request(page.url, authorized_origin):
        raise ValueError(f"Navigation outside the authorized origin: {page.url}")
    document_id = page.evaluate("window.__pcrawlerDocumentId")
    if not document_id:
        raise RuntimeError("Instrumentation document identifier is unavailable")
    return page, page.evaluate("window.__pcrawlerEvents.slice()"), document_id


def replay_actions(page, path, events, document_id, allowed_link_prefixes, authorized_origin, navigation_wait):
    trace = []

    for index, button_id in enumerate(path, start=1):
        event_boundary = len(events)
        previous_url = page.url
        previous_document_id = document_id
        action_locator(page, button_id, allowed_link_prefixes, authorized_origin).click()
        page.wait_for_load_state(navigation_wait, timeout=NAVIGATION_TIMEOUT_MILLISECONDS)
        document_ready(page, navigation_wait, 0)
        page.wait_for_timeout(OBSERVATION_MILLISECONDS)
        events = page.evaluate("window.__pcrawlerEvents.slice()")
        document_id = page.evaluate("window.__pcrawlerDocumentId")

        if not permitted_request(page.url, authorized_origin):
            raise ValueError(f"Navigation outside the authorized origin: {page.url}")

        document_changed = document_id != previous_document_id
        action_events = [] if document_changed else events[event_boundary:]
        trace_entry = {
            "action_prefix": path[:index],
            "events": action_events,
            "document_changed": document_changed,
            "source_document_id": previous_document_id,
            "destination_document_id": document_id,
            "source_url": previous_url,
            "destination_url": page.url,
            "attribution_complete": not document_changed
        }

        if document_changed:
            trace_entry["navigation_load_events"] = events

        trace.append(trace_entry)

    return events, trace, document_id


def run_full_path(browser, monitor_script, url, path, api_name, allowed_link_prefixes, authorized_origin, navigation_wait):
    context = None
    blocked_requests = []
    stage = "navigation"

    try:
        context, blocked_requests = new_context(browser, monitor_script, authorized_origin)
        page, initial_events, document_id = open_page(context, url, authorized_origin, navigation_wait)
        stage = "action_replay"
        raw_events, action_trace, document_id = replay_actions(page, path, initial_events, document_id, allowed_link_prefixes, authorized_origin, navigation_wait)
        final_events = action_trace[-1]["events"]
        final_navigation = action_trace[-1]["document_changed"]
        return {
            "complete": not final_navigation,
            "incomplete_reason": "document_navigation" if final_navigation else None,
            "initial_load_events": initial_events,
            "action_trace": action_trace,
            "final_action_events": final_events,
            "final_target_events": matching_events(final_events, api_name),
            "final_target_event_count": len(matching_events(final_events, api_name)),
            "raw_replay_events": raw_events,
            "blocked_requests": blocked_requests,
            "error": None
        }
    except Exception as error:
        return {
            "complete": False,
            "incomplete_reason": replay_failure_reason(error, stage),
            "initial_load_events": [],
            "action_trace": [],
            "final_action_events": [],
            "final_target_events": [],
            "final_target_event_count": 0,
            "raw_replay_events": [],
            "blocked_requests": blocked_requests,
            "error": str(error)
        }
    finally:
        if context:
            context.unroute_all(behavior="ignoreErrors")
            context.close()


def run_prefix_control(browser, monitor_script, url, path, api_name, allowed_link_prefixes, authorized_origin, navigation_wait):
    context = None
    prefix = path[:-1]
    blocked_requests = []
    stage = "navigation"

    try:
        context, blocked_requests = new_context(browser, monitor_script, authorized_origin)
        page, initial_events, document_id = open_page(context, url, authorized_origin, navigation_wait)
        stage = "action_replay"
        raw_events, action_trace, document_id = replay_actions(page, prefix, initial_events, document_id, allowed_link_prefixes, authorized_origin, navigation_wait)
        control_boundary = len(raw_events)
        page.wait_for_timeout(OBSERVATION_MILLISECONDS)
        raw_events = page.evaluate("window.__pcrawlerEvents.slice()")
        control_events = raw_events[control_boundary:]
        return {
            "complete": True,
            "incomplete_reason": None,
            "initial_load_events": initial_events,
            "action_trace": action_trace,
            "control_interval_events": control_events,
            "control_target_events": matching_events(control_events, api_name),
            "control_target_event_count": len(matching_events(control_events, api_name)),
            "raw_replay_events": raw_events,
            "blocked_requests": blocked_requests,
            "error": None
        }
    except Exception as error:
        return {
            "complete": False,
            "incomplete_reason": replay_failure_reason(error, stage),
            "initial_load_events": [],
            "action_trace": [],
            "control_interval_events": [],
            "control_target_events": [],
            "control_target_event_count": 0,
            "raw_replay_events": [],
            "blocked_requests": blocked_requests,
            "error": str(error)
        }
    finally:
        if context:
            context.unroute_all(behavior="ignoreErrors")
            context.close()


def run_no_action_control(browser, monitor_script, url, path, api_name, authorized_origin, navigation_wait):
    context = None
    blocked_requests = []
    stage = "navigation"

    try:
        context, blocked_requests = new_context(browser, monitor_script, authorized_origin)
        page, initial_events, document_id = open_page(context, url, authorized_origin, navigation_wait)
        stage = "observation"
        control_boundary = len(initial_events)
        observation_duration = OBSERVATION_MILLISECONDS * len(path)
        page.wait_for_timeout(observation_duration)
        raw_events = page.evaluate("window.__pcrawlerEvents.slice()")
        control_events = raw_events[control_boundary:]
        target_events = matching_events(initial_events + control_events, api_name)
        return {
            "complete": True,
            "incomplete_reason": None,
            "initial_load_events": initial_events,
            "control_interval_events": control_events,
            "target_events": target_events,
            "target_event_count": len(target_events),
            "observation_duration_milliseconds": observation_duration,
            "raw_replay_events": raw_events,
            "blocked_requests": blocked_requests,
            "error": None
        }
    except Exception as error:
        return {
            "complete": False,
            "incomplete_reason": "navigation_failure" if stage == "navigation" else "observation_failure",
            "initial_load_events": [],
            "control_interval_events": [],
            "target_events": [],
            "target_event_count": 0,
            "observation_duration_milliseconds": OBSERVATION_MILLISECONDS * len(path),
            "raw_replay_events": [],
            "blocked_requests": blocked_requests,
            "error": str(error)
        }
    finally:
        if context:
            context.unroute_all(behavior="ignoreErrors")
            context.close()


def assessment(requested_runs, completed_trials, full_target_trials, prefix_target_trials, no_action_target_trials):
    if (
        requested_runs == 5
        and completed_trials == 5
        and full_target_trials == 5
        and prefix_target_trials == 0
        and no_action_target_trials == 0
    ):
        return "reproducible_action_associated"
    if completed_trials == requested_runs and full_target_trials == 0:
        return "not_reproduced"
    return "inconclusive"


def main():
    args = parse_arguments()
    path = validate_arguments(args)
    monitor_script = (ROOT / "instrumentation" / "monitor.js").read_text(encoding="utf-8")
    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    trials = []

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        try:
            for number in range(1, args.runs + 1):
                full_path = run_full_path(browser, monitor_script, args.url, path, args.api, args.allow_link_prefix, args.authorized_origin, args.navigation_wait)
                prefix_control = run_prefix_control(browser, monitor_script, args.url, path, args.api, args.allow_link_prefix, args.authorized_origin, args.navigation_wait)
                no_action_control = run_no_action_control(browser, monitor_script, args.url, path, args.api, args.authorized_origin, args.navigation_wait)
                trials.append({
                    "trial": number,
                    "full_path": full_path,
                    "prefix_control": prefix_control,
                    "no_action_control": no_action_control,
                    "complete": full_path["complete"] and prefix_control["complete"] and no_action_control["complete"]
                })
        finally:
            browser.close()

    completed_trials = [trial for trial in trials if trial["complete"]]
    full_target_trials = sum(bool(trial["full_path"]["final_target_events"]) for trial in completed_trials)
    prefix_target_trials = sum(bool(trial["prefix_control"]["control_target_events"]) for trial in completed_trials)
    no_action_target_trials = sum(bool(trial["no_action_control"]["target_events"]) for trial in completed_trials)
    errors = [
        {
            "trial": trial["trial"],
            "condition": condition,
            "error": trial[condition]["error"]
        }
        for trial in trials
        for condition in ["full_path", "prefix_control", "no_action_control"]
        if trial[condition]["error"]
    ]
    limitations = [
        {
            "trial": trial["trial"],
            "condition": condition,
            "reason": trial[condition]["incomplete_reason"]
        }
        for trial in trials
        for condition in ["full_path", "prefix_control", "no_action_control"]
        if trial[condition]["incomplete_reason"] and trial[condition]["incomplete_reason"] != "execution_error"
    ]
    report = {
        "target_url": args.url,
        "interaction_path": path,
        "target_api": args.api,
        "requested_runs": args.runs,
        "allowed_link_prefixes": args.allow_link_prefix,
        "observation_interval_milliseconds": OBSERVATION_MILLISECONDS,
        "browser_configuration": {
            "browser": "chromium",
            "headless": True,
            "fresh_context_per_condition": True,
            "permitted_origin": args.authorized_origin,
            "allowed_link_prefixes": args.allow_link_prefix,
            "navigation_wait": args.navigation_wait,
            "allowed_methods": ["GET", "HEAD"],
            "service_workers": "block"
        },
        "trials": trials,
        "summary": {
            "full_path_target_trials": full_target_trials,
            "prefix_control_target_trials": prefix_target_trials,
            "no_action_control_target_trials": no_action_target_trials,
            "completed_trials": len(completed_trials),
            "incomplete_trials": len(trials) - len(completed_trials),
            "assessment": assessment(
                args.runs,
                len(completed_trials),
                full_target_trials,
                prefix_target_trials,
                no_action_target_trials
            )
        },
        "errors": errors,
        "limitations": limitations
    }
    output_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

    print("pCrawler trigger validation")
    print(f"Target API: {args.api}")
    print(f"Full-path target trials: {full_target_trials}/{len(completed_trials)}")
    print(f"Prefix-control target trials: {prefix_target_trials}/{len(completed_trials)}")
    print(f"No-action target trials: {no_action_target_trials}/{len(completed_trials)}")
    print(f"Assessment: {report['summary']['assessment']}")
    print(f"Evidence saved: {output_path}")


if __name__ == "__main__":
    main()
