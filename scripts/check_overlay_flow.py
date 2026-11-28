import json
import os
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
URL = "http://127.0.0.1:8000/overlay-flow"
DISMISS = "button-name:Dismiss Welcome Dialog"
CANVAS = "runOverlayCanvas"
UNKNOWN = "showUnknownOverlay"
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


def crawl(strategy, output, environment=None):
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
    ], cwd=ROOT, text=True, capture_output=True, env=environment)

    if result.returncode != 0:
        raise SystemExit(result.stderr or result.stdout)

    return json.loads((ROOT / output).read_text(encoding="utf-8"))


def main():
    source = (ROOT / "scripts" / "crawl_journey.py").read_text(encoding="utf-8")
    for value in ["Overlay Flow", "Dismiss Welcome Dialog", "runOverlayCanvas"]:
        if value in source:
            raise SystemExit("Crawler contains fixture-specific overlay logic")

    evidence = crawl("bfs", "data/raw/overlay_flow/check_bfs.json")
    states = {tuple(state["path"]): state for state in evidence["states"]}
    initial = states[()]
    home = states[(DISMISS,)]
    canvas = states[(DISMISS, CANVAS)]
    unknown = states[(DISMISS, UNKNOWN)]

    if len(evidence["states"]) != 4 or len({state["id"] for state in evidence["states"]}) != 4:
        raise SystemExit("Overlay states were not discovered or deduplicated correctly")
    if evidence["errors"]:
        raise SystemExit("Overlay crawl recorded errors")
    if initial["buttons"] != [DISMISS] or initial["overlay"] != {"blocking_overlay": False, "supported_dialogs": ["Overlay Welcome"], "active_menus": [], "visible_nonmodal_dialogs": ["Information Banner"], "obstructed": False}:
        raise SystemExit("Initial foreground dialog was not recognized safely")
    if set(home["buttons"]) != {CANVAS, UNKNOWN, "openWelcome"}:
        raise SystemExit("Background actions were not discovered after dismissal")
    if any(action in initial["buttons"] for action in [CANVAS, UNKNOWN, "openWelcome", "blockedByBanner", "acceptOverlay", "disabledOverlayAction"]):
        raise SystemExit("Background or unsafe controls were exposed while blocked")
    if "blockedByBanner" in home["buttons"] or home["overlay"]["visible_nonmodal_dialogs"] != ["Information Banner"]:
        raise SystemExit("Nonmodal banner did not block its covered background control")
    if unknown["buttons"] or unknown["dynamic_markers"].get("blocking_overlay") != "unknown" or not unknown["overlay"]["obstructed"]:
        raise SystemExit("Unknown overlay was bypassed")
    if [event["api"] for event in canvas["events"]] != [TO_DATA_URL]:
        raise SystemExit("Canvas event was not attributed to the final background action")
    if any(entry["events"] for entry in canvas["interaction_trace"][:-1]):
        raise SystemExit("Earlier overlay events leaked into Canvas attribution")
    if canvas["interaction_trace"][-1]["action_prefix"] != [DISMISS, CANVAS]:
        raise SystemExit("Dismissal replay path was not preserved")
    if not any(transition["action"] == "openWelcome" and transition["to"] == initial["id"] for transition in evidence["transitions"]):
        raise SystemExit("Equivalent reopened dialog was not deduplicated")
    if evidence["summary"]["expansions_attempted"] > evidence["limits"]["max_expansions"]:
        raise SystemExit("Overlay crawl exceeded its expansion limit")
    if evidence["network_configuration"]["allowed_methods"] != ["GET", "HEAD"]:
        raise SystemExit("Overlay crawl changed the network policy")

    for strategy in ["random", "novelty", "fp_guided"]:
        strategy_evidence = crawl(strategy, f"data/raw/overlay_flow/check_{strategy}.json")
        if strategy_evidence["errors"] or strategy_evidence["summary"]["expansions_attempted"] > 12:
            raise SystemExit(f"{strategy} did not support overlay actions")

    server = HTTPServer(("127.0.0.1", 0), MockHandler)
    thread = threading.Thread(target=server.serve_forever)
    thread.start()
    environment = os.environ.copy()
    environment.update({
        "PCRAWLER_LLM_BASE_URL": f"http://127.0.0.1:{server.server_port}/v1",
        "PCRAWLER_LLM_MODEL": "mock-model",
        "PCRAWLER_LLM_API_KEY": "",
        "PCRAWLER_ALLOW_REMOTE_LLM": "1"
    })

    try:
        agent = crawl("agent", "data/raw/overlay_flow/check_agent.json", environment)
    finally:
        server.shutdown()
        server.server_close()
        thread.join()

    if agent["errors"] or not agent["agent_decisions"]:
        raise SystemExit("Agent strategy did not accept overlay candidates")

    print("Overlay flow check")
    print(f"States discovered: {len(evidence['states'])}")
    print(f"Canvas events: {len(canvas['events'])}")
    print(f"Unknown overlay actions: {len(unknown['buttons'])}")
    print(f"Evidence: {ROOT / 'data/raw/overlay_flow/check_bfs.json'}")


if __name__ == "__main__":
    main()
