import json
from pathlib import Path
import shutil
import signal
import sys
import tempfile
import uuid
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from web_backend import jobs, worker
from web_backend.app import create_app
from web_backend.auth import bootstrap_user
from web_backend.storage import connect, transaction


DEFAULT = {"fixture_id": "dynamic_panels", "strategy": "bfs", "max_states": 20, "max_expansions": 10, "max_findings": 10, "max_browser_actions": 120, "max_llm_calls": 0, "validation_enabled": False, "ai_modes": []}


def require(value, message):
    if not value:
        raise SystemExit(message)


class FakeProcess:
    next_pid = 900001

    def __init__(self, command, **kwargs):
        require(isinstance(command, list), "Worker did not use an argument list")
        require(kwargs.get("shell") is not True and kwargs.get("stdin") is not None, "Worker command execution was unsafe")
        self.command = command
        self.kwargs = kwargs
        self.pid = FakeProcess.next_pid
        FakeProcess.next_pid += 1
        self.returncode = 0
        relative = command[command.index("--output-dir") + 1]
        output = ROOT / relative
        output.mkdir(parents=True, exist_ok=False)
        (output / "pipeline_report.json").write_text(json.dumps({"pipeline_version": "1.0", "run_id": output.name, "status": "completed", "configuration": {"exploration_strategy": "bfs"}, "exploration_summary": {"states": 1, "expansions": 0, "browser_actions": 0, "api_events": 0}, "global_usage": {"browser_actions": 0, "validation_condition_trials": 0, "validation_count": 0, "llm_calls": 0}, "findings": [], "model_usage": {}, "stages": [], "errors": [], "elapsed_seconds": 0.1}), encoding="utf-8")

    def poll(self):
        return self.returncode


class WaitingProcess(FakeProcess):
    def __init__(self, command, **kwargs):
        self.command = command
        self.kwargs = kwargs
        self.pid = FakeProcess.next_pid
        FakeProcess.next_pid += 1
        self.returncode = None
        relative = command[command.index("--output-dir") + 1]
        output = ROOT / relative
        output.mkdir(parents=True, exist_ok=False)
        (output / "pipeline_report.json").write_text(json.dumps({"status": "interrupted", "findings": [], "errors": []}), encoding="utf-8")

    def poll(self):
        return self.returncode


def row(db_path, job_id):
    connection = connect(db_path)
    try:
        return connection.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
    finally:
        connection.close()


