import json
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
FLOW_URL = "http://127.0.0.1:8000/readiness-flow"
EMPTY_URL = "http://127.0.0.1:8000/readiness-empty"
REDIRECT_URL = "http://127.0.0.1:8000/network-scope/redirect"
TO_DATA_URL = "HTMLCanvasElement.prototype.toDataURL"


def crawl(url, output, navigation_wait="domcontentloaded"):
    result = subprocess.run([
        sys.executable,
        "scripts/crawl_journey.py",
        "--url", url,
        "--output", output,
        "--max-depth", "1",
        "--max-states", "10",
        "--max-expansions", "5",
        "--navigation-wait", navigation_wait
    ], cwd=ROOT, text=True, capture_output=True)

    if result.returncode != 0:
        raise SystemExit(result.stderr or result.stdout)

    return json.loads((ROOT / output).read_text(encoding="utf-8"))


def main():
    source = (ROOT / "scripts" / "crawl_journey.py").read_text(encoding="utf-8")
    if "runReadinessCanvas" in source or "Readiness Flow" in source:
        raise SystemExit("Crawler contains fixture-specific readiness logic")

    evidence = crawl(FLOW_URL, "data/raw/readiness_flow/check_domcontentloaded.json")
    empty = crawl(EMPTY_URL, "data/raw/readiness_flow/check_empty.json")
    networkidle = crawl(FLOW_URL, "data/raw/readiness_flow/check_networkidle.json", "networkidle")
    redirect = crawl(REDIRECT_URL, "data/raw/readiness_flow/check_redirect.json")
    states = {tuple(state["path"]): state for state in evidence["states"]}
    home = states[()]
    result = states[("runReadinessCanvas",)]

    if len(evidence["states"]) != 2 or evidence["errors"]:
        raise SystemExit("DOM-content-loaded crawl did not discover readiness states")
    if home["buttons"] != ["runReadinessCanvas"] or result["buttons"]:
        raise SystemExit("Delayed action was not discovered or replayed")
    if [event["api"] for event in home["events"]] or [event["api"] for event in result["events"]] != [TO_DATA_URL]:
        raise SystemExit("Canvas attribution is incorrect")
    if evidence["summary"]["api_events"] != 1 or result["raw_replay_events"] != result["events"]:
        raise SystemExit("Raw and newly attributed event counts are incorrect")
    if not all(request["reason"] == "method_not_allowed" and request["method"] == "POST" for request in evidence["blocked_requests"]):
        raise SystemExit("Background POST requests were not blocked")
    if not all(item["navigation_wait"] == "domcontentloaded" and item["document_ready"] and item["snapshot_collected"] for item in evidence["readiness_diagnostics"]):
        raise SystemExit("Readiness diagnostics are incomplete")
    if evidence["summary"]["expansions_attempted"] > evidence["limits"]["max_expansions"]:
        raise SystemExit("Readiness crawl exceeded its expansion budget")

    if len(empty["states"]) != 1 or empty["errors"] or empty["states"][0]["buttons"]:
        raise SystemExit("Empty successful page was treated as a failure")
    if empty["readiness_diagnostics"][0]["supported_actions_found"]:
        raise SystemExit("Empty page readiness diagnostic is incorrect")

    if networkidle["states"] or not networkidle["errors"]:
        raise SystemExit("Network-idle mode did not retain the expected timeout behavior")
    if networkidle["readiness_diagnostics"][0]["failure_reason"] != "navigation_milestone_timeout":
        raise SystemExit("Network-idle timeout was not diagnosed")
    if networkidle["summary"]["elapsed_seconds"] > 10:
        raise SystemExit("Network-idle timeout was not bounded")

    if redirect["states"] or not redirect["errors"]:
        raise SystemExit("Blocked redirect was treated as a valid state")
    if redirect["readiness_diagnostics"][0]["failure_reason"] != "navigation_request_failure":
        raise SystemExit("Navigation request failure was not diagnosed")
    if not any(request["reason"] == "redirect_not_allowed" for request in redirect["blocked_requests"]):
        raise SystemExit("Blocked redirect was not recorded")

    print("Page readiness check")
    print(f"DOM states: {len(evidence['states'])}")
    print(f"DOM Canvas events: {evidence['summary']['api_events']}")
    print(f"Background POST blocks: {len(evidence['blocked_requests'])}")
    print(f"Network-idle failure: {networkidle['readiness_diagnostics'][0]['failure_reason']}")


if __name__ == "__main__":
    main()
