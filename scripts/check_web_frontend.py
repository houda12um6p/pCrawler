import json
import os
from pathlib import Path
import signal
import socket
import subprocess
import sys
import time
import urllib.request
import uuid

from playwright.sync_api import sync_playwright


ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"
ORIGIN = "http://127.0.0.1:5197"
CSRF = "frontend-test-csrf-token"
FIRST_JOB = "job-" + "a" * 32
SECOND_JOB = "job-" + "b" * 32


def require(value, message):
    if not value:
        raise SystemExit(message)


def free_port(port):
    with socket.socket() as client:
        return client.connect_ex(("127.0.0.1", port)) != 0


def wait_for_frontend(process):
    deadline = time.time() + 20
    last_error = None
    while time.time() < deadline and process.poll() is None:
        try:
            with urllib.request.urlopen(ORIGIN, timeout=1) as response:
                return response.status == 200
        except Exception as error:
            last_error = error
            time.sleep(0.2)
    raise RuntimeError(f"Vite did not become ready: {last_error}")


def main():
    require(free_port(5197), "Frontend test port 5197 is already in use")
    process = subprocess.Popen(["npm", "run", "dev", "--", "--host", "127.0.0.1", "--port", "5197", "--strictPort", "--bypass-lock"], cwd=WEB, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    try:
        wait_for_frontend(process)
        state = {"authenticated": False, "created": 0, "details": {}, "cancelled": set(), "reports": 0}
        page_errors = []

        def reply(route, status=200, value=None, headers=None, content_type="application/json"):
            route.fulfill(status=status, content_type=content_type, headers=headers or {}, body=value if isinstance(value, str) else json.dumps(value or {}))

        def api(route):
            request = route.request
            path = request.url.split(ORIGIN, 1)[-1]
            method = request.method
            if path == "/api/v1/session" and method == "GET":
                authenticated = state["authenticated"]
                reply(route, value={"authenticated": authenticated, "user": {"id": "user-1", "username": "test researcher", "role": "admin"} if authenticated else None, "csrf_token": CSRF if authenticated else None, "worker_available": authenticated})
                return
            if path == "/api/v1/auth/csrf" and method == "GET":
                reply(route, value={"csrf_token": "preauth-token"})
                return
            if path == "/api/v1/auth/login" and method == "POST":
                payload = json.loads(request.post_data or "{}")
                require(request.headers.get("x-csrf-token") == "preauth-token", "Login did not include the pre-auth CSRF token")
                require(payload.get("username") == "test researcher" and payload.get("password") == "sample-password", "Login submitted unexpected credentials")
                state["authenticated"] = True
                reply(route, value={"authenticated": True, "user": {"id": "user-1", "username": "test researcher", "role": "admin"}, "csrf_token": CSRF})
                return
            if path == "/api/v1/auth/logout" and method == "POST":
                require(request.headers.get("x-csrf-token") == CSRF, "Logout did not include the session CSRF token")
                state["authenticated"] = False
                reply(route, value={"authenticated": False})
                return
            if path == "/api/v1/experiments" and method == "GET":
                reply(route, value={"experiments": [], "metrics": {"platformJobs": state["created"], "platformObservationEvents": 1, "platformFindings": 1, "platformValidatedAssociations": 1, "historicalExamples": 6}, "workerAvailable": True})
                return
            if path == "/api/v1/experiments" and method == "POST":
                payload = json.loads(request.post_data or "{}")
                require(request.headers.get("x-csrf-token") == CSRF, "Experiment submission did not include CSRF")
                require(len(request.headers.get("idempotency-key", "")) == 32, "Experiment submission omitted its idempotency key")
                require("target_url" not in payload and set(payload) == {"fixture_id", "strategy", "max_states", "max_expansions", "max_findings", "max_browser_actions", "max_llm_calls", "validation_enabled", "ai_modes"}, "Experiment form sent an unsupported field")
                state["created"] += 1
                job_id = FIRST_JOB if state["created"] == 1 else SECOND_JOB
                reply(route, 202, {"job_id": job_id[4:], "experiment_id": job_id, "status": "queued", "created": True})
                return
            if path == "/api/v1/fixtures" and method == "GET":
                reply(route, value={"fixtures": [{"id": "dynamic_panels", "label": "Dynamic panels", "description": "Controlled fixture", "validation_supported": True}]})
                return
            if path == "/api/v1/findings" and method == "GET":
                if not state["authenticated"]:
                    reply(route, 401, {"error": "Authentication required"})
                else:
                    reply(route, value={"findings": []})
                return
            if path == "/api/v1/reports" and method == "GET":
                reply(route, value={"reports": [{"id": "historical-report", "name": "Reviewed local report", "type": "Historical example", "runIdentifier": "run-test", "availability": "Available"}]})
                return
            if path.startswith("/api/v1/reports/") and path.endswith("/download") and method == "GET":
                state["reports"] += 1
                reply(route, value="offline report fixture", content_type="application/octet-stream", headers={"Content-Disposition": "attachment; filename=report.html"})
                return
            if path.startswith("/api/v1/experiments/") and path.endswith("/cancel") and method == "POST":
                require(request.headers.get("x-csrf-token") == CSRF, "Cancellation did not include CSRF")
                state["cancelled"].add(path.split("/")[-2])
                reply(route, value={"status": "cancel_requested"})
                return
            if path.startswith("/api/v1/experiments/") and method == "GET":
                job_id = path.split("/")[-1]
                count = state["details"].get(job_id, 0) + 1
                state["details"][job_id] = count
                canceled = job_id in state["cancelled"]
                status = "canceled" if canceled else "queued" if job_id == FIRST_JOB and count == 1 else "running" if job_id == SECOND_JOB or count == 2 else "completed"
                finding = {
                    "findingId": "job-finding-test",
                    "apiMethod": "HTMLCanvasElement.prototype.toDataURL",
                    "observationCategory": "newly_attributed_action",
                    "eventCount": 1,
                    "interactionPath": ["tab:Specifications", "details:Technical Information"],
                    "analysis": {"classification": "insufficient_evidence", "source": "deterministic_behavior_baseline", "supportingEvidence": ["<img src=x onerror=alert(1)>"], "missingEvidence": ["application_purpose_evidence"]},
                    "validation": {"assessment": "reproducible_action_associated", "requestedRepetitions": 5, "completedTrials": 5, "incompleteTrials": 0, "conditions": {"full_path": {"completed": 5, "targetEventTrials": 5}, "prefix_control": {"completed": 5, "targetEventTrials": 0}, "no_action_control": {"completed": 5, "targetEventTrials": 0}}},
                    "sourceReference": "state-3"
                }
                reply(route, value={"id": job_id, "jobId": job_id[4:], "kind": "live", "runIdentifier": "controlled-test-run", "targetFixture": "dynamic_panels", "targetFixtureLabel": "Dynamic panels", "strategy": "bfs", "status": status, "createdAt": "2026-11-28T12:00:00Z", "startedAt": "2026-11-28T12:00:01Z", "statesVisited": 4, "browserActions": 27, "apiObservationEvents": 1, "elapsedSeconds": 12.5, "findingCount": 1, "errors": [], "modelUsage": [], "findings": [finding] if status == "completed" else [], "reportPath": f"/api/v1/reports/{job_id}/download" if status == "completed" else None, "canCancel": status in {"queued", "running"}, "config": {"strategy": "bfs", "max_states": 20, "max_expansions": 10, "validation_enabled": True}})
                return
            reply(route, 404, {"error": "Not found"})

        with sync_playwright() as playwright:
            browser = playwright.chromium.launch()
            page = browser.new_page(viewport={"width": 1365, "height": 900})
            page.on("pageerror", lambda error: page_errors.append(str(error)))
            page.route("**/api/v1/**", api)
            page.goto(ORIGIN, wait_until="networkidle")
            page.get_by_label("Username").fill("test researcher")
            page.get_by_label("Password").fill("sample-password")
            page.get_by_role("button", name="Sign in").click()
            page.get_by_role("heading", name="Overview", exact=True).wait_for()
            for page_name in ["Experiments", "Findings", "Reports"]:
                page.get_by_role("link", name=page_name, exact=True).click()
                page.get_by_role("heading", name=page_name, exact=True).wait_for()
            page.get_by_role("link", name="New experiment", exact=True).click()
            page.get_by_label("Research fixture").select_option("dynamic_panels")
            require(page.get_by_label("Exploration strategy").locator("option[value=agent]").is_disabled(), "Qwen exploration was enabled without a configured local model")
            require(page.get_by_label("Behavior Analysis proposal with existing contract and fallback").is_disabled(), "Qwen analysis was enabled without a configured local model")
            page.get_by_label("Exploration strategy").select_option("bfs")
            page.get_by_label("Request the existing full-path, prefix-only and no-action validation protocol").check()
            page.get_by_role("button", name="Submit experiment").click()
            page.get_by_role("heading", name="Experiment detail", exact=True).wait_for()
            page.get_by_text("HTMLCanvasElement.prototype.toDataURL").wait_for(timeout=8000)
            page.get_by_text("reproducible_action_associated").wait_for()
            page.get_by_text("<img src=x onerror=alert(1)>", exact=True).wait_for()
            require(page.locator("img").count() == 0, "Research-derived evidence was interpreted as HTML")
            require(state["details"].get(FIRST_JOB, 0) >= 3, "Status polling did not reach the completed state")
            first_detail_calls = state["details"][FIRST_JOB]
            page.wait_for_timeout(1800)
            require(state["details"][FIRST_JOB] == first_detail_calls, "Status polling continued after terminal completion")
            page.set_viewport_size({"width": 390, "height": 844})
            require(page.evaluate("document.documentElement.scrollWidth <= window.innerWidth"), "Experiment details overflowed the mobile viewport")
            report_link = page.get_by_role("link", name="Download research report")
            report_href = report_link.get_attribute("href")
            report_response = page.evaluate("async (href) => { const response = await fetch(href); return {status: response.status, body: await response.text(), type: response.headers.get('content-type')}; }", report_href)
            require(report_href == f"/api/v1/reports/{FIRST_JOB}/download" and report_response["status"] == 200 and report_response["body"] == "offline report fixture" and state["reports"] == 1, f"Authenticated report link failed: href={report_href!r} response={report_response!r}")
            page.get_by_role("link", name="New experiment", exact=True).click()
            page.get_by_role("button", name="Submit experiment").click()
            page.get_by_role("heading", name="Experiment detail", exact=True).wait_for()
            page.get_by_role("button", name="Cancel experiment").click()
            page.get_by_text("Canceled", exact=True).wait_for(timeout=8000)
            page.get_by_role("button", name="Sign out").click()
            page.get_by_role("heading", name="Research workspace", exact=True).wait_for()
            post_logout = page.evaluate("async () => (await fetch('/api/v1/findings')).status")
            require(post_logout == 401, "Logout did not return the UI to a protected state")
            browser.close()
        require(not page_errors, "Frontend runtime errors: " + "; ".join(page_errors))
        print("Web frontend check: passed")
        print("Mocked login, navigation, bounded submission, polling stop, result rendering, validation display, report download, cancellation, logout and mobile overflow verified")
    finally:
        if process.poll() is None:
            try:
                os.killpg(process.pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                process.wait(timeout=5)


if __name__ == "__main__":
    main()
