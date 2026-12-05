import hashlib
import json
from pathlib import Path
import re

from scripts.generate_research_report import redact_text

from .storage import connect


ROOT = Path(__file__).resolve().parents[1]
FIXTURES = {
    "research_store": {"label": "Research-store", "route": "/research-store", "description": "Controlled product, gallery, and viewer paths used in the exploration evaluation.", "validation_supported": True},
    "feedback_benchmark": {"label": "Feedback-benchmark", "route": "/feedback-benchmark", "description": "Controlled branching routes used to compare exploration under different caps.", "validation_supported": True},
    "dynamic_panels": {
        "label": "Dynamic panels",
        "route": "/dynamic-panels",
        "description": "Controlled multi-step tabs and details fixture with a known Canvas observation.",
        "validation_supported": True
    }
}
HISTORICAL_REPORTS = {
    "phase30_clean_reproduction.html": ("historical-phase30-clean", "Clean-environment reproduction"),
    "phase30_reproduction.html": ("historical-phase30-repeat", "Project-environment reproduction"),
    "complete_controlled.html": ("historical-controlled", "Controlled deterministic experiment"),
    "deterministic_fallback.html": ("historical-fallback", "Behavior-analysis fallback example"),
    "incomplete_run.html": ("historical-incomplete", "Incomplete exploration attempt")
}
CLASSIFICATIONS = {"likely_benign", "potentially_fingerprinting_related", "insufficient_evidence"}
OBSERVATION_CATEGORIES = {"initial_load", "newly_attributed_action", "navigation_load", "unknown"}


def _safe_text(value, limit=500):
    if not isinstance(value, str):
        return None
    return redact_text(value).strip()[:limit]


def _safe_text_list(value, item_limit=400, count_limit=12):
    if not isinstance(value, list):
        return []
    return [item for item in (_safe_text(entry, item_limit) for entry in value[:count_limit]) if item]


def _safe_count(value):
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        return None
    return value


def load_historical_records():
    path = ROOT / "web_backend" / "historical_examples.json"
    value = json.loads(path.read_text(encoding="utf-8"))
    records = []
    for item in value.get("experiments", []):
        record = dict(item)
        original_id = str(record.get("id", "record"))
        record["id"] = "history-" + re.sub(r"[^a-zA-Z0-9_-]", "-", original_id)
        record["kind"] = "historical"
        record["kindLabel"] = "Historical example"
        record["findingCount"] = len(record.get("findings", []))
        record["validationSummary"] = _validation_summary(record.get("findings", []))
        record["reportReference"] = _historical_report_reference(record.get("reportPath"))
        record["createdAt"] = record.get("date")
        if record["reportReference"]:
            record["reportPath"] = f"/api/v1/reports/{record['reportReference']['id']}/download"
        else:
            record["reportPath"] = None
        records.append(record)
    return {"sampleLabel": value.get("sampleLabel", "Historical examples"), "experiments": records}


def _historical_report_reference(report_path):
    if not isinstance(report_path, str):
        return None
    name = Path(report_path).name
    item = HISTORICAL_REPORTS.get(name)
    if item is None:
        return None
    return {"id": item[0], "name": item[1]}


def _validation_summary(findings):
    assessments = [item.get("validation", {}).get("assessment") for item in findings if isinstance(item, dict) and isinstance(item.get("validation"), dict)]
    return {"validated": sum(value == "reproducible_action_associated" for value in assessments), "inconclusive": sum(value in {"inconclusive", "incomplete"} for value in assessments), "recorded": len([value for value in assessments if value])}


def _safe_run_directory(data_root, job_id):
    if not re.fullmatch(r"[0-9a-f]{32}", str(job_id)):
        return None
    root = Path(data_root).resolve()
    base_path = root / "runs"
    if base_path.is_symlink():
        return None
    try:
        base = base_path.resolve(strict=True)
        base.relative_to(root)
        candidate = base / job_id
        resolved = candidate.resolve(strict=True)
        resolved.relative_to(base)
    except (OSError, ValueError):
        return None
    if candidate.is_symlink() or not resolved.is_dir():
        return None
    return resolved


