import json
import os
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
URL = "http://127.0.0.1:8000/menu-flow"
TO_DATA_URL = "HTMLCanvasElement.prototype.toDataURL"


class MockHandler(BaseHTTPRequestHandler):
    def do_POST(self):
        body = json.dumps({
            "model": "mock-model",
            "choices": [{"message": {"content": json.dumps({
                "selected_candidate_index": 0,
                "reason": "Select a supplied menu action"
            })}}]
        }).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format, *args):
        return


def crawl(strategy, output, prefixes=None, environment=None):
    command = [
        sys.executable,
        "scripts/crawl_journey.py",
        "--url", URL,
        "--output", output,
        "--max-depth", "3",
        "--max-states", "12",
        "--max-expansions", "15",
        "--strategy", strategy,
        "--seed", "42"
    ]
    for prefix in prefixes or []:
        command.extend(["--allow-link-prefix", prefix])

    result = subprocess.run(command, cwd=ROOT, text=True, capture_output=True, env=environment)
    if result.returncode != 0:
        raise SystemExit(result.stderr or result.stdout)
    return json.loads((ROOT / output).read_text(encoding="utf-8"))


def main():
    source = (ROOT / "scripts" / "crawl_journey.py").read_text(encoding="utf-8")
    for value in ["Menu Flow", "Open Options Menu", "View Technical Preview"]:
        if value in source:
            raise SystemExit("Crawler contains fixture-specific menu logic")

    evidence = crawl("bfs", "data/raw/menu_flow/check_bfs.json")
    states = {tuple(state["path"]): state for state in evidence["states"]}
    home = states[()]
    menu = states[("openOptions",)]
    preview_action = next(action for action, text in menu["button_texts"].items() if text == "View Technical Preview")
    preview = states[("openOptions", preview_action)]
    unknown = states[("showUnknownPopup",)]

    if evidence["errors"] or len(evidence["states"]) != 5:
        raise SystemExit("Menu crawl did not discover the expected states")
    if set(home["buttons"]) != {"openOptions", "backgroundAction", "showUnknownPopup"}:
        raise SystemExit("Homepage menu controls are incorrect")
    if menu["dynamic_markers"].get("active_menus") != ["Open Options Menu"]:
        raise SystemExit("Menu state marker is incorrect")
    if menu["overlay"]["active_menus"] != ["Open Options Menu"]:
        raise SystemExit("Menu overlay evidence is incorrect")
    if menu["buttons"] != [preview_action]:
        raise SystemExit("Menu actions were not filtered safely")
    if any(action in menu["buttons"] for action in ["backgroundAction", "Account Settings", "Disabled Item", "Duplicate Item"]):
        raise SystemExit("Unsafe or ambiguous menu actions were discovered")
    if [event["api"] for event in preview["events"]] != [TO_DATA_URL]:
        raise SystemExit("Menu action did not record the Canvas event")
    if any(trace["events"] for trace in preview["interaction_trace"][:-1]):
        raise SystemExit("Earlier menu events leaked into final-action attribution")
    if preview["interaction_trace"][-1]["action_prefix"] != ["openOptions", preview_action]:
        raise SystemExit("Menu action replay path is incorrect")
    if unknown["buttons"] or unknown["dynamic_markers"].get("blocking_overlay") != "unknown":
        raise SystemExit("Unknown popup was bypassed")
    if not any(transition["action"] == "returnMenuHome" and transition["to"] == home["id"] for transition in evidence["transitions"]):
        raise SystemExit("Equivalent menu home state was not deduplicated")
    if evidence["summary"]["expansions_attempted"] > evidence["limits"]["max_expansions"]:
        raise SystemExit("Menu crawl exceeded its expansion limit")
    if evidence["network_configuration"]["allowed_methods"] != ["GET", "HEAD"]:
        raise SystemExit("Menu crawl changed the network policy")

    allowlisted = crawl("bfs", "data/raw/menu_flow/check_allowlist.json", ["/menu-flow/info"])
    allowlisted_menu = next(state for state in allowlisted["states"] if state["path"] == ["openOptions"])
    information_action = next(action for action, text in allowlisted_menu["button_texts"].items() if text == "Read Information")
    if not information_action.startswith("menu-link:") or not any(state["heading"] == "Menu Information" for state in allowlisted["states"]):
        raise SystemExit("Allowlisted menu link was not discovered and replayed")

    for strategy in ["random", "novelty", "fp_guided"]:
        strategy_evidence = crawl(strategy, f"data/raw/menu_flow/check_{strategy}.json")
        if strategy_evidence["errors"] or strategy_evidence["summary"]["expansions_attempted"] > 15:
            raise SystemExit(f"{strategy} did not support menu actions")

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
        agent = crawl("agent", "data/raw/menu_flow/check_agent.json", environment=environment)
    finally:
        server.shutdown()
        server.server_close()
        thread.join()

    if agent["errors"] or not agent["agent_decisions"]:
        raise SystemExit("Agent strategy did not accept menu candidates")

    print("Menu flow check")
    print(f"States discovered: {len(evidence['states'])}")
    print(f"Canvas events: {len(preview['events'])}")
    print(f"Menu actions: {len(menu['buttons'])}")
    print(f"Evidence: {ROOT / 'data/raw/menu_flow/check_bfs.json'}")


if __name__ == "__main__":
    main()
