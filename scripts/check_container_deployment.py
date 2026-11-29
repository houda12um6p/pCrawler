import argparse
from datetime import datetime, timezone
from http.cookiejar import CookieJar
import json
import os
from pathlib import Path
import secrets
import shutil
import socket
import subprocess
import tempfile
import time
from urllib.error import HTTPError, URLError
from urllib.request import HTTPCookieProcessor, Request, build_opener


ROOT = Path(__file__).resolve().parents[1]


def run(command, env, timeout=120, check=True):
    result = subprocess.run(command, cwd=ROOT, env=env, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=timeout)
    if check and result.returncode:
        raise RuntimeError(f"Command failed ({result.returncode}): {' '.join(command)}\n{result.stdout[-5000:]}")
    return result


def free_port():
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return listener.getsockname()[1]


def request(opener, origin, path, method="GET", body=None, csrf=None, idempotency=None):
    headers = {"Origin": origin}
    if body is not None:
        headers["Content-Type"] = "application/json"
    if csrf:
        headers["X-CSRF-Token"] = csrf
    if idempotency:
        headers["Idempotency-Key"] = idempotency
    payload = json.dumps(body).encode("utf-8") if body is not None else None
    req = Request(origin + path, data=payload, headers=headers, method=method)
    try:
        with opener.open(req, timeout=10) as response:
            return response.status, response.headers, response.read()
    except HTTPError as error:
        return error.code, error.headers, error.read()
    except URLError:
        return 0, {}, b""


def decode(result):
    return json.loads(result[2].decode("utf-8"))


def wait_for(condition, timeout, label):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        value = condition()
        if value:
            return value
        time.sleep(0.5)
    raise RuntimeError(f"Timed out waiting for {label}")


def compose(project, env, *arguments, timeout=180, check=True):
    command = ["docker", "compose", "-p", project, *arguments]
    return run(command, env, timeout=timeout, check=check)