def _read_pipeline_report(data_root, job_id):
    directory = _safe_run_directory(data_root, job_id)
    if directory is None:
        return None
    path = directory / "pipeline_report.json"
    if path.is_symlink() or not path.is_file():
        return None
    try:
        path.resolve(strict=True).relative_to(directory)
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, json.JSONDecodeError):
        return None
    return value if isinstance(value, dict) else None


def _normalized_live_findings(report, job_id):
    result = []
    for item in report.get("findings", []) if isinstance(report.get("findings"), list) else []:
        if not isinstance(item, dict):
            continue
        observation = item.get("browser_observation") if isinstance(item.get("browser_observation"), dict) else {}
        context = item.get("observation_context") if isinstance(item.get("observation_context"), dict) else {}
        source = item.get("source_references") if isinstance(item.get("source_references"), dict) else {}
        raw_analysis = item.get("behavior_analysis") if isinstance(item.get("behavior_analysis"), dict) else {}
        analysis = raw_analysis.get("analysis") if isinstance(raw_analysis.get("analysis"), dict) else {}
        validation = item.get("deterministic_validation") if isinstance(item.get("deterministic_validation"), dict) else {}
        validation_result = validation.get("result") if isinstance(validation.get("result"), dict) else {}
        plan = item.get("validation_plan") if isinstance(item.get("validation_plan"), dict) else {}
        execution = plan.get("deterministic_execution") if isinstance(plan.get("deterministic_execution"), dict) else {}
        conditions_source = validation_result.get("conditions") if isinstance(validation_result.get("conditions"), dict) else {}
        if not conditions_source and isinstance(execution.get("conditions"), dict):
            raw_conditions = execution["conditions"]
            conditions_source = {
                "full_path": {"target_event_trials": raw_conditions.get("full_path_target_trials"), "completed_trials": None},
                "prefix_control": {"target_event_trials": raw_conditions.get("prefix_control_target_trials"), "completed_trials": None},
                "no_action_control": {"target_event_trials": raw_conditions.get("no_action_control_target_trials"), "completed_trials": None}
            }
        normalized_conditions = {}
        for source_name, target_name in [("full_path", "full_path"), ("prefix_control", "prefix_control"), ("no_action_control", "no_action_control")]:
            condition = conditions_source.get(source_name)
            if isinstance(condition, dict):
                normalized_conditions[target_name] = {
                    "completed": condition.get("completed_trials", condition.get("completed")),
                    "targetEventTrials": condition.get("target_event_trials", condition.get("targetEventTrials")),
                    "incompleteReasons": condition.get("incomplete_reasons", [])
                }
        raw_path = item.get("interaction_path")
        if not isinstance(raw_path, list):
            raw_path = source.get("interaction_path", [])
        path = [_safe_text(value, 180) for value in raw_path[:12] if isinstance(value, str)] if isinstance(raw_path, list) else []
        path = [value for value in path if value]
        finding_id = item.get("finding_id")
        if not isinstance(finding_id, str) or not re.fullmatch(r"finding-[a-fA-F0-9]{8,64}", finding_id):
            finding_id = "finding-" + hashlib.sha256(str(finding_id).encode("utf-8", errors="replace")).hexdigest()[:20]
        public_id = f"job-{job_id}-{finding_id}"
        classification = analysis.get("classification") or raw_analysis.get("accepted_classification")
        if classification not in CLASSIFICATIONS:
            classification = None
        validation_assessment = validation_result.get("assessment") or execution.get("assessment")
        validation_data = None
        if validation_assessment or validation.get("status") == "linked":
            validation_data = {
                "assessment": validation_assessment,
                "requestedRepetitions": validation_result.get("requested_runs", execution.get("requested_runs")),
                "completedTrials": validation_result.get("completed_trials", execution.get("completed_trials")),
                "incompleteTrials": validation_result.get("incomplete_trials", execution.get("incomplete_trials")),
                "conditions": normalized_conditions,
                "decisionSource": plan.get("decision_source", plan.get("plan_origin")),
                "status": execution.get("status", validation.get("status"))
            }
        precheck = plan.get("precheck") if isinstance(plan.get("precheck"), dict) else {}
        result.append({
            "replayEligible": precheck.get("eligible") if isinstance(precheck.get("eligible"), bool) else None,
            "findingId": public_id,
            "sourceFindingId": finding_id,
            "apiMethod": _safe_text(observation.get("api_method"), 160),
            "observationCategory": observation.get("observation_kind") if observation.get("observation_kind") in OBSERVATION_CATEGORIES else "unknown",
            "eventCount": _safe_count(observation.get("event_count")),
            "timestampsMs": [n for n in (observation.get("timestamps_ms") or [])[:20] if type(n) in (int, float)] if isinstance(observation.get("timestamps_ms"), list) else [],
            "interactionPath": path,
            "provenance": _provenance(context.get("callsite_provenance")),
            "analysis": {
                "classification": classification,
                "source": _safe_text(raw_analysis.get("producer"), 100) or "Not recorded",
                "decisionType": _safe_text(raw_analysis.get("decision_type"), 100) or "Not recorded",
                "proposedClassification": _safe_text(raw_analysis.get("proposed_classification"), 100),
                "proposalStatus": "rejected" if raw_analysis.get("fallback_used") and raw_analysis.get("proposed_classification") else "accepted" if raw_analysis.get("decision_type") == "llm_accepted" else "not_requested",
                "supportingEvidence": _safe_text_list(analysis.get("supporting_evidence")),
                "missingEvidence": _safe_text_list(analysis.get("missing_evidence")),
                "limitations": _safe_text_list(analysis.get("limitations")),
                "contradictingEvidence": _safe_text_list([entry.get("statement") for entry in analysis["contradictory_evidence"][:12] if isinstance(entry, dict)]) if isinstance(analysis.get("contradictory_evidence"), list) else [],
                "fallbackUsed": bool(raw_analysis.get("fallback_used"))
            } if raw_analysis or classification else None,
            "validation": validation_data,
            "sourceReference": source.get("state_reference") if isinstance(source.get("state_reference"), str) and re.fullmatch(r"state-[A-Za-z0-9_-]{1,80}", source["state_reference"]) else f"pipeline_report.json#{finding_id}",
            "uncertainty": _safe_text(item.get("uncertainty"), 300)
        })
    return result


