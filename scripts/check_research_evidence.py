import copy
import json
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.build_research_evidence import build_evidence


def load(path):
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


def finding(evidence, api, kind):
    return next(item for item in evidence["findings"] if item["browser_observation"]["api_method"] == api and item["browser_observation"]["observation_kind"] == kind)


def main():
    interaction_crawl = load("data/raw/validator_navigation_menu/interaction_surface_crawl.json")
    link_validation = load("data/raw/validator_navigation_menu/safe_link_prefix.json")
    interaction = build_evidence(
        interaction_crawl,
        "data/raw/validator_navigation_menu/interaction_surface_crawl.json",
        [{"reference": "data/raw/validator_navigation_menu/safe_link_prefix.json", "report": link_validation}]
    )
    canvas = finding(interaction, "HTMLCanvasElement.prototype.toDataURL", "newly_attributed_action")
    if canvas["interaction_path"][-1] != "runCanvas" or canvas["deterministic_validation"]["status"] != "linked":
        raise SystemExit("Validated Canvas observation was not linked")
    result = canvas["deterministic_validation"]["result"]
    if result["assessment"] != "reproducible_action_associated" or result["conditions"]["full_path"]["target_event_trials"] != 5 or result["conditions"]["prefix_control"]["target_event_trials"] != 0 or result["conditions"]["no_action_control"]["target_event_trials"] != 0:
        raise SystemExit("Validation condition results were not preserved")
    if canvas["behavior_purpose"] != {"classification": "unknown", "evaluation_status": "not_evaluated"}:
        raise SystemExit("Behavior purpose was inferred")

    dynamic = build_evidence(load("data/raw/dynamic_panels/check_bfs.json"), "data/raw/dynamic_panels/check_bfs.json", [])
    if finding(dynamic, "HTMLCanvasElement.prototype.toDataURL", "newly_attributed_action")["deterministic_validation"]["status"] != "missing":
        raise SystemExit("Unvalidated observation was not preserved")

    incomplete_report = copy.deepcopy(load("data/raw/validator_navigation_menu/changed_link.json"))
    incomplete_report["interaction_path"] = canvas["interaction_path"]
    incomplete_report["target_api"] = canvas["browser_observation"]["api_method"]
    incomplete = build_evidence(
        interaction_crawl,
        "data/raw/validator_navigation_menu/interaction_surface_crawl.json",
        [{"reference": "incomplete.json", "report": incomplete_report}]
    )
    incomplete_canvas = finding(incomplete, "HTMLCanvasElement.prototype.toDataURL", "newly_attributed_action")
    if incomplete_canvas["deterministic_validation"]["result"]["assessment"] != "inconclusive" or incomplete_canvas["deterministic_validation"]["result"]["incomplete_trials"] != 1:
        raise SystemExit("Incomplete validation became a negative result")

    multi_page = build_evidence(load("data/raw/multi_page_crawl.json"), "data/raw/multi_page_crawl.json", [])
    navigation = finding(multi_page, "HTMLCanvasElement.prototype.toDataURL", "navigation_load")
    if navigation["deterministic_validation"]["status"] != "not_applicable_navigation_load" or navigation["observation_context"]["final_action_attribution_complete"]:
        raise SystemExit("Navigation-load event became an action finding")

    portability = build_evidence(load("data/raw/validator_portability/alternate_crawl.json"), "data/raw/validator_portability/alternate_crawl.json", [])
    initial = finding(portability, "CanvasRenderingContext2D.prototype.getImageData", "initial_load")
    later = finding(portability, "HTMLCanvasElement.prototype.toDataURL", "newly_attributed_action")
    if initial["interaction_path"] or later["interaction_path"] != ["openValidatorPanel", "runValidatorCanvas"]:
        raise SystemExit("Initial and later API observations were merged")

    ambiguous = build_evidence(
        interaction_crawl,
        "data/raw/validator_navigation_menu/interaction_surface_crawl.json",
        [
            {"reference": "one.json", "report": link_validation},
            {"reference": "two.json", "report": link_validation}
        ]
    )
    if finding(ambiguous, "HTMLCanvasElement.prototype.toDataURL", "newly_attributed_action")["deterministic_validation"]["status"] != "ambiguous_match":
        raise SystemExit("Ambiguous validation was linked arbitrarily")

    minimal = build_evidence({
        "starting_url": "http://127.0.0.1:8000/minimal?secret=value",
        "api_observations": [{
            "path": ['link:{"name":"Information","url":"http://127.0.0.1:8000/minimal?secret=value"}'],
            "events": [{"api": "HTMLCanvasElement.prototype.toDataURL", "timestamp_ms": 1}]
        }]
    }, "minimal.json", [])
    if not minimal["findings"] or minimal["source_experiment"]["starting_url"] != "http://127.0.0.1:8000/minimal":
        raise SystemExit("Missing optional fields were not handled")
    if "secret=value" in json.dumps(minimal):
        raise SystemExit("Sensitive query data was exported")

    repeated = build_evidence(
        interaction_crawl,
        "data/raw/validator_navigation_menu/interaction_surface_crawl.json",
        [{"reference": "data/raw/validator_navigation_menu/safe_link_prefix.json", "report": link_validation}]
    )
    if interaction != repeated:
        raise SystemExit("Evidence output was not reproducible")

    output = ROOT / "data/raw/research_evidence/check_research_evidence.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(interaction, indent=2) + "\n", encoding="utf-8")
    print("Research evidence check")
    print(f"Findings: {len(interaction['findings'])}")
    print(f"Canvas assessment: {result['assessment']}")
    print(f"Evidence: {output}")


if __name__ == "__main__":
    main()
