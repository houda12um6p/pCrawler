import json
import subprocess
import sys
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.summarize_pilot import build_summary, sanitized_url


def main():
    network_path = ROOT / "data/raw/network_scope/check_bfs.json"
    dialog_path = ROOT / "data/raw/dialog_flow/bfs_demo.json"
    agent_path = ROOT / "data/raw/agent_visual_feedback_v2.json"

    for path in [network_path, dialog_path, agent_path]:
        if not path.exists():
            raise SystemExit(f"Required local evidence is unavailable: {path}")

    network = build_summary(json.loads(network_path.read_text(encoding="utf-8")))
    dialog = build_summary(json.loads(dialog_path.read_text(encoding="utf-8")))
    agent = build_summary(json.loads(agent_path.read_text(encoding="utf-8")))
    minimal = build_summary({"starting_url": "https://user:secret@example.test/path?token=value"})

    if network["blocked_requests"] == "not recorded" or not network["blocked_request_reasons"]:
        raise SystemExit("Blocked requests were not summarized")
    if dialog["blocked_requests"] != "not recorded" or dialog["strategy"] != "bfs":
        raise SystemExit("Missing network fields were not handled")
    if agent["strategy"] != "agent" or agent["agent"]["successful_calls"] == "not recorded":
        raise SystemExit("Agent evidence was not summarized")
    if minimal["states_discovered"] != "not recorded" or minimal["authorized_origin"] != "not recorded":
        raise SystemExit("Incomplete evidence was not handled")
    if sanitized_url("https://user:secret@example.test/path?token=value") != "https://example.test/path":
        raise SystemExit("Sensitive URL information was not sanitized")

    with tempfile.TemporaryDirectory() as directory:
        output = Path(directory) / "summary.json"
        result = subprocess.run([
            sys.executable,
            "scripts/summarize_pilot.py",
            str(network_path),
            "--output", str(output)
        ], cwd=ROOT, text=True, capture_output=True)

        if result.returncode != 0 or not output.exists() or "Newly attributed API observations" not in result.stdout:
            raise SystemExit(result.stderr or result.stdout)
        saved = json.loads(output.read_text(encoding="utf-8"))
        if saved != network:
            raise SystemExit("Saved pilot summary differs from terminal summary")

    print("Pilot summary check")
    print(f"Network blocked requests: {network['blocked_requests']}")
    print(f"Dialog API observations: {dialog['newly_attributed_api_observations']}")
    print(f"Agent calls: {agent['agent']['successful_calls']}")


if __name__ == "__main__":
    main()
