import json
import os
import re
import signal
import subprocess
import sys
import time
import uuid
from pathlib import Path

from .research_data import FIXTURES
from .storage import connect, transaction, utc_now


MAX_QUEUED_JOBS = 4
MAX_ACTIVE_JOBS = 1
MAX_EXPANSIONS = 16
MAX_STATES = 20
MAX_FINDINGS = 10
MAX_BROWSER_ACTIONS = 120
MAX_LLM_CALLS = 8
MAX_WALL_SECONDS = 600
ALLOWED_STRATEGIES = {"bfs", "random", "novelty", "fp_guided", "agent"}
ALLOWED_AI_MODES = {"behavior_analysis", "validation_planning"}
INPUT_FIELDS = {"fixture_id", "strategy", "max_states", "max_expansions", "max_findings", "max_browser_actions", "max_llm_calls", "validation_enabled", "ai_modes", "seed", "max_depth", "wall_clock_seconds"}
TERMINAL_STATUSES = {"completed", "failed", "canceled", "interrupted"}


def validate_job_config(value, llm_available=False):
    if not isinstance(value, dict):
        raise ValueError("Experiment settings must be a JSON object")
    allowed = INPUT_FIELDS
    unknown = set(value) - allowed
    if unknown:
        raise ValueError("Experiment settings contain unsupported fields")
    fixture_id = value.get("fixture_id", "dynamic_panels")
    if not isinstance(fixture_id, str) or fixture_id not in FIXTURES:
        raise ValueError("Choose an approved research fixture")
    strategy = value.get("strategy", "bfs")
    if not isinstance(strategy, str) or strategy not in ALLOWED_STRATEGIES:
        raise ValueError("Choose a supported exploration strategy")
    modes = value.get("ai_modes", [])
    if not isinstance(modes, list) or any(not isinstance(item, str) for item in modes) or len(set(modes)) != len(modes) or set(modes) - ALLOWED_AI_MODES:
        raise ValueError("AI modes contain an unsupported option")
    numeric = {
        "max_states": (value.get("max_states", 20), 1, MAX_STATES),
        "max_expansions": (value.get("max_expansions", 10), 1, MAX_EXPANSIONS),
        "max_findings": (value.get("max_findings", 10), 1, MAX_FINDINGS),
        "max_browser_actions": (value.get("max_browser_actions", 120), 1, MAX_BROWSER_ACTIONS),
        "max_llm_calls": (value.get("max_llm_calls", 0), 0, MAX_LLM_CALLS)
    }
    numeric.update({
        "seed": (value.get("seed", 42), 42, 44),
        "max_depth": (value.get("max_depth", 2), 0, 3),
        "wall_clock_seconds": (value.get("wall_clock_seconds", MAX_WALL_SECONDS), 30, MAX_WALL_SECONDS),
    })
    result = {}
    for name, (number, minimum, maximum) in numeric.items():
        if isinstance(number, bool) or not isinstance(number, int) or not minimum <= number <= maximum:
            raise ValueError(f"{name} must be between {minimum} and {maximum}")
        result[name] = number
    validation_enabled = value.get("validation_enabled", False)
    if not isinstance(validation_enabled, bool):
        raise ValueError("validation_enabled must be true or false")
    requested_models = bool(modes) or strategy == "agent"
    if requested_models and result["max_llm_calls"] < 1:
        raise ValueError("Optional Qwen modes require a positive model-call budget")
    if requested_models and not llm_available:
        raise ValueError("Local Qwen is not configured; disable optional AI modes or configure the approved local endpoint")
    if not requested_models and result["max_llm_calls"] != 0:
        raise ValueError("Set the model-call budget to zero when optional AI modes are disabled")
    if validation_enabled and not FIXTURES[fixture_id]["validation_supported"]:
        raise ValueError("Validation is not enabled for this fixture")
    return {
        "fixture_id": fixture_id,
        "strategy": strategy,
        "max_states": result["max_states"],
        "max_expansions": result["max_expansions"],
        "max_findings": result["max_findings"],
        "max_browser_actions": result["max_browser_actions"],
        "max_llm_calls": result["max_llm_calls"],
        "validation_enabled": validation_enabled,
        "ai_modes": sorted(modes),
        "seed": result["seed"],
        "max_depth": result["max_depth"],
        "wall_clock_seconds": result["wall_clock_seconds"]
    }


def create_job(db_path, user_id, config, data_root_rel="data/web_platform", idempotency_key=None):
    job_id = uuid.uuid4().hex
    output_rel = (Path(data_root_rel) / "runs" / job_id).as_posix()
    config_json = json.dumps(config, sort_keys=True, separators=(",", ":"))
    with transaction(db_path, immediate=True) as connection:
        if idempotency_key:
            existing = connection.execute("SELECT id, config_json FROM jobs WHERE owner_id = ? AND idempotency_key = ?", (user_id, idempotency_key)).fetchone()
            if existing:
                if existing["config_json"] != config_json:
                    raise ValueError("Idempotency key was already used with different experiment settings")
                return existing["id"], False
        queued = connection.execute("SELECT count(*) FROM jobs WHERE status = 'queued'").fetchone()[0]
        if queued >= MAX_QUEUED_JOBS:
            raise OverflowError("The research queue is full. Try again after a queued experiment starts or finishes.")
        connection.execute("INSERT INTO jobs(id, owner_id, idempotency_key, status, config_json, created_at, output_rel) VALUES (?, ?, ?, 'queued', ?, ?, ?)", (job_id, user_id, idempotency_key, config_json, utc_now(), output_rel))
    return job_id, True


