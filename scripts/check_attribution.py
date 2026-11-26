import json
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
URL = "http://127.0.0.1:8000/attribution"
OUTPUT = "data/raw/attribution_crawl.json"
FP_OUTPUT = "data/raw/attribution_fp_guided.json"
TO_DATA_URL = "HTMLCanvasElement.prototype.toDataURL"
GET_IMAGE_DATA = "CanvasRenderingContext2D.prototype.getImageData"


def run_crawl(strategy, output):
    result = subprocess.run(
        [
            sys.executable,
            "scripts/crawl_journey.py",
            "--url",
            URL,
            "--output",
            output,
            "--max-depth",
            "2",
            "--max-states",
            "10",
            "--max-expansions",
            "10",
            "--strategy",
            strategy,
            "--seed",
            "42"
        ],
        cwd=ROOT,
        text=True,
        capture_output=True
    )

    if result.returncode != 0:
        raise SystemExit(result.stderr or result.stdout)

    return json.loads((ROOT / output).read_text(encoding="utf-8"))


def event_apis(events):
    return [event["api"] for event in events]


def trace_events(state, prefix):
    for item in state["interaction_trace"]:
        if item["action_prefix"] == prefix:
            return item["events"]

    raise SystemExit(f"Missing trace for {prefix}")


def main():
    crawler_source = (ROOT / "scripts" / "crawl_journey.py").read_text(encoding="utf-8")

    if "openPanel" in crawler_source or "openDetails" in crawler_source or "openAnalysis" in crawler_source:
        raise SystemExit("Crawler contains hardcoded attribution button IDs")

    evidence = run_crawl("bfs", OUTPUT)
    fp_evidence = run_crawl("fp_guided", FP_OUTPUT)
    states = {state["heading"]: state for state in evidence["states"]}
    expected_paths = {
        "Attribution Home": [],
        "Attribution Panel": ["openPanel"],
        "Attribution Details": ["openPanel", "openDetails"],
        "Attribution Analysis": ["openPanel", "openAnalysis"]
    }

    if len(states) != 4 or len({state["id"] for state in evidence["states"]}) != 4:
        raise SystemExit("Crawler did not discover four unique states")
    if evidence["errors"] or evidence["summary"]["expansions_attempted"] > evidence["limits"]["max_expansions"]:
        raise SystemExit("Crawler did not respect attribution limits")

    for heading, path in expected_paths.items():
        if states.get(heading, {}).get("path") != path:
            raise SystemExit(f"Unexpected path for {heading}")
        if not states[heading]["attribution_complete"]:
            raise SystemExit(f"Incomplete attribution for {heading}")

    home = states["Attribution Home"]
    panel = states["Attribution Panel"]
    details = states["Attribution Details"]
    analysis = states["Attribution Analysis"]

    if event_apis(home["events"]) != []:
        raise SystemExit("Homepage recorded attributed events")
    if event_apis(panel["events"]) != [TO_DATA_URL]:
        raise SystemExit("Panel did not record one toDataURL event")
    if event_apis(details["events"]) != []:
        raise SystemExit("Details incorrectly attributed the Panel event")
    if event_apis(analysis["events"]) != [GET_IMAGE_DATA]:
        raise SystemExit("Analysis did not record one getImageData event")
    if event_apis(trace_events(details, ["openPanel"])) != [TO_DATA_URL]:
        raise SystemExit("Details trace did not retain the Panel event")
    if event_apis(trace_events(details, ["openPanel", "openDetails"])) != []:
        raise SystemExit("Details final action recorded unexpected events")
    if event_apis(trace_events(analysis, ["openPanel"])) != [TO_DATA_URL]:
        raise SystemExit("Analysis trace did not retain the Panel event")
    if event_apis(trace_events(analysis, ["openPanel", "openAnalysis"])) != [GET_IMAGE_DATA]:
        raise SystemExit("Analysis final action did not record getImageData")
    if event_apis(details["raw_replay_events"]) != [TO_DATA_URL]:
        raise SystemExit("Details raw replay evidence is incorrect")
    if event_apis(analysis["raw_replay_events"]) != [TO_DATA_URL, GET_IMAGE_DATA]:
        raise SystemExit("Analysis raw replay evidence is incorrect")

    fp_states = {state["heading"]: state for state in fp_evidence["states"]}
    panel_id = fp_states["Attribution Panel"]["id"]
    panel_children = [
        decision for decision in fp_evidence["fp_guided_decisions"]
        if len(decision["path"]) == 2 and decision["path"][:1] == ["openPanel"]
    ]

    if event_apis(fp_states["Attribution Panel"]["events"]) != [TO_DATA_URL]:
        raise SystemExit("FP-Guided Panel attribution is incorrect")
    if len(panel_children) != 2:
        raise SystemExit("FP-Guided did not select both Panel children")

    for decision in panel_children:
        evidence_used = decision["previously_available_evidence"]

        if decision["distinct_parent_api_method_count"] != 1:
            raise SystemExit("FP-Guided did not use Panel API feedback")
        if evidence_used["parent_observed_api_methods"] != [TO_DATA_URL]:
            raise SystemExit("FP-Guided used incorrect parent API evidence")
        if decision["priority_score"] != decision["generic_novelty_score"] + decision["api_feedback_bonus"]:
            raise SystemExit("FP-Guided Panel score is incorrect")

    if panel_id not in {transition["from"] for transition in fp_evidence["transitions"]}:
        raise SystemExit("FP-Guided Panel transitions are missing")

    print("Attribution check")
    print(f"States discovered: {len(states)}")
    print(f"Panel events: {len(panel['events'])}")
    print(f"Details events: {len(details['events'])}")
    print(f"Analysis events: {len(analysis['events'])}")
    print(f"Evidence: {ROOT / OUTPUT}")


if __name__ == "__main__":
    main()
