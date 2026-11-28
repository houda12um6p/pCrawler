import copy


ANALYSIS_SCHEMA_VERSION = "1.0"
CLASSIFICATIONS = {"likely_benign", "potentially_fingerprinting_related", "insufficient_evidence"}
SOURCE_FIELDS = {
    "browser_observation.api_method",
    "browser_observation.event_count",
    "browser_observation.observation_kind",
    "interaction_path",
    "deterministic_validation.status",
    "deterministic_validation.result.assessment",
    "observation_context.document_change_type",
    "observation_context.callsite_provenance",
    "observation_context.path_contains_document_navigation",
    "observation_context.final_action_attribution_complete",
    "analysis_context.functional_context",
    "analysis_context.related_api_sequence",
    "analysis_context.data_transmission",
    "analysis_context.script_purpose"
}
MAX_ITEMS = 8
MAX_TEXT = 300


def validate_analysis(analysis, finding):
    if not isinstance(analysis, dict) or not isinstance(finding, dict):
        raise ValueError("Analysis and source finding must be objects")
    required = {
        "analysis_schema_version", "finding_id", "classification", "evidence_sufficiency",
        "supporting_evidence", "contradictory_evidence", "missing_evidence", "limitations", "source_references"
    }
    if set(analysis) != required:
        raise ValueError("Analysis fields do not match the contract")
    if analysis["analysis_schema_version"] != ANALYSIS_SCHEMA_VERSION:
        raise ValueError("Unsupported analysis schema version")
    if not isinstance(analysis["finding_id"], str) or analysis["finding_id"] != finding.get("finding_id"):
        raise ValueError("Analysis finding_id is missing or mismatched")
    if not isinstance(analysis["classification"], str) or analysis["classification"] not in CLASSIFICATIONS:
        raise ValueError("Unsupported classification")
    if analysis["classification"] == "insufficient_evidence" and not analysis["missing_evidence"]:
        raise ValueError("Insufficient-evidence analysis must list missing evidence")
    if analysis["classification"] != "insufficient_evidence" and not analysis["supporting_evidence"]:
        raise ValueError("Purpose classification requires supporting evidence")
    if not isinstance(analysis["evidence_sufficiency"], dict) or set(analysis["evidence_sufficiency"]) != {"status", "explanation"}:
        raise ValueError("Invalid evidence_sufficiency")
    if analysis["evidence_sufficiency"]["status"] not in {"sufficient", "insufficient"}:
        raise ValueError("Invalid evidence sufficiency status")
    for value in [analysis["evidence_sufficiency"]["explanation"]]:
        if not isinstance(value, str) or not value.strip() or len(value) > MAX_TEXT:
            raise ValueError("Explanations must be nonempty short strings")
    for field in ["supporting_evidence", "contradictory_evidence"]:
        values = analysis[field]
        if not isinstance(values, list) or len(values) > MAX_ITEMS:
            raise ValueError(f"Invalid {field}")
        for item in values:
            if not isinstance(item, dict) or set(item) != {"source_field", "statement"}:
                raise ValueError(f"Invalid {field} item")
            if item["source_field"] not in SOURCE_FIELDS or not source_has_field(finding, item["source_field"]):
                raise ValueError("Evidence reference is absent from the source finding")
            if not isinstance(item["statement"], str) or not item["statement"].strip() or len(item["statement"]) > MAX_TEXT:
                raise ValueError("Evidence statements must be nonempty short strings")
    for field in ["missing_evidence", "limitations"]:
        values = analysis[field]
        if not isinstance(values, list) or len(values) > MAX_ITEMS:
            raise ValueError(f"Invalid {field}")
        if any(not isinstance(item, str) or not item.strip() or len(item) > MAX_TEXT for item in values):
            raise ValueError(f"{field} entries must be nonempty short strings")
    references = analysis["source_references"]
    if not isinstance(references, list) or len(references) > MAX_ITEMS:
        raise ValueError("Invalid source_references")
    allowed_references = finding.get("source_references", {})
    allowed = set()
    if isinstance(allowed_references, dict):
        allowed.update(value for value in allowed_references.values() if isinstance(value, str))
        for value in allowed_references.values():
            if isinstance(value, list):
                allowed.update(item for item in value if isinstance(item, str))
    if any(not isinstance(item, str) or item not in allowed for item in references):
        raise ValueError("Source reference is not present in the finding")
    return copy.deepcopy(analysis)


def source_has_field(finding, reference):
    value = finding
    for part in reference.split("."):
        if not isinstance(value, dict) or part not in value:
            return False
        value = value[part]
    return value is not None