def main():
    temporary_root = ROOT / "data" / "web_platform" / ("check-jobs-" + uuid.uuid4().hex)
    temporary_root.mkdir(parents=True, mode=0o700)
    generated_outputs = []
    try:
        app = create_app({"TESTING": True, "DATA_ROOT": temporary_root, "SESSION_SECRET": "job-test-secret-value-with-more-than-32-chars"})
        db_path = app.config["DATABASE_PATH"]
        owner = bootstrap_user(db_path, "owner", "long test password with enough chars", "researcher")
        other = bootstrap_user(db_path, "other", "another long test password here", "researcher")
        config = jobs.validate_job_config(DEFAULT)
        invalid = [
            ({**DEFAULT, "fixture_id": "http://127.0.0.1:8000/"}, False),
            ({**DEFAULT, "fixture_id": ["dynamic_panels"]}, False),
            ({**DEFAULT, "strategy": "custom"}, False),
            ({**DEFAULT, "max_expansions": 999}, False),
            ({**DEFAULT, "max_states": True}, False),
            ({**DEFAULT, "validation_enabled": "yes"}, False),
            ({**DEFAULT, "target_url": "http://127.0.0.1:8000/"}, False),
            ({**DEFAULT, "strategy": "agent", "max_llm_calls": 1}, False),
            ({**DEFAULT, "ai_modes": ["shell"]}, True)
        ]
        for value, llm in invalid:
            try:
                jobs.validate_job_config(value, llm_available=llm)
                raise SystemExit("Invalid experiment configuration was accepted")
            except ValueError:
                pass
        require(jobs.validate_job_config({**DEFAULT, "strategy": "agent", "max_llm_calls": 1}, llm_available=True)["strategy"] == "agent", "Configured optional Qwen mode was not representable")

        key = uuid.uuid4().hex
        first, created = jobs.create_job(db_path, owner, config, app.config["DATA_ROOT_REL"].as_posix(), key)
        duplicate, duplicate_created = jobs.create_job(db_path, owner, config, app.config["DATA_ROOT_REL"].as_posix(), key)
        require(first == duplicate and created and not duplicate_created, "Idempotent submission created duplicate jobs")
        try:
            jobs.create_job(db_path, owner, {**config, "max_states": 19}, app.config["DATA_ROOT_REL"].as_posix(), key)
            raise SystemExit("Idempotency key accepted conflicting configuration")
        except ValueError:
            pass
        queued_ids = [first]
        for _ in range(jobs.MAX_QUEUED_JOBS - 1):
            queued_id, _ = jobs.create_job(db_path, owner, config, app.config["DATA_ROOT_REL"].as_posix(), uuid.uuid4().hex)
            queued_ids.append(queued_id)
        try:
            jobs.create_job(db_path, owner, config, app.config["DATA_ROOT_REL"].as_posix(), uuid.uuid4().hex)
            raise SystemExit("Queue limit was not enforced")
        except OverflowError:
            pass
        require(jobs.queue_job_count(db_path) == jobs.MAX_QUEUED_JOBS, "Queue count changed unexpectedly")
        status, error = jobs.cancel_job(db_path, first, {"id": owner, "role": "researcher"})
        require(status == "canceled" and error is None and row(db_path, first)["status"] == "canceled", "Queued cancellation failed")
        replacement, _ = jobs.create_job(db_path, owner, config, app.config["DATA_ROOT_REL"].as_posix(), uuid.uuid4().hex)
        require(replacement != first, "A new queued job reused a job ID")
        queued_ids.append(replacement)
        for queued_id in queued_ids:
            if queued_id != replacement and row(db_path, queued_id)["status"] == "queued":
                jobs.cancel_job(db_path, queued_id, {"id": owner, "role": "researcher"})

        worker_id = uuid.uuid4().hex
        acquired, stale = jobs.acquire_worker(db_path, worker_id)
        require(acquired and stale, "Worker lease could not be acquired")
        claimed = jobs.claim_job(db_path, worker_id)
        require(claimed is not None and claimed["status"] == "starting", "Queued job was not claimed")
        require(jobs.claim_job(db_path, worker_id) is None, "A second job was claimed while one was active")
        status, error = jobs.cancel_job(db_path, claimed["id"], {"id": other, "role": "researcher"})
        require(error == "forbidden" and status is None, "A different researcher canceled another user's job")
        status, error = jobs.cancel_job(db_path, claimed["id"], {"id": owner, "role": "researcher"})
        require(status == "cancel_requested" and jobs.cancellation_requested(db_path, claimed["id"]), "Active cancellation request was not recorded")
        jobs.finish_job(db_path, claimed["id"], "canceled", error_category="test_canceled")
        jobs.release_worker(db_path, worker_id)

        command = jobs.argv_for_job(config, "data/web_platform/runs/" + uuid.uuid4().hex, sys.executable, ROOT / "scripts" / "run_pcrawler_pipeline.py")
        require("http://127.0.0.1:8000/dynamic-panels" in command and "--execute-validation" not in command, "Trusted target or validation default was changed")
        require("shell;touch" not in " ".join(command), "Unexpected user command was passed to the process runner")
        require(jobs.make_output_directory(temporary_root, uuid.uuid4().hex).parent == temporary_root / "runs", "Output path was not isolated under the platform run root")

        success_key = uuid.uuid4().hex
        success_id, _ = jobs.create_job(db_path, owner, config, app.config["DATA_ROOT_REL"].as_posix(), success_key)
        acquire, _ = jobs.acquire_worker(db_path, worker_id)
        require(acquire, "Worker lease could not be reacquired")
        success_job = jobs.claim_job(db_path, worker_id)
        require(success_job["id"] == success_id, "Worker did not claim the expected successful job")
        with patch.object(worker.subprocess, "Popen", FakeProcess):
            worker.execute_job(app, success_job, worker_id)
        successful = row(db_path, success_id)
        require(successful["status"] == "completed" and successful["exit_code"] == 0, f"Mock pipeline execution did not complete: {successful['status']} {successful['exit_code']} {successful['error_category']}")
        require((temporary_root / "runs" / success_id / "report.html").is_file(), "Offline report was not generated from the pipeline result")
        generated_outputs.append(success_id)

        cancel_config = dict(config)
        cancel_id, _ = jobs.create_job(db_path, owner, cancel_config, app.config["DATA_ROOT_REL"].as_posix(), uuid.uuid4().hex)
        cancel_job = jobs.claim_job(db_path, worker_id)
        require(cancel_job["id"] == cancel_id, "Cancellation test job was not claimed")
        answers = iter([False, True])
        with patch.object(worker.subprocess, "Popen", WaitingProcess), patch.object(worker, "cancellation_requested", side_effect=lambda db, jid: next(answers)), patch.object(worker, "stop_owned_process", side_effect=lambda process: setattr(process, "returncode", -signal.SIGINT)):
            worker.execute_job(app, cancel_job, worker_id)
        require(row(db_path, cancel_id)["status"] == "canceled", "Active cancellation did not preserve canceled status")
        generated_outputs.append(cancel_id)

        timeout_id, _ = jobs.create_job(db_path, owner, config, app.config["DATA_ROOT_REL"].as_posix(), uuid.uuid4().hex)
        timeout_job = jobs.claim_job(db_path, worker_id)
        ticks = iter([10.0, 700.0])
        with patch.object(worker.subprocess, "Popen", WaitingProcess), patch.object(worker, "cancellation_requested", return_value=False), patch.object(worker, "stop_owned_process", side_effect=lambda process: setattr(process, "returncode", -signal.SIGINT)), patch.object(worker.time, "monotonic", side_effect=lambda: next(ticks)):
            worker.execute_job(app, timeout_job, worker_id)
        require(row(db_path, timeout_id)["status"] == "interrupted" and row(db_path, timeout_id)["error_category"] == "wall_clock_limit", "Wall-clock expiry was not preserved as interrupted")
        generated_outputs.append(timeout_id)

        failure_id, _ = jobs.create_job(db_path, owner, config, app.config["DATA_ROOT_REL"].as_posix(), uuid.uuid4().hex)
        failure_job = jobs.claim_job(db_path, worker_id)
        with patch.object(worker.subprocess, "Popen", side_effect=OSError("mock spawn failure")):
            worker.execute_job(app, failure_job, worker_id)
        require(row(db_path, failure_id)["status"] == "failed", "Worker spawn failure was not recorded")

        recover_id, _ = jobs.create_job(db_path, owner, config, app.config["DATA_ROOT_REL"].as_posix(), uuid.uuid4().hex)
        jobs.claim_job(db_path, worker_id)
        with transaction(db_path, immediate=True) as connection:
            connection.execute("UPDATE jobs SET status = 'running', process_pid = 999999 WHERE id = ?", (recover_id,))
        with patch.object(jobs, "_stop_matching_pipeline") as stop:
            jobs.recover_interrupted_jobs(db_path, ROOT)
        require(row(db_path, recover_id)["status"] == "interrupted", "Stale worker job was not recovered as interrupted")
        require(stop.called, "Recovery did not restrict cleanup to the recorded owned process")
        pid = 987654
        output_rel = f"data/web_platform/runs/{uuid.uuid4().hex}"
        command = f"{sys.executable}\0{(ROOT / 'scripts' / 'run_pcrawler_pipeline.py').resolve()}\0--output-dir\0{output_rel}\0".encode()
        with patch("pathlib.Path.is_file", return_value=True), patch("pathlib.Path.read_bytes", return_value=command), patch.object(jobs.os, "getpgid", return_value=pid), patch.object(jobs, "_stop_pipeline_group", return_value=True) as stop_group:
            require(jobs._stop_matching_pipeline({"process_pid": pid, "output_rel": output_rel}, ROOT), "Verified stale pipeline process was not stopped")
            stop_group.assert_called_once_with(pid)
        unrelated = b"python\0unrelated-process.py\0"
        with patch("pathlib.Path.is_file", return_value=True), patch("pathlib.Path.read_bytes", return_value=unrelated), patch.object(jobs, "_stop_pipeline_group") as stop_group:
            require(jobs._stop_matching_pipeline({"process_pid": pid, "output_rel": output_rel}, ROOT), "Unrelated process was not treated as absent")
            stop_group.assert_not_called()
        jobs.release_worker(db_path, worker_id)
        require(not jobs.worker_available(db_path), "Worker release left a fresh availability heartbeat")
        print("Web job check: passed")
        print("Configuration validation, idempotency, queue bound, single-worker claim, owner authorization, safe argv, mocked completion/report generation, cancellation, timeout, spawn failure and recovery verified")
    finally:
        for job_id in generated_outputs:
            shutil.rmtree(temporary_root / "runs" / job_id, ignore_errors=True)
        shutil.rmtree(temporary_root, ignore_errors=True)


if __name__ == "__main__":
    main()
