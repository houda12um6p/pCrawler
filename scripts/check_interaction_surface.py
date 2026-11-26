import json
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from agents.exploration_agent import request_decision


URL = "http://127.0.0.1:8000/interaction-surface"
DEFAULT_OUTPUT = "data/raw/interaction_surface/check_default.json"
WRONG_PREFIX_OUTPUT = "data/raw/interaction_surface/check_wrong_prefix.json"
ALLOWED_OUTPUT = "data/raw/interaction_surface/check_allowed.json"
TO_DATA_URL = "HTMLCanvasElement.prototype.toDataURL"


class MockHandler(BaseHTTPRequestHandler):
    def do_POST(self):
        body = json.dumps({
            "model": "mock-model",
            "choices": [{"message": {"content": json.dumps({
                "selected_candidate_index": 0,
                "reason": "Select a supplied action"
            })}}]
        }).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format, *args):
        return


def action_with_prefix(actions, prefix):
    return next(action for action in actions if action.startswith(prefix))


def crawl(output, prefixes):
    command = [
        sys.executable,
        "scripts/crawl_journey.py",
        "--url", URL,
        "--output", output,
        "--max-depth", "3",
        "--max-states", "10",
        "--max-expansions", "10"
    ]

    for prefix in prefixes:
        command.extend(["--allow-link-prefix", prefix])

    result = subprocess.run(command, cwd=ROOT, text=True, capture_output=True)

    if result.returncode != 0:
        raise SystemExit(result.stderr or result.stdout)

    return json.loads((ROOT / output).read_text(encoding="utf-8"))


