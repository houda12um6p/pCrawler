import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from agents.behavior_analysis_contract import ANALYSIS_SCHEMA_VERSION, validate_analysis


DIMENSIONS = {
    "api_method": "browser_observation.api_method",
    "observation_kind": "browser_observation.observation_kind",
    "event_count": "browser_observation.event_count",
    "interaction_path": "interaction_path",
    "validation_assessment": "deterministic_validation.result.assessment",
    "script_provenance": None,
    "api_argument_characteristics": None,
    "script_purpose_context": "analysis_context.script_purpose",
    "cross_event_patterns": "analysis_context.related_api_sequence",
    "data_transmission": "analysis_context.data_transmission",
    "functional_context": "analysis_context.functional_context"
}


def read_evidence(path):
    try:
        evidence = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise SystemExit(f"Unable to read research evidence: {error}") from error
    if not isinstance(evidence, dict) or evidence.get("schema_version") != "1.0" or not isinstance(evidence.get("findings"), list):
        raise SystemExit("Input must use research evidence schema 1.0")
    return evidence


def field_value(finding, reference):
    value = finding
    for part in reference.split("."):
        if not isinstance(value, dict) or part not in value:
            return None
        value = value[part]
    return value


def annotate(finding):
    available = [name for name, reference in DIMENSIONS.items() if reference and field_value(finding, reference) is not None]
    missing = [name for name, reference in DIMENSIONS.items() if reference is None or field_value(finding, reference) is None]
    validation = finding.get("deterministic_validation", {})
    context = finding.get("analysis_context", {})
    purpose_fields = ["functional_context", "related_api_sequence", "data_transmission", "script_purpose"]
    if not isinstance(context, dict) or not any(context.get(field) for field in purpose_fields):
        missing.append("application_purpose_evidence")
    result = {
        "analysis_schema_version": ANALYSIS_SCHEMA_VERSION,
        "finding_id": finding.get("finding_id"),
        "classification": "insufficient_evidence",
        "evidence_sufficiency": {
            "status": "insufficient",
            "explanation": "Available observation and validation fields do not establish behavior purpose."
        },
        "supporting_evidence": [],
        "contradictory_evidence": [],
        "missing_evidence": sorted(set(missing)),
        "limitations": [
            f"Validation status is {validation.get('status', 'not recorded')} and does not determine purpose.",
            "API method and interaction association alone do not establish intent.",
            "The deterministic baseline abstains even when supplemental context is present."
        ],
        "source_references": [
            reference for reference in finding.get("source_references", {}).values()
            if isinstance(reference, str)
        ]
    }
    validate_analysis(result, finding)
    return result, sorted(available)


def build_output(evidence):
    annotations = []
    for finding in evidence["findings"]:
        annotation, available = annotate(finding)
        validation = finding.get("deterministic_validation", {})
        validation_result = validation.get("result") if isinstance(validation, dict) else None
        assessment = validation_result.get("assessment", validation.get("status", "not recorded")) if isinstance(validation_result, dict) else validation.get("status", "not recorded") if isinstance(validation, dict) else "not recorded"
        annotations.append({
            "finding_id": finding.get("finding_id"),
            "observed_api": finding.get("browser_observation", {}).get("api_method", "not recorded"),
            "validation_assessment": assessment,
            "available_evidence_dimensions": available,
            "missing_evidence_dimensions": annotation["missing_evidence"],
            "analysis": annotation
        })
    return {
        "analysis_schema_version": ANALYSIS_SCHEMA_VERSION,
        "source_schema_version": evidence["schema_version"],
        "source_references": evidence.get("source_references", {}),
        "annotations": annotations
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    output = build_output(read_evidence(args.input))
    path = Path(args.output)
    if path.exists():
        raise SystemExit("Output already exists; choose a new filename")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(output, indent=2) + "\n", encoding="utf-8")
    print(f"Analyzed findings: {len(output['annotations'])}")
    print(f"Evidence saved: {path}")


if __name__ == "__main__":
    main()
