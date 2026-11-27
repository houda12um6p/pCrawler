import json
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
URL = "http://127.0.0.1:8000/network-scope"
OUTPUT = "data/raw/network_scope/check_bfs.json"
ALLOWED_OUTPUT = "data/raw/network_scope/check_allowlist.json"


class BlockedHandler(BaseHTTPRequestHandler):
    requests = []

    def do_GET(self):
        BlockedHandler.requests.append(self.path)
        self.send_response(200)
        self.end_headers()

    def log_message(self, format, *args):
        return


def crawl(output, prefixes):
    command = [
        sys.executable,
        "scripts/crawl_journey.py",
        "--url", URL,
        "--output", output,
        "--max-depth", "2",
        "--max-states", "10",
        "--max-expansions", "10"
    ]

    for prefix in prefixes:
        command.extend(["--allow-link-prefix", prefix])

    result = subprocess.run(command, cwd=ROOT, text=True, capture_output=True)

    if result.returncode != 0:
        raise SystemExit(result.stderr or result.stdout)

    return json.loads((ROOT / output).read_text(encoding="utf-8"))


def action_named(actions, name):
    return next(action for action in actions if name in action)


def main():
    server = HTTPServer(("127.0.0.1", 9001), BlockedHandler)
    thread = threading.Thread(target=server.serve_forever)
    thread.start()

    try:
        evidence = crawl(OUTPUT, [])
        allowlist_evidence = crawl(ALLOWED_OUTPUT, ["/network-scope/operator-info"])
    finally:
        server.shutdown()
        server.server_close()
        thread.join()

    states = {state["heading"]: state for state in evidence["states"]}
    home = states.get("Network Scope Home", {})
    panel = states.get("Network Scope Panel", {})
    allowed = states.get("Network Scope Allowed", {})
    blocked = evidence["blocked_requests"]
    blocked_paths = {request["path"] for request in blocked}
    redirect_action = action_named(home.get("buttons", []), "Open Redirect Test")
    allowlist_home = next(state for state in allowlist_evidence["states"] if state["heading"] == "Network Scope Home")
    operator_action = action_named(allowlist_home["buttons"], "Open Operator Information")

    if set(states) != {"Network Scope Home", "Network Scope Panel", "Network Scope Allowed"}:
        raise SystemExit("Crawler did not preserve permitted local states")
    if home.get("path") != [] or panel.get("path") != ["openPanel"]:
        raise SystemExit("Same-document exploration did not work")
    if allowed.get("path") != [action_named(home["buttons"], "Open Allowed Page")]:
        raise SystemExit("Permitted same-origin navigation did not work")
    if evidence["network_configuration"] != {
        "permitted_origin": "http://127.0.0.1:8000",
        "allowed_methods": ["GET", "HEAD"],
        "service_workers": "block"
    }:
        raise SystemExit("Network configuration evidence is incorrect")
    if any("Open Operator Information" in action for action in home["buttons"]):
        raise SystemExit("Operator link allowlist was not enforced by default")
    if allowlist_evidence["allowed_link_prefixes"] != ["/network-scope/operator-info"]:
        raise SystemExit("Operator allowlist was not recorded")
    if next(state for state in allowlist_evidence["states"] if state["heading"] == "Network Scope Operator Information")["path"] != [operator_action]:
        raise SystemExit("Operator-allowlisted link was not replayed")
    if BlockedHandler.requests:
        raise SystemExit("A prohibited server received browser traffic")
    if not {"/outside-script.js", "/outside-image.svg", "/outside-fetch", "/blocked", "/popup"}.issubset(blocked_paths):
        raise SystemExit("Out-of-origin requests were not recorded")
    if not any(request["reason"] == "redirect_not_allowed" and request["path"] == "/blocked" for request in blocked):
        raise SystemExit("Out-of-origin redirect was not blocked")
    if not any(request["reason"] == "popup_blocked" for request in blocked):
        raise SystemExit("Popup was not blocked")
    if not any(request["reason"] == "method_not_allowed" and request["method"] == "POST" for request in blocked):
        raise SystemExit("Non-GET request was not blocked")
    if any(request["path"] in {"/network-scope/asset.svg", "/network-scope/asset.js"} for request in blocked):
        raise SystemExit("Permitted fixture assets were blocked")
    if any("?" in request["path"] or "@" in request["host"] for request in blocked):
        raise SystemExit("Blocked request evidence contains unsafe URL details")
    if not all("interaction_path" in request for request in blocked):
        raise SystemExit("Blocked request evidence lacks interaction paths")
    if len({tuple(request["interaction_path"]) for request in blocked if request["path"] == "/outside-script.js"}) < evidence["summary"]["expansions_attempted"]:
        raise SystemExit("Network restriction was not installed in every crawler context")
    if not any(error["path"] == [redirect_action] for error in evidence["errors"]):
        raise SystemExit("Redirect navigation failure was not recorded")
    if evidence["summary"]["states_discovered"] != 3 or evidence["summary"]["api_events"] != 0:
        raise SystemExit("Blocked requests created fake states or observations")
    if evidence["summary"]["expansions_attempted"] > evidence["limits"]["max_expansions"]:
        raise SystemExit("Crawler exceeded the expansion limit")

    print("Network scope check")
    print(f"States discovered: {len(states)}")
    print(f"Blocked requests: {len(blocked)}")
    print(f"Prohibited server requests: {len(BlockedHandler.requests)}")
    print(f"Evidence: {ROOT / OUTPUT}")


if __name__ == "__main__":
    main()