def queue_job_count(db_path):
    connection = connect(db_path)
    try:
        return connection.execute("SELECT count(*) FROM jobs WHERE status = 'queued'").fetchone()[0]
    finally:
        connection.close()


def worker_available(db_path, now=None):
    connection = connect(db_path)
    try:
        row = connection.execute("SELECT updated_at FROM worker_heartbeat WHERE id = 1").fetchone()
    finally:
        connection.close()
    if not row:
        return False
    return (time.time() if now is None else now) - row["updated_at"] <= 15


def write_heartbeat(db_path, worker_id):
    with transaction(db_path, immediate=True) as connection:
        result = connection.execute("UPDATE worker_heartbeat SET updated_at = ? WHERE id = 1 AND worker_id = ?", (time.time(), worker_id))
        return result.rowcount == 1


def acquire_worker(db_path, worker_id, now=None):
    moment = time.time() if now is None else now
    with transaction(db_path, immediate=True) as connection:
        row = connection.execute("SELECT worker_id, updated_at FROM worker_heartbeat WHERE id = 1").fetchone()
        stale = row is None or moment - row["updated_at"] > 15
        if row and not stale and row["worker_id"] != worker_id:
            return False, False
        connection.execute("INSERT INTO worker_heartbeat(id, worker_id, updated_at) VALUES (1, ?, ?) ON CONFLICT(id) DO UPDATE SET worker_id = excluded.worker_id, updated_at = excluded.updated_at", (worker_id, moment))
        return True, stale


def release_worker(db_path, worker_id):
    with transaction(db_path, immediate=True) as connection:
        connection.execute("DELETE FROM worker_heartbeat WHERE id = 1 AND worker_id = ?", (worker_id,))


def claim_job(db_path, worker_id):
    with transaction(db_path, immediate=True) as connection:
        lease = connection.execute("SELECT worker_id, updated_at FROM worker_heartbeat WHERE id = 1").fetchone()
        if not lease or lease["worker_id"] != worker_id or time.time() - lease["updated_at"] > 15:
            return None
        active = connection.execute("SELECT 1 FROM jobs WHERE status IN ('starting', 'running') LIMIT 1").fetchone()
        if active:
            return None
        row = connection.execute("SELECT * FROM jobs WHERE status = 'queued' ORDER BY created_at, id LIMIT 1").fetchone()
        if row is None:
            return None
        updated = connection.execute("UPDATE jobs SET status = 'starting', worker_id = ?, started_at = ? WHERE id = ? AND status = 'queued'", (worker_id, utc_now(), row["id"]))
        if updated.rowcount != 1:
            return None
        return dict(connection.execute("SELECT * FROM jobs WHERE id = ?", (row["id"],)).fetchone())


def update_running(db_path, job_id, worker_id, pid):
    with transaction(db_path, immediate=True) as connection:
        return connection.execute("UPDATE jobs SET status = 'running', process_pid = ? WHERE id = ? AND worker_id = ? AND status = 'starting' AND cancel_requested = 0", (pid, job_id, worker_id)).rowcount == 1


def finish_job(db_path, job_id, status, exit_code=None, error_category=None):
    if status not in TERMINAL_STATUSES:
        raise ValueError("Invalid terminal job status")
    with transaction(db_path, immediate=True) as connection:
        connection.execute("UPDATE jobs SET status = ?, finished_at = ?, exit_code = ?, error_category = ?, process_pid = NULL WHERE id = ? AND status IN ('starting', 'running')", (status, utc_now(), exit_code, error_category, job_id))


def cancellation_requested(db_path, job_id):
    connection = connect(db_path)
    try:
        row = connection.execute("SELECT cancel_requested FROM jobs WHERE id = ?", (job_id,)).fetchone()
        return bool(row and row["cancel_requested"])
    finally:
        connection.close()


def cancel_job(db_path, job_id, user):
    with transaction(db_path, immediate=True) as connection:
        row = connection.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
        if row is None:
            return None, "not_found"
        if user["role"] != "admin" and row["owner_id"] != user["id"]:
            return None, "forbidden"
        if row["status"] == "queued":
            connection.execute("UPDATE jobs SET status = 'canceled', cancel_requested = 1, finished_at = ?, error_category = 'canceled_before_start' WHERE id = ? AND status = 'queued'", (utc_now(), job_id))
            return "canceled", None
        if row["status"] in {"starting", "running"}:
            connection.execute("UPDATE jobs SET cancel_requested = 1 WHERE id = ?", (job_id,))
            return "cancel_requested", None
        return row["status"], "terminal"


