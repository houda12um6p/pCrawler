import json
import os
from pathlib import Path
import signal
import socket
import subprocess
import sys
import tempfile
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
    deadline = time.monotonic() + 20
    last_error = None
    while time.monotonic() < deadline and process.poll() is None:
        try:
            with urllib.request.urlopen(ORIGIN, timeout=1) as response:
                return response.status == 200
        except Exception as error:
            last_error = error
            time.sleep(0.2)
    raise RuntimeError(f"Vite did not become ready: {last_error}")


def main():
    require(free_port(5197), "Frontend test port 5197 is already in use")
    log = tempfile.TemporaryFile(mode="w+t")
    process = subprocess.Popen(["npm", "run", "dev", "--", "--host", "127.0.0.1", "--port", "5197", "--strictPort", "--bypass-lock"], cwd=WEB, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
    try:
        try:
            wait_for_frontend(process)
        except RuntimeError as error:
            log.seek(0)
            raise RuntimeError(f"{error}\n{log.read()}") from error
        state = {"authenticated": False, "created": 0, "details": {}, "cancelled": set(), "reports": 0, "view": "history", "hold_session": False}
        page_errors = []
        screenshot_root = os.environ.get("PCRAWLER_FRONTEND_SCREENSHOTS")
        screenshots = Path(screenshot_root).resolve() if screenshot_root else None
        if screenshots:
            require(screenshots.is_dir() and not screenshots.is_relative_to(ROOT), "Choose an existing screenshot directory outside the repository")

        sys.path.insert(0, str(ROOT))
        from web_backend.research_data import load_historical_records

        # The browser only sees intercepted responses. Curated history makes the test screenshots representative.
        history = load_historical_records()["experiments"]
        findings = [
            {**finding, "experimentId": item["id"], "experimentIdentifier": item["runIdentifier"], "targetFixture": item["targetFixture"]}
            for item in history for finding in item.get("findings", [])
        ]
        reports = [
            {"id": report_id, "name": ref["name"], "type": "Historical report", "availability": "Available"}
            for report_id, ref in {item["reportReference"]["id"]: item["reportReference"] for item in history if item["reportReference"]}.items()
        ]

        def capture(page, name):
            if screenshots:
                page.mouse.move(1, 1)
                page.screenshot(path=screenshots / f"{name}.png", full_page=True)

        def reply(route, status=200, value=None, headers=None, content_type="application/json"):
            route.fulfill(status=status, content_type=content_type, headers=headers or {}, body=value if isinstance(value, str) else json.dumps(value or {}))

        def api(route):
            request = route.request
            path = request.url.split(ORIGIN, 1)[-1]
            method = request.method
            if path == "/api/v1/session" and method == "GET":
                if state["hold_session"]:
                    return
                authenticated = state["authenticated"]
                reply(route, value={"authenticated": authenticated, "user": {"id": "user-1", "username": "test researcher", "role": "admin"} if authenticated else None, "csrf_token": CSRF if authenticated else None, "worker_available": authenticated})
                return
            if path == "/api/v1/auth/csrf" and method == "GET":
                reply(route, value={"csrf_token": "preauth-token"})
                return
            if path == "/api/v1/auth/login" and method == "POST":
                payload = json.loads(request.post_data or "{}")
                require(request.headers.get("x-csrf-token") == "preauth-token", "Login did not include the pre-auth CSRF token")
                require(payload.get("username") == "test researcher", "Login submitted an unexpected account")
                if payload.get("password") != "sample-password":
                    reply(route, 401, {"error": "Sign-in failed"})
                    return
                state["authenticated"] = True
                reply(route, value={"authenticated": True, "user": {"id": "user-1", "username": "test researcher", "role": "admin"}, "csrf_token": CSRF})
                return
            if path == "/api/v1/auth/logout" and method == "POST":
                require(request.headers.get("x-csrf-token") == CSRF, "Logout did not include the session CSRF token")
                state["authenticated"] = False
                reply(route, value={"authenticated": False})
                return
            if path == "/api/v1/experiments" and method == "GET":
                if state["view"] == "error":
                    reply(route, 503, {"error": "Test data temporarily unavailable"})
                    return
                rows = [] if state["view"] == "empty" else history
                reply(route, value={"experiments": [{**item, "findings": []} for item in rows], "metrics": {"platformJobs": state["created"], "historicalExamples": len(rows)}, "workerAvailable": True})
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
                    reply(route, value={"findings": [] if state["view"] == "empty" else findings})
                return
            if path == "/api/v1/reports" and method == "GET":
                reply(route, value={"reports": [] if state["view"] == "empty" else reports})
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
                if job_id.startswith("history-"):
                    reply(route, value=next(item for item in history if item["id"] == job_id))
                    return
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
            state["hold_session"] = True
            loading = browser.new_page()
            loading.route("**/api/v1/**", api)
            loading.goto(ORIGIN, wait_until="domcontentloaded")
            loading.get_by_role("status").filter(has_text="Connecting").wait_for()
            loading.close()
            state["hold_session"] = False
            page = browser.new_page(viewport={"width": 1550, "height": 992})
            page.on("pageerror", lambda error: page_errors.append(str(error)))
            page.route("**/api/v1/**", api)
            page.goto(ORIGIN, wait_until="networkidle")
            capture(page, "login")
            page.keyboard.press("Tab")
            require(page.evaluate("document.activeElement.getAttribute('aria-label') === 'pCrawler'"), "Login brand is unreachable by keyboard")
            page.get_by_label("Username").fill("test researcher")
            page.get_by_label("Password").fill("wrong-password")
            page.get_by_role("button", name="Sign in").click()
            page.get_by_role("alert").filter(has_text="Sign-in failed").wait_for()
            page.get_by_label("Password").fill("sample-password")
            page.get_by_role("button", name="Sign in").click()
            page.get_by_role("heading", name="Overview", exact=True).wait_for()
            metrics = page.locator(".overview-metric strong").all_text_contents()
            require(metrics[:3] == ["0", str(len(history)), str(len(findings))], "Overview totals differ from the supplied records")
            require(sum(map(int, page.locator(".outcome-legend strong").all_text_contents())) == len(history), "Outcome counts do not reconcile")
            require(page.locator(".chart-column").count() == len(history), "Findings chart uses a different record population")
            require(page.locator(".condition-bar").count() == 3, "Verified observation is missing a replay condition")
            for name, duration in [("Project-environment reproduction", "37.08 s"), ("Qwen exploration attempt", "9.92 s")]:
                page.locator(".recent-table tbody tr").filter(has_text=name).get_by_text(duration, exact=True).wait_for()
            capture(page, "overview")
            for width, height in [(1440, 900), (1280, 800), (390, 844)]:
                page.set_viewport_size({"width": width, "height": height})
                capture(page, f"overview-{width}")
                require(page.evaluate("document.documentElement.scrollWidth <= window.innerWidth"), f"Overview overflow at {width}px")
                if width == 390:
                    chart = page.locator(".findings-chart-scroll")
                    require(chart.evaluate("node => node.scrollWidth <= node.clientWidth"), "Mobile findings chart clips experiment bars")
                    require(chart.get_by_role("link").count() == len(history), "Mobile chart drops experiment links")
                    require(chart.locator(".chart-mobile-axis").get_by_text("0", exact=True).is_visible(), "Mobile chart lost its zero origin")
                    require(all(chart.locator(".chart-count").nth(i).is_visible() for i in range(len(history))), "Mobile chart hides counts")
                    chart.get_by_role("link").last.click()
                    page.get_by_role("heading", name="Experiment detail", exact=True).wait_for()
                    nav_home = page.get_by_role("navigation", name="Primary navigation")
                    nav_home.get_by_role("link", name="Overview", exact=True).click()
                    page.get_by_role("heading", name="Overview", exact=True).wait_for()
            page.set_viewport_size({"width": 1550, "height": 992})
            nav = page.get_by_role("navigation", name="Primary navigation")
            page.get_by_role("link", name="View all").click()
            page.get_by_role("heading", name="Experiments", exact=True).wait_for()
            nav.get_by_role("link", name="Overview", exact=True).click()
            page.locator(".overview-create").click()
            page.get_by_role("heading", name="New experiment", exact=True).wait_for()
            for page_name in ["Experiments", "Findings", "Reports"]:
                nav.get_by_role("link", name=page_name, exact=True).click()
                page.get_by_role("heading", name=page_name, exact=True).wait_for()
                capture(page, page_name.lower())
                page.set_viewport_size({"width": 390, "height": 844})
                require(page.evaluate("document.documentElement.scrollWidth <= window.innerWidth"), f"{page_name} overflow on mobile")
                if page_name == "Findings":
                    exact_id = findings[0]["findingId"]
                    link = page.get_by_role("link", name=f"Open finding {exact_id}", exact=True)
                    require(link.get_attribute("title") == exact_id and link.inner_text() != exact_id, "Finding identifier is not shortened with an exact reference")
                    page.get_by_text("Reproducible action association", exact=True).first.wait_for()
                    capture(page, "findings-390")
                    link.click()
                    page.get_by_role("heading", name="Finding detail", exact=True).wait_for()
                    page.get_by_text(exact_id, exact=True).wait_for()
                    require(page.evaluate("document.documentElement.scrollWidth <= window.innerWidth"), "Finding detail overflows on mobile")
                    capture(page, "finding-detail-390")
                if page_name == "Reports":
                    report = page.locator(".report-row").filter(has_text="Controlled deterministic experiment")
                    report.get_by_role("link", name="Deterministic ablation", exact=True).wait_for()
                    require(report.get_by_role("link", name="AI exploration ablation").count() == 0, "Deterministic HTML still linked to AI exploration")
                    require(report.get_by_role("link", name="Download report", exact=True).get_attribute("href") ==
                            "/api/v1/reports/historical-controlled/download", "Deterministic HTML download is unavailable")
                    nav.get_by_role("link", name="Experiments", exact=True).click()
                    page.get_by_role("link", name="AI exploration ablation", exact=False).first.click()
                    page.get_by_text("No historical HTML report available for this experiment.", exact=True).wait_for()
                    finding = next(item for item in findings if item["experimentId"] == "history-ablation-ai-exploration")
                    page.get_by_role("link", name=f"Open finding {finding['findingId']}", exact=True).click()
                    page.get_by_role("heading", name="Finding detail", exact=True).wait_for()
                page.set_viewport_size({"width": 1550, "height": 992})
            nav.get_by_role("link", name="New experiment", exact=True).click()
            page.get_by_label("Research fixture").select_option("dynamic_panels")
            capture(page, "new-experiment")
            require(page.get_by_label("Exploration strategy").locator("option[value=agent]").is_disabled(), "Qwen exploration was enabled without a configured local model")
            require(page.get_by_label("Behavior Analysis proposal with existing contract and fallback").is_disabled(), "Qwen analysis was enabled without a configured local model")
            page.get_by_label("Exploration strategy").select_option("bfs")
            page.get_by_label("Request the existing full-path, prefix-only and no-action validation protocol").check()
            page.get_by_role("button", name="Submit experiment").click()
            page.get_by_role("heading", name="Experiment detail", exact=True).wait_for()
            page.get_by_text("HTMLCanvasElement.prototype.toDataURL").wait_for(timeout=8000)
            page.get_by_text("Reproducible action association", exact=True).wait_for()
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
            state["view"] = "empty"
            page.goto(ORIGIN + "/#/overview")
            page.reload()
            page.get_by_text("No completed reproducible validation is available.").wait_for()
            state["view"] = "error"
            page.reload()
            page.get_by_role("heading", name="Research data unavailable").wait_for()
            state["view"] = "history"
            page.get_by_role("button", name="Retry").click()
            page.get_by_role("heading", name="Recent experiments").wait_for()
            page.get_by_label("Account menu").focus()
            page.keyboard.press("Enter")
            page.get_by_role("button", name="Sign out").wait_for()
            page.keyboard.press("Escape")
            require(not page.get_by_role("button", name="Sign out").is_visible(), "Escape did not close the account menu")
            page.get_by_label("Account menu").click()
            page.get_by_role("button", name="Sign out").click()
            page.get_by_role("heading", name="Research workspace", exact=True).wait_for()
            post_logout = page.evaluate("async () => (await fetch('/api/v1/findings')).status")
            require(post_logout == 401, "Logout did not return the UI to a protected state")
            page.get_by_label("Username").fill("test researcher")
            page.get_by_label("Password").fill("sample-password")
            page.get_by_role("button", name="Sign in").click()
            page.get_by_role("heading", name="Overview", exact=True).wait_for()
            state["authenticated"] = False
            page.evaluate("window.dispatchEvent(new Event('focus'))")
            page.get_by_role("heading", name="Research workspace", exact=True).wait_for()
            browser.close()
        require(not page_errors, "Frontend runtime errors: " + "; ".join(page_errors))
        print("Web frontend check: passed")
        print("Mocked loading, invalid and valid login, expiry, navigation, aggregation, bounded submission, polling stop, validation, downloads, cancellation, logout, empty/error recovery, keyboard account menu and responsive layouts verified")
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
        log.close()


if __name__ == "__main__":
    main()