def run_check(build=True):
    if shutil.which("docker") is None:
        raise RuntimeError("Docker is required for this integration check")
    project = "pcrawlercheck" + secrets.token_hex(4)
    with tempfile.TemporaryDirectory(prefix="pcrawler-deploy-") as secret_dir:
        secret_path = Path(secret_dir) / "platform_session_secret"
        secret_path.write_text(secrets.token_hex(48), encoding="utf-8")
        secret_path.chmod(0o444)
        port = free_port()
        origin = f"http://127.0.0.1:{port}"
        env = dict(os.environ)
        env.update({
            "PCRAWLER_WEB_BIND": "127.0.0.1",
            "PCRAWLER_WEB_PORT": str(port),
            "PCRAWLER_WEB_CONTAINER_PORT": "8080",
            "PCRAWLER_SESSION_SECRET_FILE": str(secret_path),
            "PCRAWLER_ALLOWED_ORIGINS": origin,
            "PCRAWLER_COOKIE_SECURE": "0"
        })
        tls_cert = Path(secret_dir) / "tls_cert.pem"
        tls_key = Path(secret_dir) / "tls_key.pem"
        tls_cert.write_text("configuration-only placeholder", encoding="utf-8")
        tls_key.write_text("configuration-only placeholder", encoding="utf-8")
        https_env = dict(env)
        https_env.update({
            "PCRAWLER_WEB_PORT": "443",
            "PCRAWLER_TLS_CERT_FILE": str(tls_cert),
            "PCRAWLER_TLS_KEY_FILE": str(tls_key),
            "PCRAWLER_HTTPS_ORIGIN": "https://research.example.invalid"
        })
        https_config = run([
            "docker", "compose", "-f", "compose.yaml", "-f", "compose.https.yaml",
            "--profile", "https", "config", "--format", "json"
        ], https_env, timeout=30)
        https_services = json.loads(https_config.stdout)["services"]
        if "web" in https_services or "web_tls" not in https_services:
            raise RuntimeError("The HTTPS profile did not exclude the local HTTP entry point")
        tls_ports = https_services["web_tls"].get("ports", [])
        if len(tls_ports) != 1 or tls_ports[0].get("target") != 8443 or tls_ports[0].get("host_ip") != "127.0.0.1":
            raise RuntimeError("The HTTPS profile does not expose only its loopback TLS entry point")
        if https_services["api"].get("environment", {}).get("PCRAWLER_COOKIE_SECURE") != "1":
            raise RuntimeError("The HTTPS profile does not enable Secure session cookies")
        if build:
            compose(project, env, "build", "api", "fixture", "worker", "web", timeout=600)
        try:
            compose(project, env, "up", "-d", "api", "fixture", "worker", "web", timeout=180)
            wait_for(lambda: request(build_opener(), origin, "/api/v1/health")[0] == 200, 90, "web/API health")
            image_check = "from pathlib import Path; assert not Path('/app/.venv').exists(); assert not Path('/app/web/node_modules').exists(); assert not Path('/app/data/raw').exists(); assert not Path('/app/data/benchmarks').exists()"
            compose(project, env, "run", "--rm", "-T", "--no-deps", "api", "python", "-c", image_check, timeout=30)
            api_health = request(build_opener(), origin, "/api/v1/health")
            if decode(api_health).get("status") != "ok":
                raise RuntimeError("API health response was not ready")
            unauthenticated = request(build_opener(), origin, "/api/v1/experiments")
            if unauthenticated[0] != 401:
                raise RuntimeError("Private research data was available without authentication")
            worker_code = "import socket, urllib.request; names={name for _, name in socket.if_nameindex()}; assert names <= {'lo'}, names; assert urllib.request.urlopen('http://127.0.0.1:8000/dynamic-panels', timeout=3).status == 200; routes=open('/proc/net/route').read().splitlines()[1:]; assert not routes, routes"
            compose(project, env, "exec", "-T", "worker", "python", "-c", worker_code, timeout=30)
            for service in ("api", "fixture", "worker"):
                inspected = run(["docker", "inspect", f"{project}-{service}-1", "--format", "{{json .HostConfig.PortBindings}}"], env, timeout=15)
                if inspected.stdout.strip() not in {"{}", "null"}:
                    raise RuntimeError(f"The {service} service has a host-published port")
            api_networks = json.loads(run(["docker", "inspect", f"{project}-api-1", "--format", "{{json .NetworkSettings.Networks}}"], env, timeout=15).stdout)
            if len(api_networks) != 2:
                raise RuntimeError("The API is not isolated to the two expected internal networks")
            for network_name in api_networks:
                network_info = json.loads(run(["docker", "network", "inspect", network_name], env, timeout=15).stdout)[0]
                if not network_info.get("Internal"):
                    raise RuntimeError("The backend API is attached to a network with external connectivity")
            api_mounts = json.loads(run(["docker", "inspect", f"{project}-api-1", "--format", "{{json .Mounts}}"], env, timeout=15).stdout)
            artifact_mount = next((item for item in api_mounts if item.get("Destination") == "/app/data/web_platform"), None)
            if artifact_mount is None or artifact_mount.get("RW") is not False:
                raise RuntimeError("The API artifact mount is not read-only")
            worker_security = json.loads(run(["docker", "inspect", f"{project}-worker-1", "--format", "{{json .HostConfig}}"], env, timeout=15).stdout)
            worker_config = json.loads(run(["docker", "inspect", f"{project}-worker-1", "--format", "{{json .Config}}"], env, timeout=15).stdout)
            worker_hardening = worker_config.get("User") == "10001:10001" and worker_security.get("ReadonlyRootfs") and "ALL" in worker_security.get("CapDrop", []) and any(value.startswith("no-new-privileges") for value in worker_security.get("SecurityOpt", [])) and worker_security.get("PidsLimit") == 256 and worker_security.get("Memory", 0) <= 3 * 1024 ** 3
            if not worker_hardening:
                raise RuntimeError("The browser worker is missing a required container hardening setting")
            web_ports = json.loads(run(["docker", "inspect", f"{project}-web-1", "--format", "{{json .HostConfig.PortBindings}}"], env, timeout=15).stdout)
            if not web_ports or any(binding.get("HostIp") != "127.0.0.1" for values in web_ports.values() for binding in values):
                raise RuntimeError("The web entry point is not restricted to localhost")
            user_id = "integration-" + secrets.token_hex(6)
            password = secrets.token_urlsafe(30) + "Aa1!"
            env["PC_TEST_USERNAME"] = user_id
            env["PC_TEST_PASSWORD"] = password
            bootstrap_code = "import os; from web_backend.app import create_app; from web_backend.auth import bootstrap_user; a=create_app(); bootstrap_user(a.config['DATABASE_PATH'], os.environ['PC_TEST_USERNAME'], os.environ['PC_TEST_PASSWORD'], 'admin')"
            compose(project, env, "run", "--rm", "-T", "--no-deps", "-e", "PC_TEST_USERNAME", "-e", "PC_TEST_PASSWORD", "api", "python", "-c", bootstrap_code, timeout=60)
            jar = CookieJar()
            client = build_opener(HTTPCookieProcessor(jar))
            csrf_response = request(client, origin, "/api/v1/auth/csrf")
            login_csrf = decode(csrf_response).get("csrf_token")
            login_result = request(client, origin, "/api/v1/auth/login", "POST", {"username": user_id, "password": password}, csrf=login_csrf)
            login_data = decode(login_result)
            if login_result[0] != 200 or not login_data.get("authenticated"):
                raise RuntimeError("Private login failed")
            session_csrf = login_data["csrf_token"]
            cookie = next((item for item in jar if item.name == "pcrawler_session"), None)
            if cookie is None or not cookie.has_nonstandard_attr("HttpOnly"):
                raise RuntimeError("Session cookie is missing the HttpOnly attribute")
            missing_csrf = request(client, origin, "/api/v1/experiments", "POST", {})
            if missing_csrf[0] != 403:
                raise RuntimeError("State-changing request was not protected by CSRF")
            arbitrary_target = request(client, origin, "/api/v1/experiments", "POST", {"target_url": "https://example.org/"}, csrf=session_csrf, idempotency=secrets.token_hex(16))
            if arbitrary_target[0] != 400:
                raise RuntimeError("An arbitrary target URL was not rejected")
            csrf_result = request(client, origin, "/api/v1/session")
            if not decode(csrf_result).get("authenticated"):
                raise RuntimeError("Session was not active after login")
            wait_for(lambda: _worker_ready(client, origin), 30, "browser worker heartbeat")
            compose(project, env, "restart", "api", timeout=60)
            wait_for(lambda: request(client, origin, "/api/v1/session")[0] == 200 and decode(request(client, origin, "/api/v1/session")).get("authenticated"), 45, "session persistence after API restart")
            experiment = {
                "fixture_id": "dynamic_panels",
                "strategy": "bfs",
                "max_states": 20,
                "max_expansions": 12,
                "max_findings": 10,
                "max_browser_actions": 120,
                "max_llm_calls": 0,
                "validation_enabled": True,
                "ai_modes": []
            }
            submitted = request(client, origin, "/api/v1/experiments", "POST", experiment, csrf=session_csrf, idempotency=secrets.token_hex(16))
            if submitted[0] != 202:
                raise RuntimeError(f"Experiment submission failed: {submitted[0]} {submitted[2][:500]!r}")
            first = decode(submitted)
            experiment_id = first["experiment_id"]
            first_detail = wait_for(lambda: _running_detail(client, origin, experiment_id), 60, "experiment worker start")
            queued_payload = dict(experiment)
            queued_payload["validation_enabled"] = False
            queued = request(client, origin, "/api/v1/experiments", "POST", queued_payload, csrf=session_csrf, idempotency=secrets.token_hex(16))
            if queued[0] != 202:
                raise RuntimeError(f"Second queued experiment submission failed: {queued[0]} {queued[2][:500]!r}")
            queued_id = decode(queued)["experiment_id"]
            canceled = request(client, origin, f"/api/v1/experiments/{queued_id}/cancel", "POST", {}, csrf=session_csrf)
            if canceled[0] != 200 or decode(canceled).get("status") != "canceled":
                raise RuntimeError("Queued experiment could not be canceled")
            completed = wait_for(lambda: _terminal_detail(client, origin, experiment_id), 300, "controlled validation experiment")
            if completed.get("status") != "completed":
                logs = compose(project, env, "logs", "--tail", "100", "worker", timeout=30, check=False).stdout
                raise RuntimeError(f"Controlled experiment ended {completed.get('status')}: {completed.get('errors')}\n{logs[-4000:]}")
            findings = completed.get("findings", [])
            canvas = next((item for item in findings if item.get("apiMethod") == "HTMLCanvasElement.prototype.toDataURL"), None)
            if canvas is None:
                raise RuntimeError("The controlled run did not expose the expected Canvas API observation")
            if canvas.get("analysis", {}).get("classification") != "insufficient_evidence":
                raise RuntimeError("The finding purpose was not preserved as insufficient evidence")
            validation = canvas.get("validation")
            if not validation or not isinstance(validation.get("conditions"), dict):
                raise RuntimeError("Deterministic validation condition results were not exposed")
            expected_conditions = {"full_path", "prefix_control", "no_action_control"}
            if not expected_conditions <= set(validation["conditions"]):
                raise RuntimeError("The validation report omitted a control condition")
            condition_counts = {
                key: {
                    "completed": value.get("completed"),
                    "targetEventTrials": value.get("targetEventTrials"),
                    "incompleteCount": len(value.get("incompleteReasons", [])) if isinstance(value.get("incompleteReasons"), list) else None
                }
                for key, value in validation["conditions"].items()
            }
            report_id = "job-" + completed["jobId"]
            report_download = request(client, origin, f"/api/v1/reports/{report_id}/download")
            if report_download[0] != 200 or b"<!doctype html" not in report_download[2][:256].lower():
                raise RuntimeError("Generated report download failed")
            interrupted_submission = request(client, origin, "/api/v1/experiments", "POST", queued_payload, csrf=session_csrf, idempotency=secrets.token_hex(16))
            if interrupted_submission[0] != 202:
                raise RuntimeError("Interrupted-run recovery experiment could not be queued")
            interrupted_id = decode(interrupted_submission)["experiment_id"]
            if _running_detail(client, origin, interrupted_id) is None:
                wait_for(lambda: _running_detail(client, origin, interrupted_id), 60, "worker interruption experiment start")
            run(["docker", "kill", "--signal", "KILL", f"{project}-worker-1"], env, timeout=15)
            worker_state = json.loads(run(["docker", "inspect", f"{project}-worker-1", "--format", "{{json .State}}"], env, timeout=15).stdout)
            if not worker_state.get("Running"):
                run(["docker", "start", f"{project}-worker-1"], env, timeout=15)
            interrupted = wait_for(lambda: _terminal_detail(client, origin, interrupted_id), 90, "interrupted job recovery")
            if interrupted.get("status") != "interrupted":
                raise RuntimeError(f"Worker interruption was not represented honestly: {interrupted.get('status')}")
            logout = request(client, origin, "/api/v1/auth/logout", "POST", {}, csrf=session_csrf)
            if logout[0] != 200:
                raise RuntimeError("Logout failed")
            after_logout = request(client, origin, "/api/v1/experiments")
            after_logout_report = request(client, origin, f"/api/v1/reports/{report_id}/download")
            if after_logout[0] != 401 or after_logout_report[0] != 401:
                raise RuntimeError("Private research data or reports remained available after logout")
            run_id = completed.get("runIdentifier")
            summary = {
                "status": "passed",
                "project": project,
                "fixture": "dynamic_panels",
                "experimentId": experiment_id,
                "runId": run_id,
                "statusAfterRun": completed.get("status"),
                "statesVisited": completed.get("statesVisited"),
                "browserActions": completed.get("browserActions"),
                "apiObservationEvents": completed.get("apiObservationEvents"),
                "findingCount": len(findings),
                "canvasApi": canvas.get("apiMethod"),
                "classification": canvas.get("analysis", {}).get("classification"),
                "validationAssessment": validation.get("assessment"),
                "validationConditions": condition_counts,
                "queuedCancellation": decode(canceled).get("status"),
                "workerRestartRecovery": interrupted.get("status"),
                "reportDownloadStatus": report_download[0],
                "postLogoutDataStatus": after_logout[0],
                "postLogoutReportStatus": after_logout_report[0]
            }
            result_dir = ROOT / "data" / "raw" / "container_deployment"
            result_dir.mkdir(parents=True, exist_ok=True)
            stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
            result_path = result_dir / f"deployment_check_{stamp}_{project[-8:]}.json"
            summary["resultArtifact"] = result_path.relative_to(ROOT).as_posix()
            with result_path.open("x", encoding="utf-8") as stream:
                json.dump(summary, stream, indent=2, sort_keys=True)
                stream.write("\n")
            os.chmod(result_path, 0o600)
            print(json.dumps(summary, sort_keys=True))
        finally:
            compose(project, env, "down", "--volumes", "--remove-orphans", timeout=120, check=False)


def _running_detail(client, origin, public_id):
    result = request(client, origin, "/api/v1/experiments/" + public_id)
    if result[0] != 200:
        return None
    detail = decode(result)
    return detail if detail.get("status") == "running" else None


def _worker_ready(client, origin):
    result = request(client, origin, "/api/v1/session")
    return decode(result).get("worker_available") if result[0] == 200 else None


def _terminal_detail(client, origin, public_id):
    result = request(client, origin, "/api/v1/experiments/" + public_id)
    if result[0] != 200:
        return None
    detail = decode(result)
    return detail if detail.get("status") in {"completed", "failed", "canceled", "interrupted"} else None


def main():
    parser = argparse.ArgumentParser(description="Run isolated local container deployment integration checks.")
    parser.add_argument("--skip-build", action="store_true")
    args = parser.parse_args()
    run_check(build=not args.skip_build)


if __name__ == "__main__":
    main()
