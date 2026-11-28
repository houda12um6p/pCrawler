import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import uuid


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from web_backend.app import create_app
from web_backend.auth import bootstrap_user
from web_backend.research_data import _normalized_live_findings, _safe_run_directory


ORIGIN = "http://127.0.0.1:5173"


def require(value, message):
    if not value:
        raise SystemExit(message)


def login(client, db_path, user_id, username="researcher"):
    csrf = client.get("/api/v1/auth/csrf").json["csrf_token"]
    response = client.post("/api/v1/auth/login", json={"username": username, "password": "correct horse battery staple 42"}, headers={"Origin": ORIGIN, "X-CSRF-Token": csrf})
    require(response.status_code == 200, "Test account sign-in failed")
    return response.json["csrf_token"]


def main():
    temporary_root = ROOT / "data" / "web_platform" / ("check-backend-" + uuid.uuid4().hex)
    temporary_root.mkdir(parents=True, mode=0o700)
    try:
        app = create_app({"TESTING": True, "DATA_ROOT": temporary_root, "SESSION_SECRET": "backend-test-secret-value-with-more-than-32-chars", "ALLOWED_ORIGINS": (ORIGIN,)})
        db_path = app.config["DATABASE_PATH"]
        source_path = ROOT / "data" / "raw" / "phase30_clean_reproduction_20261128T134956Z" / "research_evidence_final.json"
        before_hash = hashlib.sha256(source_path.read_bytes()).hexdigest()
        user_id = bootstrap_user(db_path, "researcher", "correct horse battery staple 42", "researcher")
        client = app.test_client()
        require(client.get("/api/v1/health").status_code == 200, "Health check failed")
        require(client.get("/api/v1/experiments").status_code == 401, "Unauthenticated experiment access was allowed")
        require(client.get("/api/v1/findings").status_code == 401, "Unauthenticated finding access was allowed")
        require(client.get("/api/v1/reports").status_code == 401, "Unauthenticated report access was allowed")
        csrf = login(client, db_path, user_id)
        experiments = client.get("/api/v1/experiments")
        require(experiments.status_code == 200, "Experiment API failed")
        body = experiments.json
        require(body["metrics"]["historicalExamples"] == 6, "Historical sample count changed")
        require(body["metrics"]["historicalObservationEvents"] == 5, "Historical observation totals changed")
        require(body["metrics"]["platformJobs"] == 0, "Empty platform job list was not represented")
        record = next(item for item in body["experiments"] if item["runIdentifier"] == "phase30_clean_reproduction_20261128T134956Z")
        require(record["kind"] == "historical" and record["status"] == "completed", "Historical record status was misrepresented")
        detail = client.get("/api/v1/experiments/" + record["id"])
        require(detail.status_code == 200 and detail.json["findings"][0]["analysis"]["classification"] == "insufficient_evidence", "Historical detail normalization failed")
        require(detail.json["findings"][0]["validation"]["conditions"]["full_path"]["targetEventTrials"] == 5, "Validation result was not normalized")
        finding_id = detail.json["findings"][0]["findingId"]
        finding = client.get("/api/v1/findings/" + finding_id)
        require(finding.status_code == 200 and finding.json["apiMethod"] == "HTMLCanvasElement.prototype.toDataURL", "Finding detail API failed")
        reports = client.get("/api/v1/reports")
        require(reports.status_code == 200 and len(reports.json["reports"]) == 5, "Reviewed report allowlist failed")
        report_id = reports.json["reports"][0]["id"]
        downloaded = client.get(f"/api/v1/reports/{report_id}/download")
        require(downloaded.status_code == 200 and "attachment" in downloaded.headers.get("Content-Disposition", ""), "Report was not returned as an attachment")
        require(downloaded.mimetype == "application/octet-stream", "Report was served as active HTML")
        require(client.get("/api/v1/reports/../../etc/passwd/download").status_code == 404, "Report traversal escaped the allowlist")
        require(client.get("/api/v1/experiments/unknown-record").status_code == 404, "Unknown record did not return 404")
        require(client.post("/api/v1/experiments", data="{broken", content_type="application/json", headers={"Origin": ORIGIN, "X-CSRF-Token": csrf}).status_code == 400, "Malformed JSON was not rejected")
        require(client.post("/api/v1/experiments", json={"target_url": "http://127.0.0.1:8000/"}, headers={"Origin": ORIGIN, "X-CSRF-Token": csrf}).status_code == 400, "Unexpected request fields were accepted")
        valid_job = {"fixture_id": "dynamic_panels", "strategy": "bfs", "max_states": 20, "max_expansions": 10, "max_findings": 10, "max_browser_actions": 120, "max_llm_calls": 0, "validation_enabled": False, "ai_modes": []}
        require(client.post("/api/v1/experiments", json=valid_job, headers={"Origin": ORIGIN, "X-CSRF-Token": csrf, "Idempotency-Key": uuid.uuid4().hex}).status_code == 503, "Job was queued without an available worker")
        serialized = json.dumps(body) + json.dumps(detail.json) + json.dumps(reports.json)
        for forbidden in ["/mnt/c/Users/", "data/raw/", "password_hash", "session_secret", "PCRAWLER_LLM_API_KEY"]:
            require(forbidden not in serialized, f"Private source detail leaked through API: {forbidden}")
        malicious_report = {"findings": [{
            "finding_id": "finding-abcd1234abcd1234abcd",
            "browser_observation": {"api_method": "Canvas.toDataURL", "event_count": 1, "observation_kind": "newly_attributed_action"},
            "source_references": {"state_reference": "data/raw/private/crawl.json", "interaction_path": ["button:token=secret-value", "link:{\"url\":\"https://user:pass@example.test/p?token=private\"}"]},
            "interaction_path": ["button:token=secret-value", "link:{\"url\":\"https://user:pass@example.test/p?token=private\"}"],
            "behavior_analysis": {"producer": "qwen", "proposed_classification": "insufficient_evidence", "analysis": {"classification": "unknown_label", "supporting_evidence": ["cookie: session-secret", "https://user:pass@example.test/path?token=secret"], "missing_evidence": ["api_argument_characteristics"], "limitations": []}}
        }]}
        malicious_before = json.dumps(malicious_report, sort_keys=True)
        normalized = _normalized_live_findings(malicious_report, "c" * 32)[0]
        normalized_text = json.dumps(normalized)
        for forbidden in ["secret-value", "session-secret", "user:pass", "?token=", "data/raw/private"]:
            require(forbidden not in normalized_text, f"Untrusted pipeline content escaped API redaction: {forbidden}")
        require(normalized["analysis"]["classification"] is None, "Unsupported behavior taxonomy was exposed as an accepted classification")
        require(normalized["sourceReference"] == "pipeline_report.json#finding-abcd1234abcd1234abcd", "A raw source path was exposed")
        require(json.dumps(malicious_report, sort_keys=True) == malicious_before, "API normalization mutated source evidence")
        run_root = temporary_root / "runs"
        run_root.mkdir()
        outside = Path(tempfile.mkdtemp(prefix="pcrawler-report-outside-"))
        job_id = uuid.uuid4().hex
        try:
            os.symlink(outside, run_root / job_id)
            require(_safe_run_directory(temporary_root, job_id) is None, "Symlink escape was accepted")
        finally:
            (run_root / job_id).unlink(missing_ok=True)
            shutil.rmtree(outside, ignore_errors=True)
        after_hash = hashlib.sha256(source_path.read_bytes()).hexdigest()
        require(before_hash == after_hash, "Source evidence was modified")
        print("Web backend check: passed")
        print("Historical API normalization, authentication boundary, allowlisted attachment reports, traversal/symlink rejection and source immutability verified")
    finally:
        shutil.rmtree(temporary_root, ignore_errors=True)


if __name__ == "__main__":
    main()