def main():
    crawler_source = (ROOT / "scripts" / "crawl_journey.py").read_text(encoding="utf-8")

    for identifier in ["openIdPanel", "runCanvas", "Open Details", "Browse Products"]:
        if identifier in crawler_source:
            raise SystemExit("Crawler contains interaction-surface-specific actions")

    evidence = crawl(DEFAULT_OUTPUT, [])
    wrong_prefix_evidence = crawl(WRONG_PREFIX_OUTPUT, ["/interaction-surface/product"])
    allowed_evidence = crawl(ALLOWED_OUTPUT, ["/interaction-surface/allowed-info"])
    states = {state["heading"]: state for state in evidence["states"]}
    expected_headings = {
        "Interaction Surface Home",
        "Interaction ID Panel",
        "Interaction Products",
        "Interaction Details",
        "Interaction Canvas Result"
    }

    if set(states) != expected_headings or len({state["id"] for state in states.values()}) != 5:
        raise SystemExit("Crawler did not discover the expected unique states")
    if evidence["errors"]:
        raise SystemExit("Crawler recorded interaction-surface errors")
    if evidence["summary"]["expansions_attempted"] > evidence["limits"]["max_expansions"]:
        raise SystemExit("Crawler exceeded the expansion limit")
    if evidence["summary"]["states_discovered"] > evidence["limits"]["max_states"]:
        raise SystemExit("Crawler exceeded the state limit")

    home = states["Interaction Surface Home"]
    products = states["Interaction Products"]
    details = states["Interaction Details"]
    result_state = states["Interaction Canvas Result"]
    product_link = action_with_prefix(home["buttons"], "link:")
    details_button = action_with_prefix(products["buttons"], "button-name:")

    if home["path"] != [] or states["Interaction ID Panel"]["path"] != ["openIdPanel"]:
        raise SystemExit("ID button paths are incorrect")
    if products["path"] != [product_link] or details["path"] != [product_link, details_button]:
        raise SystemExit("Safe link or no-ID button paths are incorrect")
    if result_state["path"] != [product_link, details_button, "runCanvas"]:
        raise SystemExit("Canvas path is incorrect")
    if "openIdPanel" not in home["buttons"] or home["button_texts"]["openIdPanel"] != "Open ID Panel":
        raise SystemExit("ID button was not discovered")
    if details_button != "button-name:Open Details":
        raise SystemExit("No-ID button was not identified by its accessible name")
    if any(action in home["buttons"] for action in ["hiddenAction", "disabledAction", "submitForm", "button-name:Ambiguous Choice"]):
        raise SystemExit("Unsafe or ambiguous buttons were discovered")
    if len([action for action in home["buttons"] if action.startswith("link:")]) != 1:
        raise SystemExit("Unsafe links were discovered")
    if any(len(state["buttons"]) != len(set(state["buttons"])) for state in states.values()):
        raise SystemExit("Action identities collided")
    if [event["api"] for event in result_state["events"]] != [TO_DATA_URL]:
        raise SystemExit("Canvas observation was not recorded")
    if evidence["summary"]["api_events"] != 1:
        raise SystemExit("Canvas observation was counted incorrectly")

    navigation = [item for item in evidence["navigation_observations"] if item["action_prefix"] == [product_link]]
    if not navigation:
        raise SystemExit("Safe link navigation was not recorded")
    if any(item["events"] or item["attribution_complete"] for item in navigation):
        raise SystemExit("Navigation attribution was not conservative")
    if not any(transition["to"] == home["id"] and transition["action"] in {"backHome", action_with_prefix(products["buttons"], "link:")} for transition in evidence["transitions"]):
        raise SystemExit("Known state was not revisited and deduplicated")

    wrong_home = next(state for state in wrong_prefix_evidence["states"] if state["heading"] == "Interaction Surface Home")
    if any("Allowed Information" in action for action in wrong_home["buttons"]):
        raise SystemExit("Incorrect prefix enabled the allowlisted link")
    if len([action for action in wrong_home["buttons"] if action.startswith("link:")]) != 1:
        raise SystemExit("Boundary-mismatched prefix enabled an unsafe link")

    allowed_states = {state["heading"]: state for state in allowed_evidence["states"]}
    allowed_home = allowed_states["Interaction Surface Home"]
    allowed_link = next(action for action in allowed_home["buttons"] if "Allowed Information" in action)
    if allowed_evidence["allowed_link_prefixes"] != ["/interaction-surface/allowed-info"]:
        raise SystemExit("Allowlist configuration was not recorded")
    if allowed_states.get("Interaction Allowed Information", {}).get("path") != [allowed_link]:
        raise SystemExit("Allowlisted link was not replayed")
    if any("Similar Products" in action for action in allowed_home["buttons"]):
        raise SystemExit("Similar path was incorrectly allowlisted")
    allowed_navigation = [item for item in allowed_evidence["navigation_observations"] if item["action_prefix"] == [allowed_link]]
    if not allowed_navigation or any(item["events"] or item["attribution_complete"] for item in allowed_navigation):
        raise SystemExit("Allowlisted navigation attribution was not conservative")

    candidates = []
    for index, action in enumerate(home["buttons"] + products["buttons"]):
        candidates.append({
            "index": index,
            "path": [action],
            "last_action_text": home["button_texts"].get(action, products["button_texts"].get(action, "")),
            "parent_heading": "Interaction Surface",
            "depth": 1,
            "observed_api_methods": [],
            "parent_new_child_states": 0,
            "parent_known_child_states": 0
        })

    server = HTTPServer(("127.0.0.1", 0), MockHandler)
    thread = threading.Thread(target=server.serve_forever)
    thread.start()

    try:
        decision = request_decision({
            "base_url": f"http://127.0.0.1:{server.server_port}/v1",
            "model": "mock-model",
            "api_key": "",
            "timeout": 15.0
        }, candidates, 3)
    finally:
        server.shutdown()
        server.server_close()
        thread.join()

    if decision["selected_candidate_index"] not in {candidate["index"] for candidate in candidates}:
        raise SystemExit("Agent protocol rejected new action candidates")

    invalid_prefix = subprocess.run([
        sys.executable,
        "scripts/crawl_journey.py",
        "--allow-link-prefix", "/"
    ], cwd=ROOT, text=True, capture_output=True)
    if invalid_prefix.returncode == 0 or "Link prefixes" not in (invalid_prefix.stderr + invalid_prefix.stdout):
        raise SystemExit("Malformed allowlist configuration was accepted")

    print("Interaction surface check")
    print(f"States discovered: {len(states)}")
    print(f"Safe link action: {product_link}")
    print(f"Allowlisted link action: {allowed_link}")
    print(f"No-ID button action: {details_button}")
    print(f"Canvas events: {len(result_state['events'])}")
    print(f"Evidence: {ROOT / DEFAULT_OUTPUT}")


if __name__ == "__main__":
    main()