def argv_for_job(config, output_rel, python_executable, script_path):
    fixture = FIXTURES[config["fixture_id"]]
    target_url = "http://127.0.0.1:8000" + fixture["route"]
    command = [
        python_executable,
        str(script_path),
        "--target-url", target_url,
        "--output-dir", output_rel,
        "--strategy", config["strategy"],
        "--max-depth", str(config["max_depth"]),
        "--max-expansions", str(config["max_expansions"]),
        "--max-states", str(config["max_states"]),
        "--max-findings", str(config["max_findings"]),
        "--max-llm-calls", str(config["max_llm_calls"]),
        "--max-validations", "1" if config["validation_enabled"] else "0",
        "--max-browser-actions", str(config["max_browser_actions"]),
        "--wall-clock-seconds", str(config["wall_clock_seconds"]),
        "--seed", str(config.get("seed", 42))
    ]
    if "behavior_analysis" in config["ai_modes"]:
        command.append("--behavior-analysis-qwen")
    if "validation_planning" in config["ai_modes"]:
        command.append("--validation-planning-qwen")
    if config["validation_enabled"]:
        command.append("--execute-validation")
    return command


def worker_environment(ai_enabled):
    allowed = {"PATH", "HOME", "LANG", "LC_ALL", "PLAYWRIGHT_BROWSERS_PATH"}
    env = {key: os.environ[key] for key in allowed if key in os.environ}
    if ai_enabled:
        for key in ["PCRAWLER_LLM_BASE_URL", "PCRAWLER_LLM_MODEL", "PCRAWLER_LLM_TIMEOUT"]:
            if key in os.environ:
                env[key] = os.environ[key]
    env["PYTHONUNBUFFERED"] = "1"
    return env


def stop_owned_process(process):
    if process.poll() is not None:
        return
    if os.name == "posix":
        try:
            os.kill(process.pid, signal.SIGINT)
        except ProcessLookupError:
            return
    else:
        process.send_signal(signal.CTRL_BREAK_EVENT if hasattr(signal, "CTRL_BREAK_EVENT") else signal.SIGINT)
    try:
        process.wait(timeout=15)
    except subprocess.TimeoutExpired:
        if os.name == "posix":
            try:
                os.killpg(process.pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
        else:
            process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            if os.name == "posix":
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
            else:
                process.kill()
            process.wait()


def recover_interrupted_jobs(db_path, root):
    connection = connect(db_path)
    rows = connection.execute("SELECT * FROM jobs WHERE status IN ('starting', 'running')").fetchall()
    connection.close()
    for row in rows:
        stopped = _stop_matching_pipeline(row, root)
        if stopped is False:
            raise RuntimeError("A stale pCrawler process group could not be stopped safely")
        finish_job(db_path, row["id"], "interrupted", error_category="worker_restart")


def _process_group_exists(process_group):
    try:
        os.killpg(process_group, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


def _stop_pipeline_group(process_group):
    try:
        os.killpg(process_group, signal.SIGINT)
    except ProcessLookupError:
        return True
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline and _process_group_exists(process_group):
        time.sleep(0.1)
    if not _process_group_exists(process_group):
        return True
    try:
        os.killpg(process_group, signal.SIGTERM)
    except ProcessLookupError:
        return True
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline and _process_group_exists(process_group):
        time.sleep(0.1)
    if not _process_group_exists(process_group):
        return True
    try:
        os.killpg(process_group, signal.SIGKILL)
    except ProcessLookupError:
        return True
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline and _process_group_exists(process_group):
        time.sleep(0.1)
    return not _process_group_exists(process_group)


def _stop_matching_pipeline(row, root):
    pid = row["process_pid"]
    if os.name != "posix" or not pid or not Path(f"/proc/{pid}/cmdline").is_file():
        return
    try:
        command = Path(f"/proc/{pid}/cmdline").read_bytes().decode("utf-8", errors="ignore").split("\0")
    except OSError:
        return
    expected_script = str((Path(root) / "scripts" / "run_pcrawler_pipeline.py").resolve())
    output_path = str(Path(row["output_rel"]))
    if expected_script not in command or output_path not in command:
        return True
    try:
        if os.getpgid(pid) != pid:
            return False
        return _stop_pipeline_group(pid)
    except ProcessLookupError:
        return True
    except PermissionError:
        return False


def make_output_directory(data_root, job_id):
    if not re.fullmatch(r"[0-9a-f]{32}", job_id):
        raise ValueError("Invalid job identifier")
    root = Path(data_root).resolve()
    runs = root / "runs"
    runs.mkdir(parents=True, exist_ok=True, mode=0o700)
    if runs.is_symlink():
        raise ValueError("Run storage cannot be a symlink")
    candidate = runs / job_id
    if candidate.exists() or candidate.is_symlink():
        raise FileExistsError("Job output already exists")
    candidate.resolve(strict=False).relative_to(runs.resolve(strict=True))
    return candidate