def _provenance(value):
    if not isinstance(value, dict):
        return None
    kind = value.get("kind") if value.get("kind") in {"inline", "same_origin", "cross_origin", "unknown"} else "unknown"
    relationship = value.get("origin_relationship") if value.get("origin_relationship") in {"same_origin", "cross_origin", "unknown"} else "unknown"
    return {
        "status": value.get("status") if value.get("measured") and value.get("status") in {"measured", "unavailable", "ambiguous", "unknown"} else "unknown",
        "kind": kind,
        "originRelationship": relationship
    }


def _live_record(row, data_root, report=None):
    job_id = row["id"]
    config = json.loads(row["config_json"])
    report = report if isinstance(report, dict) else _read_pipeline_report(data_root, job_id)
    report = report or {}
    exploration = report.get("exploration_summary") if isinstance(report.get("exploration_summary"), dict) else {}
    usage = report.get("global_usage") if isinstance(report.get("global_usage"), dict) else {}
    findings = _normalized_live_findings(report, job_id)
    report_file = _safe_report_path(data_root, job_id)
    errors = []
    for error in report.get("errors", []) if isinstance(report.get("errors"), list) else []:
        if isinstance(error, dict):
            errors.append({"stage": error.get("stage", "unknown"), "category": error.get("category", "unknown")})
    if row["error_category"]:
        errors.append({"stage": "job", "category": row["error_category"]})
    elapsed = report.get("elapsed_seconds")
    if elapsed is None and row["started_at"] and row["finished_at"]:
        try:
            from datetime import datetime
            started = datetime.fromisoformat(row["started_at"].replace("Z", "+00:00"))
            finished = datetime.fromisoformat(row["finished_at"].replace("Z", "+00:00"))
            elapsed = max(0, (finished - started).total_seconds())
        except ValueError:
            elapsed = None
    models = report.get("model_usage") if isinstance(report.get("model_usage"), dict) else {}
    model_usage = []
    for name, value in models.items():
        if isinstance(value, dict):
            model_usage.append({"component": name.replace("_", " ").title(), "mode": "LLM proposal with guard" if value.get("requested") else "Deterministic", "calls": value.get("calls", 0), "accepted": value.get("accepted", 0), "fallbacks": value.get("fallbacks", 0)})
    validations = [finding.get("validation") for finding in findings if finding.get("validation")]
    summary = {
        "validated": sum(item.get("assessment") == "reproducible_action_associated" for item in validations),
        "inconclusive": sum(item.get("assessment") in {"inconclusive", "incomplete"} for item in validations),
        "recorded": len(validations)
    }
    return {
        "id": "job-" + job_id,
        "jobId": job_id,
        "kind": "live",
        "kindLabel": "Platform job",
        "runIdentifier": report.get("run_id", "job-" + job_id),
        "runGroup": "Live pCrawler experiment",
        "date": row["created_at"],
        "createdAt": row["created_at"],
        "startedAt": row["started_at"],
        "finishedAt": row["finished_at"],
        "targetFixture": config.get("fixture_id", "Not recorded"),
        "targetFixtureLabel": FIXTURES.get(config.get("fixture_id"), {}).get("label", "Not recorded"),
        "strategy": config.get("strategy", "Not recorded"),
        "status": row["status"],
        "currentStage": "Running" if row["status"] in {"starting", "running"} else None,
        "statesVisited": exploration.get("states"),
        "browserActions": usage.get("browser_actions", exploration.get("browser_actions")),
        "explorationActions": exploration.get("browser_actions"),
        "apiObservationEvents": exploration.get("api_events"),
        "elapsedSeconds": elapsed,
        "modelUsage": model_usage,
        "stages": [{"name": _safe_text(item.get("name"), 80), "status": _safe_text(item.get("status"), 40)} for item in report.get("stages", []) if isinstance(item, dict)] if isinstance(report.get("stages"), list) else [],
        "errors": errors,
        "reportPath": f"/api/v1/reports/job-{job_id}/download" if report_file else None,
        "reportReference": {"id": "job-" + job_id, "name": "pCrawler experiment report"} if report_file else None,
        "findingCount": len(findings),
        "validationSummary": summary,
        "validationTrials": usage.get("validation_condition_trials"),
        "config": {key: value for key, value in config.items() if key not in {"target_url", "output_dir", "environment"}},
        "findings": findings,
        "workerAvailable": None
    }


