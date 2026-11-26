import json
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
URL = "http://127.0.0.1:8000/multi-page"
OUTPUT = "data/raw/multi_page_crawl.json"
TO_DATA_URL = "HTMLCanvasElement.prototype.toDataURL"
GET_IMAGE_DATA = "CanvasRenderingContext2D.prototype.getImageData"


def event_apis(events):
    return [event["api"] for event in events]


def navigation_for_path(evidence, path):
    return [
        observation for observation in evidence["navigation_observations"]
        if observation["action_prefix"] == path
    ]


def main():
    crawler_source = (ROOT / "scripts" / "crawl_journey.py").read_text(encoding="utf-8")

    if "openProducts" in crawler_source or "openDetails" in crawler_source or "reloadProducts" in crawler_source:
        raise SystemExit("Crawler contains hardcoded multi-page button IDs")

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
            "10",
            "--max-expansions",
            "10"
        ],
        cwd=ROOT,
        text=True,
        capture_output=True
    )

    if result.returncode != 0:
        raise SystemExit(result.stderr or result.stdout)

    evidence = json.loads((ROOT / OUTPUT).read_text(encoding="utf-8"))
    states = {state["heading"]: state for state in evidence["states"]}
    expected_paths = {
        "Multi Page Home": [],
        "Multi Page Products": ["openProducts"],
        "Multi Page Details": ["openProducts", "openDetails"]
    }

    if len(states) != 3 or len({state["id"] for state in evidence["states"]}) != 3:
        raise SystemExit("Crawler did not discover three unique states")
    if evidence["errors"]:
        raise SystemExit("Crawler recorded multi-page errors")
    if evidence["summary"]["expansions_attempted"] > evidence["limits"]["max_expansions"]:
        raise SystemExit("Crawler exceeded the expansion limit")

    for heading, path in expected_paths.items():
        if states.get(heading, {}).get("path") != path:
            raise SystemExit(f"Unexpected path for {heading}")

    home = states["Multi Page Home"]
    products = states["Multi Page Products"]
    details = states["Multi Page Details"]

    if home["url"] != URL or products["url"] != f"{URL}/products" or details["url"] != f"{URL}/details":
        raise SystemExit("State URLs are incorrect")
    if products["events"] or details["events"]:
        raise SystemExit("Document-load events were attributed to same-document actions")
    if products["attribution_complete"] or details["attribution_complete"]:
        raise SystemExit("Navigation attribution was incorrectly reported as complete")
    if evidence["summary"]["api_events"] != 0:
        raise SystemExit("Navigation-load events were counted as action events")

    products_navigation = navigation_for_path(evidence, ["openProducts"])
    details_navigation = navigation_for_path(evidence, ["openProducts", "openDetails"])
    reload_navigation = navigation_for_path(evidence, ["openProducts", "reloadProducts"])

    if not products_navigation or not details_navigation or not reload_navigation:
        raise SystemExit("Crawler did not record the expected navigations")

    for observation in products_navigation:
        if (
            observation["source_url"] != URL
            or observation["destination_url"] != f"{URL}/products"
            or observation["document_change_type"] != "different_url"
            or event_apis(observation["events"]) != [TO_DATA_URL]
            or observation["attribution_complete"]
        ):
            raise SystemExit("Products navigation evidence is incorrect")

    for observation in details_navigation:
        if (
            observation["source_url"] != f"{URL}/products"
            or observation["destination_url"] != f"{URL}/details"
            or observation["document_change_type"] != "different_url"
            or event_apis(observation["events"]) != [GET_IMAGE_DATA]
            or observation["attribution_complete"]
        ):
            raise SystemExit("Details navigation evidence is incorrect")

    for observation in reload_navigation:
        if (
            observation["source_url"] != f"{URL}/products"
            or observation["destination_url"] != f"{URL}/products"
            or observation["document_change_type"] != "same_url_reload"
            or observation["source_document_id"] == observation["destination_document_id"]
            or event_apis(observation["events"]) != [TO_DATA_URL]
        ):
            raise SystemExit("Same-URL reload evidence is incorrect")

    reload_transition = next(
        transition for transition in evidence["transitions"]
        if transition["action"] == "reloadProducts"
    )

    if reload_transition["to"] != products["id"]:
        raise SystemExit("Reload created a duplicate website state")

    print("Multi-page navigation check")
    print(f"States discovered: {len(states)}")
    print(f"Products load events: {len(products_navigation[0]['events'])}")
    print(f"Details load events: {len(details_navigation[0]['events'])}")
    print(f"Reload document changed: {reload_navigation[0]['source_document_id'] != reload_navigation[0]['destination_document_id']}")
    print(f"Evidence: {ROOT / OUTPUT}")


if __name__ == "__main__":
    main()
