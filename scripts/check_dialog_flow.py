import json
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from agents.exploration_agent import request_decision


URL = "http://127.0.0.1:8000/dialog-flow"
OUTPUT = "data/raw/dialog_flow/check_bfs.json"
TO_DATA_URL = "HTMLCanvasElement.prototype.toDataURL"


class MockHandler(BaseHTTPRequestHandler):
    def do_POST(self):
        body = json.dumps({
            "model": "mock-model",
            "choices": [{"message": {"content": json.dumps({
                "selected_candidate_index": 0,
                "reason": "Select a supplied dialog action"
            })}}]
        }).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format, *args):
        return


def crawl(strategy, output):
    result = subprocess.run([
        sys.executable,
        "scripts/crawl_journey.py",
        "--url", URL,
        "--output", output,
        "--max-depth", "3",
        "--max-states", "10",
        "--max-expansions", "12",
        "--strategy", strategy,
        "--seed", "42"
    ], cwd=ROOT, text=True, capture_output=True)

    if result.returncode != 0:
        raise SystemExit(result.stderr or result.stdout)

    return json.loads((ROOT / output).read_text(encoding="utf-8"))


def main():
    crawler_source = (ROOT / "scripts" / "crawl_journey.py").read_text(encoding="utf-8")

    for identifier in ["openPreview", "Product Preview", "View Technical Details"]:
        if identifier in crawler_source:
            raise SystemExit("Crawler contains dialog-flow-specific actions")

    evidence = crawl("bfs", OUTPUT)
    states = {(state["path"] and tuple(state["path"]) or ()): state for state in evidence["states"]}
    home = states[()]
    dialog = states[("openPreview",)]
    technical_path = ("openPreview", "button-name:View Technical Details")
    technical = states[technical_path]

    if len(evidence["states"]) != 3 or len({state["id"] for state in evidence["states"]}) != 3:
        raise SystemExit("Crawler did not discover three dialog states")
    if evidence["errors"]:
        raise SystemExit("Crawler recorded dialog-flow errors")
    if evidence["summary"]["expansions_attempted"] > evidence["limits"]["max_expansions"]:
        raise SystemExit("Crawler exceeded the expansion limit")
    if evidence["summary"]["states_discovered"] > evidence["limits"]["max_states"]:
        raise SystemExit("Crawler exceeded the state limit")
    if "openPreview" not in home["buttons"] or "backgroundAction" not in home["buttons"]:
        raise SystemExit("Homepage actions were not discovered")
    if dialog["dynamic_markers"] != {"active_tabs": [], "open_details": [], "visible_dialogs": ["Product Preview"]}:
        raise SystemExit("Dialog marker is incorrect")
    if set(dialog["buttons"]) != {"button-name:View Technical Details", "closePreview"}:
        raise SystemExit("Modal action discovery included background or unsafe controls")
    if "backgroundAction" in dialog["buttons"] or any(action in dialog["buttons"] for action in ["deleteAccount", "confirmPurchase", "disabledPreview", "button-name:Ambiguous Dialog Action"]):
        raise SystemExit("Unsafe dialog controls were discovered")
    if "button-name:View Technical Details" in technical["buttons"] or technical["buttons"] != ["closePreview"]:
        raise SystemExit("Technical dialog state is incorrect")
    if [event["api"] for event in technical["events"]] != [TO_DATA_URL]:
        raise SystemExit("Dialog action did not record the Canvas event")
    if evidence["summary"]["api_events"] != 1:
        raise SystemExit("Dialog Canvas event count is incorrect")

    close_path = ["openPreview", "button-name:View Technical Details", "closePreview"]
    close_observation = next(item for item in evidence["api_observations"] if item["path"] == close_path)
    close_raw = next(item for item in evidence["raw_replay_observations"] if item["path"] == close_path)
    if close_observation["events"] or [event["api"] for event in close_raw["events"]] != [TO_DATA_URL]:
        raise SystemExit("Dialog event leaked into close-action attribution")
    if home["id"] != next(transition["to"] for transition in evidence["transitions"] if transition["action"] == "closePreview"):
        raise SystemExit("Closing the dialog did not deduplicate the homepage")

    for strategy in ["random", "novelty", "fp_guided"]:
        strategy_evidence = crawl(strategy, f"data/raw/dialog_flow/check_{strategy}.json")
        if strategy_evidence["errors"] or strategy_evidence["summary"]["expansions_attempted"] > 12:
            raise SystemExit(f"{strategy} did not accept dialog actions")

    candidates = []
    for index, action in enumerate(home["buttons"] + dialog["buttons"]):
        candidates.append({
            "index": index,
            "path": [action],
            "last_action_text": home["button_texts"].get(action, dialog["button_texts"].get(action, "")),
            "parent_heading": "Dialog Flow Home",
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
        raise SystemExit("Agent protocol rejected dialog candidates")

    print("Dialog flow check")
    print(f"States discovered: {len(evidence['states'])}")
    print(f"Canvas events: {len(technical['events'])}")
    print(f"Evidence: {ROOT / OUTPUT}")


if __name__ == "__main__":
    main()
