import json
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
URL = "http://127.0.0.1:8000/branching"
OUTPUT = "data/raw/branching_crawl.json"
TO_DATA_URL_API = "HTMLCanvasElement.prototype.toDataURL"


def main():
    result = subprocess.run(
        [
            sys.executable,
            "scripts/crawl_journey.py",
            "--url",
            URL,
            "--output",
            OUTPUT,
            "--max-depth",
            "2",
            "--max-states",
            "10"
        ],
        cwd=ROOT,
        text=True,
        capture_output=True
    )

    if result.returncode != 0:
        raise SystemExit(result.stderr or result.stdout)

    evidence_path = ROOT / OUTPUT
    evidence = json.loads(evidence_path.read_text(encoding="utf-8"))
    states = evidence["states"]
    headings = {state["heading"]: state for state in states}
    expected_paths = {
        (),
        ("browseProducts",),
        ("aboutStore",),
        ("getHelp",),
        ("browseProducts", "compareProducts"),
        ("browseProducts", "viewSpecs")
    }

    if len(states) != 6 or len({state["id"] for state in states}) != 6:
        raise SystemExit("Crawler did not discover six unique states")
    if {tuple(state["path"]) for state in states} != expected_paths:
        raise SystemExit("Crawler did not discover the expected branches")
    if {state["heading"] for state in states} != {
        "Welcome to the Store",
        "Product Details",
        "About Store",
        "Help Center",
        "Product Comparison",
        "Product Specifications"
    }:
        raise SystemExit("Crawler did not discover the expected headings")

    comparison = headings["Product Comparison"]
    homepage = headings["Welcome to the Store"]

    if comparison["path"] != ["browseProducts", "compareProducts"]:
        raise SystemExit("Comparison state used an unexpected path")
    if [event["api"] for event in comparison["events"]] != [TO_DATA_URL_API]:
        raise SystemExit("Comparison state did not record one toDataURL event")
    if any(state["events"] for state in states if state["id"] != comparison["id"]):
        raise SystemExit("A non-comparison state recorded Canvas events")
    if sum(state["heading"] == "Welcome to the Store" for state in states) != 1:
        raise SystemExit("Homepage was recorded more than once")
    if not any(
        transition["action"] == "backHome" and transition["to"] == homepage["id"]
        for transition in evidence["transitions"]
    ):
        raise SystemExit("Crawler did not return to the existing Homepage state")
    if evidence["summary"]["states_discovered"] > evidence["limits"]["max_states"]:
        raise SystemExit("Crawler exceeded the state limit")
    if any(len(state["path"]) > evidence["limits"]["max_depth"] for state in states):
        raise SystemExit("Crawler exceeded the depth limit")
    if evidence["errors"]:
        raise SystemExit("Crawler recorded exploration errors")

    print("Branching BFS check")
    print(f"States discovered: {len(states)}")
    print(f"Comparison path: {comparison['path']}")
    print(f"Comparison events: {len(comparison['events'])}")
    print(f"Evidence: {evidence_path}")


if __name__ == "__main__":
    main()
