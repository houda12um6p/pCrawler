import hashlib
import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from agents.exploration_agent import request_decision
from scripts.evaluate_agent_order_bias import candidate_orders, reordered_candidates, select_snapshots, summarize


SOURCE = ROOT / "data" / "raw" / "agent_visual_feedback_v2.json"


class InvalidHandler(BaseHTTPRequestHandler):
    def do_POST(self):
        body = json.dumps({
            "model": "invalid-model",
            "choices": [{"message": {"content": json.dumps({"selected_candidate_index": 99, "reason": "Invalid"})}}]
        }).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format, *args):
        return


def main():
    before = hashlib.sha256(SOURCE.read_bytes()).hexdigest()
    snapshots = select_snapshots([SOURCE])
    after = hashlib.sha256(SOURCE.read_bytes()).hexdigest()

    if before != after:
        raise SystemExit("Source evidence was modified")
    if len(snapshots) != 3:
        raise SystemExit("Expected three snapshots")

    for snapshot in snapshots:
        orders = candidate_orders(snapshot, 42)
        if len({tuple(order) for _, order in orders}) != 4:
            raise SystemExit("Candidate orders are not distinct")
        original = {candidate["original_position"]: {key: value for key, value in candidate.items() if key != "index"} for candidate in snapshot["candidates"]}

        for _, order in orders:
            candidates = reordered_candidates(snapshot, order)
            if [candidate["index"] for candidate in candidates] != list(range(len(candidates))):
                raise SystemExit("Displayed indices were not reassigned")
            for candidate in candidates:
                preserved = {key: value for key, value in candidate.items() if key != "index"}
                if preserved != original[candidate["original_position"]]:
                    raise SystemExit("Candidate content changed during permutation")

    records = [{
        "snapshot_id": snapshots[0]["id"],
        "valid": True,
        "selected_displayed_index": 1,
        "selected_original_path": snapshots[0]["candidates"][2]["path"],
        "request_latency_seconds": 1.0,
        "token_usage": {"total_tokens": 10},
        "permutation_id": "original",
        "explanation_flags": []
    }, {
        "snapshot_id": snapshots[0]["id"],
        "valid": False,
        "selected_displayed_index": None,
        "selected_original_path": None,
        "request_latency_seconds": None,
        "token_usage": None,
        "permutation_id": "original",
        "error_type": "LLM selected an unavailable candidate index"
    }]
    summary = summarize([snapshots[0]], records)

    if summary["requests_attempted"] != 2 or summary["successful_requests"] != 1 or summary["failed_requests"] != 1:
        raise SystemExit("Summary counts do not match records")

    server = HTTPServer(("127.0.0.1", 0), InvalidHandler)
    thread = threading.Thread(target=server.serve_forever)
    thread.start()
    candidates = reordered_candidates(snapshots[0], candidate_orders(snapshots[0], 42)[0][1])

    try:
        request_decision({
            "base_url": f"http://127.0.0.1:{server.server_port}/v1",
            "model": "invalid-model",
            "api_key": "",
            "timeout": 15.0
        }, candidates, snapshots[0]["remaining_budget"])
    except RuntimeError as error:
        if str(error) != "LLM selected an unavailable candidate index":
            raise SystemExit("Invalid response produced an unexpected error")
    else:
        raise SystemExit("Invalid response was accepted")
    finally:
        server.shutdown()
        server.server_close()
        thread.join()

    print("Agent order-bias check")
    print(f"Snapshots: {len(snapshots)}")
    print("Distinct orders: 4")
    print("Invalid response: rejected")


if __name__ == "__main__":
    main()
