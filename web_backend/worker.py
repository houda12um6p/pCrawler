import argparse
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time
import uuid

from .jobs import (
    INPUT_FIELDS,
    argv_for_job,
    cancellation_requested,
    claim_job,
    finish_job,
    make_output_directory,
    recover_interrupted_jobs,
    stop_owned_process,
    update_running,
    validate_job_config,
    worker_environment,
    write_heartbeat,
    acquire_worker,
    release_worker
)
from .storage import connect


ROOT = Path(__file__).resolve().parents[1]
SHUTDOWN = False


def shutdown_requested(signum, frame):
    global SHUTDOWN
    SHUTDOWN = True


def job_report_path(data_root, job_id):
    root = Path(data_root).resolve()
    runs = root / "runs"
    candidate = runs / job_id
    if runs.is_symlink() or candidate.is_symlink():
        return None
    try:
        resolved_runs = runs.resolve(strict=True)
        resolved_runs.relative_to(root)
        directory = candidate.resolve(strict=True)
        directory.relative_to(resolved_runs)
    except (OSError, ValueError):
        return None
    path = directory / "pipeline_report.json"
    try:
        path.resolve(strict=True).relative_to(directory.resolve(strict=True))
    except (OSError, ValueError):
        return None
    return path if path.is_file() and not path.is_symlink() else None


def read_pipeline_report(data_root, job_id):
    path = job_report_path(data_root, job_id)
    if path is None:
        return None
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    return value if isinstance(value, dict) else None


def create_html_report(data_root, job_id, pipeline_report):
    if not isinstance(pipeline_report, dict):
        return False
    try:
        root = Path(data_root).resolve()
        runs = root / "runs"
        candidate = runs / job_id
        if runs.is_symlink() or candidate.is_symlink():
            return False
        expected = runs.resolve(strict=True)
        expected.relative_to(root)
        directory = candidate.resolve(strict=True)
        directory.relative_to(expected)
        output = directory / "report.html"
        if output.exists() or output.is_symlink():
            return False
        from scripts.generate_research_report import render_report
        content = render_report(pipeline_report)
        with output.open("x", encoding="utf-8") as stream:
            stream.write(content)
        os.chmod(output, 0o600)
        return True
    except (OSError, ValueError):
        return False


def _get_job(db_path, job_id):
    connection = connect(db_path)
    try:
        return connection.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
    finally:
        connection.close()


def _finish_from_result(db_path, job_id, exit_code, was_canceled, report):
    if was_canceled:
        finish_job(db_path, job_id, "canceled", exit_code, "canceled_by_user")
        return
    if report and report.get("status") == "interrupted":
        finish_job(db_path, job_id, "interrupted", exit_code, "pipeline_interrupted")
        return
    if exit_code == 0 and report and report.get("status") == "completed":
        finish_job(db_path, job_id, "completed", exit_code)
        return
    category = "pipeline_partial_failure" if report else "pipeline_report_unavailable"
    finish_job(db_path, job_id, "failed", exit_code, category)


def execute_job(app, job, worker_id):
    db_path = app.config["DATABASE_PATH"]
    data_root = app.config["DATA_ROOT"]
    job_id = job["id"]
    process = None
    try:
        raw_config = json.loads(job["config_json"])
        input_config = {key: raw_config[key] for key in INPUT_FIELDS if key in raw_config}
        config = validate_job_config(input_config, llm_available=app.config["LLM_AVAILABLE"])
        if raw_config != config:
            raise ValueError("Stored experiment settings do not match the server validation contract")
        expected_rel = (app.config["DATA_ROOT_REL"] / "runs" / job_id).as_posix()
        if job["output_rel"] != expected_rel:
            finish_job(db_path, job_id, "failed", error_category="invalid_output_reference")
            return
        if cancellation_requested(db_path, job_id):
            finish_job(db_path, job_id, "canceled", error_category="canceled_before_start")
            return
        output_directory = make_output_directory(data_root, job_id)
        output_directory.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        command = argv_for_job(config, job["output_rel"], sys.executable, ROOT / "scripts" / "run_pcrawler_pipeline.py")
        process = subprocess.Popen(command, cwd=ROOT, env=worker_environment(bool(config["ai_modes"]) or config["strategy"] == "agent"), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=(os.name == "posix"))
        if not update_running(db_path, job_id, worker_id, process.pid):
            stop_owned_process(process)
            finish_job(db_path, job_id, "canceled", process.returncode, "canceled_before_start")
            return
        started = time.monotonic()
        terminal_reason = None
        while process.poll() is None:
            if not write_heartbeat(db_path, worker_id):
                terminal_reason = "worker_lease_lost"
                stop_owned_process(process)
                break
            if SHUTDOWN:
                terminal_reason = "worker_shutdown"
                stop_owned_process(process)
                break
            if cancellation_requested(db_path, job_id):
                terminal_reason = "canceled_by_user"
                stop_owned_process(process)
                break
            if time.monotonic() - started >= config["wall_clock_seconds"]:
                terminal_reason = "wall_clock_limit"
                stop_owned_process(process)
                break
            time.sleep(0.25)
        exit_code = process.poll()
        report = read_pipeline_report(data_root, job_id)
        if report:
            create_html_report(data_root, job_id, report)
        if terminal_reason == "canceled_by_user":
            finish_job(db_path, job_id, "canceled", exit_code, terminal_reason)
        elif terminal_reason:
            finish_job(db_path, job_id, "interrupted", exit_code, terminal_reason)
        else:
            _finish_from_result(db_path, job_id, exit_code, False, report)
    except Exception as error:
        if process is not None:
            stop_owned_process(process)
        category = "worker_execution_error" if not isinstance(error, (OSError, ValueError, json.JSONDecodeError)) else type(error).__name__
        finish_job(db_path, job_id, "failed", process.returncode if process else None, category)


def run_worker(app, once=False, poll_seconds=1.0):
    global SHUTDOWN
    SHUTDOWN = False
    signal.signal(signal.SIGTERM, shutdown_requested)
    signal.signal(signal.SIGINT, shutdown_requested)
    worker_id = uuid.uuid4().hex
    acquired, stale = acquire_worker(app.config["DATABASE_PATH"], worker_id)
    if not acquired:
        raise SystemExit("A pCrawler browser worker already owns the local job lease")
    try:
        if stale:
            recover_interrupted_jobs(app.config["DATABASE_PATH"], ROOT)
            write_heartbeat(app.config["DATABASE_PATH"], worker_id)
        while not SHUTDOWN:
            if not write_heartbeat(app.config["DATABASE_PATH"], worker_id):
                break
            job = claim_job(app.config["DATABASE_PATH"], worker_id)
            if job:
                execute_job(app, job, worker_id)
                if once:
                    return
            elif once:
                return
            else:
                time.sleep(max(0.1, min(poll_seconds, 5.0)))
    finally:
        release_worker(app.config["DATABASE_PATH"], worker_id)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Run the single bounded pCrawler browser worker.")
    parser.add_argument("--once", action="store_true", help="claim at most one queued job and exit")
    parser.add_argument("--poll-seconds", type=float, default=1.0)
    args = parser.parse_args(argv)
    from .app import create_app
    app = create_app({"SESSION_SECRET": os.urandom(48).hex()})
    run_worker(app, once=args.once, poll_seconds=args.poll_seconds)


if __name__ == "__main__":
    main()