def _safe_report_path(data_root, job_id):
    directory = _safe_run_directory(data_root, job_id)
    if directory is None:
        return None
    path = directory / "report.html"
    if path.is_symlink() or not path.is_file():
        return None
    try:
        path.resolve(strict=True).relative_to(directory)
    except (OSError, ValueError):
        return None
    return path


def get_job_rows(db_path):
    connection = connect(db_path)
    try:
        return connection.execute("SELECT * FROM jobs ORDER BY created_at DESC, id DESC").fetchall()
    finally:
        connection.close()


def get_job_row(db_path, job_id):
    connection = connect(db_path)
    try:
        return connection.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
    finally:
        connection.close()


def _summary_only(record):
    item = dict(record)
    item["findings"] = []
    return item


def all_experiments(db_path, data_root):
    historical = load_historical_records()["experiments"]
    live = [_live_record(row, data_root) for row in get_job_rows(db_path)]
    combined = historical + live
    combined.sort(key=lambda item: item.get("createdAt") or "", reverse=True)
    live_findings = [finding for item in live for finding in item["findings"]]
    historical_findings = [finding for item in historical for finding in item.get("findings", [])]
    associations = {
        (finding.get("apiMethod"), finding.get("observationCategory"), tuple(finding.get("interactionPath", [])))
        for finding in live_findings
        if (finding.get("validation") or {}).get("assessment") == "reproducible_action_associated"
    }
    metrics = {
        "platformJobs": len(live),
        "platformObservationEvents": sum(item.get("apiObservationEvents") or 0 for item in live),
        "platformFindings": sum(item.get("findingCount") or 0 for item in live),
        "platformValidatedAssociations": len(associations),
        "historicalExamples": len(historical),
        "historicalObservationEvents": sum(item.get("apiObservationEvents") or 0 for item in historical),
        "historicalFindings": sum(item.get("findingCount") or 0 for item in historical)
    }
    return {"experiments": [_summary_only(item) for item in combined], "metrics": metrics, "historicalLabel": load_historical_records()["sampleLabel"]}


