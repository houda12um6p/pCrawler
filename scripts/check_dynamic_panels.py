import json
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from agents.exploration_agent import request_decision


URL = "http://127.0.0.1:8000/dynamic-panels"
OUTPUT = "data/raw/dynamic_panels/check_bfs.json"
TO_DATA_URL = "HTMLCanvasElement.prototype.toDataURL"


class MockHandler(BaseHTTPRequestHandler):
    def do_POST(self):
        body = json.dumps({
            "model": "mock-model",
            "choices": [{"message": {"content": json.dumps({
                "selected_candidate_index": 0,
                "reason": "Select a supplied dynamic action"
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
        "--max-expansions", "15",
        "--strategy", strategy,
        "--seed", "42"
    ], cwd=ROOT, text=True, capture_output=True)

    if result.returncode != 0:
        raise SystemExit(result.stderr or result.stdout)

    return json.loads((ROOT / output).read_text(encoding="utf-8"))


def main():
    crawler_source = (ROOT / "scripts" / "crawl_journey.py").read_text(encoding="utf-8")

    for identifier in ["Specifications", "Technical Information", "Dynamic Panels"]:
        if identifier in crawler_source:
            raise SystemExit("Crawler contains dynamic-panel-specific actions")

    evidence = crawl("bfs", OUTPUT)
    states = {(state["path"] and tuple(state["path"]) or ()): state for state in evidence["states"]}
    overview = states[()]
    specifications = states[("tab:Specifications",)]
    reviews = states[("tab:Reviews",)]
    technical = states[("tab:Specifications", "details:Technical Information")]

    if len(evidence["states"]) != 4 or len({state["id"] for state in evidence["states"]}) != 4:
        raise SystemExit("Crawler did not discover four unique dynamic states")
    if evidence["errors"]:
        raise SystemExit("Crawler recorded dynamic-panel errors")
    if evidence["summary"]["expansions_attempted"] > evidence["limits"]["max_expansions"]:
        raise SystemExit("Crawler exceeded the expansion limit")
    if evidence["summary"]["states_discovered"] > evidence["limits"]["max_states"]:
        raise SystemExit("Crawler exceeded the state limit")
    if "tab:Overview" in overview["buttons"] or "tab:Specifications" not in overview["buttons"] or "tab:Reviews" not in overview["buttons"]:
        raise SystemExit("Selected or available tabs were discovered incorrectly")
    if any(action in overview["buttons"] for action in ["tab:Disabled Tab", "tab:Hidden Tab", "tab:More"]):
        raise SystemExit("Disabled, hidden, or ambiguous tabs were discovered")
    if "details:Technical Information" not in specifications["buttons"]:
        raise SystemExit("Closed details section was not discovered")
    if "details:Technical Information" in technical["buttons"]:
        raise SystemExit("Open details section was rediscovered")
    if specifications["dynamic_markers"] != {"active_tabs": ["tab:Specifications"], "open_details": []}:
        raise SystemExit("Specifications state markers are incorrect")
    if technical["dynamic_markers"] != {"active_tabs": ["tab:Specifications"], "open_details": ["details:Technical Information"]}:
        raise SystemExit("Technical state markers are incorrect")
    if [event["api"] for event in technical["events"]] != [TO_DATA_URL]:
        raise SystemExit("Technical expansion did not record the Canvas event")
    if evidence["summary"]["api_events"] != 1:
        raise SystemExit("Canvas event count is incorrect")

    return_path = ["tab:Specifications", "details:Technical Information", "tab:Overview"]
    return_observation = next(item for item in evidence["api_observations"] if item["path"] == return_path)
    return_raw = next(item for item in evidence["raw_replay_observations"] if item["path"] == return_path)
    if return_observation["events"] or [event["api"] for event in return_raw["events"]] != [TO_DATA_URL]:
        raise SystemExit("Ancestor Canvas event was attributed to the return tab action")
    if overview["id"] != next(transition["to"] for transition in evidence["transitions"] if transition["action"] == "tab:Overview"):
        raise SystemExit("Return tab did not deduplicate the overview state")

    for strategy in ["random", "novelty", "fp_guided"]:
        strategy_evidence = crawl(strategy, f"data/raw/dynamic_panels/check_{strategy}.json")
        if strategy_evidence["errors"] or strategy_evidence["summary"]["expansions_attempted"] > 15:
            raise SystemExit(f"{strategy} did not accept dynamic actions")

    candidates = []
    for index, action in enumerate(overview["buttons"] + specifications["buttons"]):
        candidates.append({
            "index": index,
            "path": [action],
            "last_action_text": overview["button_texts"].get(action, specifications["button_texts"].get(action, "")),
            "parent_heading": "Dynamic Panels Product",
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
        raise SystemExit("Agent protocol rejected tab or details candidates")

    print("Dynamic panels check")
    print(f"States discovered: {len(evidence['states'])}")
    print(f"Canvas events: {len(technical['events'])}")
    print(f"Evidence: {ROOT / OUTPUT}")


if __name__ == "__main__":
    main()
