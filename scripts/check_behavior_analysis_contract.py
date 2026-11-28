import copy
import json
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from agents.behavior_analysis_baseline import build_output
from agents.behavior_analysis_contract import validate_analysis
from scripts.build_research_evidence import build_evidence


def load(path):
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


def expect_invalid(analysis, finding):
    try:
        validate_analysis(analysis, finding)
    except (ValueError, TypeError):
        return
    raise SystemExit("Invalid analysis was accepted")


def main():
    crawl = load("data/raw/validator_navigation_menu/interaction_surface_crawl.json")
    validation = load("data/raw/validator_navigation_menu/safe_link_prefix.json")
    evidence = build_evidence(crawl, "data/raw/validator_navigation_menu/interaction_surface_crawl.json", [{
        "reference": "data/raw/validator_navigation_menu/safe_link_prefix.json",
        "report": validation
    }])
    source_before = copy.deepcopy(evidence["findings"])
    output = build_output(evidence)
    annotation = output["annotations"][0]["analysis"]
    source = evidence["findings"][0]
    if annotation["classification"] != "insufficient_evidence" or annotation["evidence_sufficiency"]["status"] != "insufficient":
        raise SystemExit("Baseline did not abstain conservatively")
    if annotation["finding_id"] != source["finding_id"] or "data/raw/validator_navigation_menu/interaction_surface_crawl.json" not in annotation["source_references"]:
        raise SystemExit("Analysis does not reference the source finding")
    if evidence["findings"] != source_before or source["behavior_purpose"]["classification"] != "unknown":
        raise SystemExit("Analysis modified the source finding")

    reproducible = copy.deepcopy(annotation)
    reproducible["classification"] = "potentially_fingerprinting_related"
    reproducible["supporting_evidence"] = [{"source_field": "deterministic_validation.result.assessment", "statement": "The action association reproduced in the validation trials."}]
    reproducible["evidence_sufficiency"] = {"status": "sufficient", "explanation": "This supports reproducibility only, not purpose."}
    if validate_analysis(reproducible, source)["classification"] != "potentially_fingerprinting_related":
        raise SystemExit("Well-formed hypothesis annotation was rejected")

    initial = next(item for item in build_output(build_evidence(
        load("data/raw/validator_portability/alternate_crawl.json"),
        "data/raw/validator_portability/alternate_crawl.json",
        []
    ))["annotations"] if item["observed_api"] == "CanvasRenderingContext2D.prototype.getImageData")
    if initial["analysis"]["classification"] != "insufficient_evidence" or "observation_kind" not in initial["available_evidence_dimensions"]:
        raise SystemExit("Initial-load-only context was overclassified")

    multi = build_output(build_evidence(load("data/raw/multi_page_crawl.json"), "data/raw/multi_page_crawl.json", []))
    navigation = next(item for item in multi["annotations"] if item["analysis"]["finding_id"] == next(
        finding["finding_id"] for finding in build_evidence(load("data/raw/multi_page_crawl.json"), "data/raw/multi_page_crawl.json", [])["findings"]
        if finding["browser_observation"]["observation_kind"] == "navigation_load"
    ))
    if navigation["analysis"]["classification"] != "insufficient_evidence":
        raise SystemExit("Navigation observation was overclassified")

    incomplete_finding = copy.deepcopy(source)
    incomplete_finding["deterministic_validation"] = {
        "status": "linked",
        "result": {"assessment": "inconclusive", "incomplete_trials": 1}
    }
    incomplete_output = build_output({"schema_version": "1.0", "findings": [incomplete_finding]})
    if incomplete_output["annotations"][0]["validation_assessment"] != "inconclusive" or incomplete_output["annotations"][0]["analysis"]["classification"] != "insufficient_evidence":
        raise SystemExit("Incomplete validation was treated as a negative observation")

    context_source = copy.deepcopy(source)
    context_source["analysis_context"] = {"functional_context": "The supplied synthetic context says this operation renders a visible chart."}
    context_supported = copy.deepcopy(annotation)
    context_supported["classification"] = "likely_benign"
    context_supported["supporting_evidence"] = [{"source_field": "analysis_context.functional_context", "statement": "The supplied synthetic context describes rendering a visible chart."}]
    context_supported["evidence_sufficiency"] = {"status": "sufficient", "explanation": "The constructed example includes independent functional context."}
    validate_analysis(context_supported, context_source)
    fingerprint_source = copy.deepcopy(source)
    fingerprint_source["analysis_context"] = {"data_transmission": "The constructed context records transmission of a derived graphics summary to a measurement endpoint."}
    fingerprint_hypothesis = copy.deepcopy(annotation)
    fingerprint_hypothesis["classification"] = "potentially_fingerprinting_related"
    fingerprint_hypothesis["supporting_evidence"] = [{"source_field": "analysis_context.data_transmission", "statement": "The constructed context records transmission of a derived graphics summary."}]
    fingerprint_hypothesis["evidence_sufficiency"] = {"status": "sufficient", "explanation": "Constructed example supplies relevant context beyond this API name."}
    validate_analysis(fingerprint_hypothesis, fingerprint_source)

    invalid = copy.deepcopy(annotation)
    invalid["classification"] = "confirmed_fingerprinting"
    expect_invalid(invalid, source)
    invalid = copy.deepcopy(annotation)
    invalid["finding_id"] = "finding-other"
    expect_invalid(invalid, source)
    invalid = copy.deepcopy(annotation)
    invalid["supporting_evidence"] = [{"source_field": "invented.hidden_ground_truth", "statement": "A fabricated claim."}]
    expect_invalid(invalid, source)
    invalid = copy.deepcopy(annotation)
    invalid["source_references"] = ["unlisted.json"]
    expect_invalid(invalid, source)

    privacy_source = copy.deepcopy(source)
    privacy_source["interaction_path"] = ['link:{"name":"Info","url":"http://user:pass@127.0.0.1:8000/path?token=secret"}']
    privacy_source["source_references"] = {"crawl_report": "safe.json"}
    privacy_evidence = {"schema_version": "1.0", "findings": [privacy_source]}
    privacy_output = build_output(privacy_evidence)
    serialized = json.dumps(privacy_output)
    if any(value in serialized for value in ["user", "pass", "token=secret", "cookie", "raw_fingerprint"]):
        raise SystemExit("Analysis output contains sensitive values")

    repeated = build_output(evidence)
    if output != repeated:
        raise SystemExit("Baseline output is not deterministic")
    result_path = ROOT / "data/raw/behavior_analysis/check_output.json"
    result_path.parent.mkdir(parents=True, exist_ok=True)
    result_path.write_text(json.dumps(output, indent=2) + "\n", encoding="utf-8")
    print("Behavior analysis contract check")
    print(f"Actual findings abstained: {len(output['annotations'])}")
    print("Constructed benign and fingerprinting-related hypotheses validated")
    print(f"Evidence: {result_path}")


if __name__ == "__main__":
    main()