def experiment_detail(db_path, data_root, public_id):
    if public_id.startswith("history-"):
        record = next((item for item in load_historical_records()["experiments"] if item["id"] == public_id), None)
        if record:
            return record
        return None
    if not public_id.startswith("job-"):
        return None
    row = get_job_row(db_path, public_id[4:])
    return _live_record(row, data_root) if row else None


def all_findings(db_path, data_root):
    result = []
    for item in load_historical_records()["experiments"]:
        for finding in item.get("findings", []):
            value = dict(finding)
            value["experimentId"] = item["id"]
            value["experimentIdentifier"] = item["runIdentifier"]
            value["targetFixture"] = item.get("targetFixture")
            value["strategy"] = item.get("strategy")
            result.append(value)
    for row in get_job_rows(db_path):
        record = _live_record(row, data_root)
        for finding in record["findings"]:
            value = dict(finding)
            value["experimentId"] = record["id"]
            value["experimentIdentifier"] = record["runIdentifier"]
            value["targetFixture"] = record["targetFixture"]
            value["strategy"] = record["strategy"]
            result.append(value)
    return result


def finding_detail(db_path, data_root, public_id):
    return next((item for item in all_findings(db_path, data_root) if item.get("findingId") == public_id), None)


def reports(db_path, data_root):
    result = []
    report_root = (ROOT / "web_backend" / "reports").resolve()
    for filename, (report_id, label) in HISTORICAL_REPORTS.items():
        path = report_root / filename
        try:
            resolved = path.resolve(strict=True)
            resolved.relative_to(report_root)
        except (OSError, ValueError):
            continue
        if path.is_symlink() or not resolved.is_file():
            continue
        result.append({"id": report_id, "name": label, "runIdentifier": label, "type": "Historical report", "availability": "Available"})
    for row in get_job_rows(db_path):
        path = _safe_report_path(data_root, row["id"])
        if path:
            result.append({"id": "job-" + row["id"], "name": "pCrawler experiment report", "runIdentifier": "job-" + row["id"], "type": "Live experiment report", "availability": "Available"})
    return result


def report_path(data_root, report_id):
    for filename, (public_id, _) in HISTORICAL_REPORTS.items():
        if report_id == public_id:
            root = (ROOT / "web_backend" / "reports").resolve()
            path = root / filename
            try:
                resolved = path.resolve(strict=True)
                resolved.relative_to(root)
            except (OSError, ValueError):
                return None
            return resolved if not path.is_symlink() and resolved.is_file() else None
    if report_id.startswith("job-"):
        return _safe_report_path(data_root, report_id[4:])
    return None
