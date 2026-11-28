import json
import statistics
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
import sys

from playwright.sync_api import sync_playwright


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.build_research_evidence import build_evidence
from agents.behavior_analysis_agent import sufficiency_guard


MONITOR = (ROOT / "instrumentation" / "monitor.js").read_text(encoding="utf-8")


class FixtureHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path.startswith("/fixture.js"):
            body = b"window.invokeCanvas = function () { return document.createElement('canvas').toDataURL(); };"
            content_type = "application/javascript"
        elif self.path.startswith("/multi"):
            body = b"<button id='first'>First</button><button id='last'>Last</button><script>document.querySelector('#first').onclick=()=>document.createElement('canvas').toDataURL();document.querySelector('#last').onclick=()=>document.createElement('canvas').toDataURL();</script>"
            content_type = "text/html"
        elif self.path.startswith("/inline"):
            body = b"<script>document.createElement('canvas').toDataURL()</script>"
            content_type = "text/html"
        else:
            body = b"<script src='/fixture.js?token=private-value'></script><button id='run'>Run</button><script>document.querySelector('#run').onclick=()=>window.invokeCanvas()</script><script>document.createElement('canvas').toDataURL()</script>"
            if self.path.startswith("/external") or self.path.startswith("/fixture"):
                body = b"<script src='/fixture.js?token=private-value'></script><button id='run'>Run</button><script>document.querySelector('#run').onclick=()=>window.invokeCanvas()</script>"
            content_type = "text/html"
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        return


def assert_true(condition, message):
    if not condition:
        raise SystemExit(message)


def build_one(events, path=None):
    path = path or []
    script_url = next((event.get("callsite_sample", {}).get("script_url") for event in events if isinstance(event.get("callsite_sample"), dict) and event["callsite_sample"].get("script_url")), None)
    starting_url = f"{script_url.rsplit('/', 1)[0]}/fixture" if script_url else "http://127.0.0.1:8000/fixture"
    return build_evidence({
        "starting_url": starting_url,
        "api_observations": [{"state_id": "fixture", "path": path, "events": events}],
        "states": [{"id": "fixture", "path": path, "url": starting_url, "interaction_trace": []}],
        "raw_replay_observations": [{"path": path, "events": events, "attribution_complete": True}]
    }, "fixture.json", [])


def main():
    server = HTTPServer(("127.0.0.1", 0), FixtureHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    origin = f"http://127.0.0.1:{server.server_port}"
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            try:
                context = browser.new_context()
                context.add_init_script(MONITOR)
                page = context.new_page()
                page.goto(f"{origin}/external?token=query-secret#fragment-secret")
                page.wait_for_load_state("load")
                initial = page.evaluate("window.__pcrawlerEvents.slice()")
                initial_canvas = [event for event in initial if event["api"] == "HTMLCanvasElement.prototype.toDataURL"]
                assert_true(len(initial_canvas) == 0, "External fixture unexpectedly observed initial Canvas call")
                page.locator("#run").click()
                page.locator("#run").click()
                action_events = page.evaluate("window.__pcrawlerEvents.slice()")
                action_canvas = [event for event in action_events if event["api"] == "HTMLCanvasElement.prototype.toDataURL"]
                assert_true(len(action_canvas) == 2, "API observation count changed after action")
                external = action_canvas[0].get("callsite_sample", {})
                assert_true("callsite_sample" not in action_canvas[1], "More than one callsite sample was captured per API/document")
                assert_true(external.get("kind") == "same_origin", f"Same-origin provenance missing: {external}")
                assert_true(external.get("script_url", "").endswith("/fixture.js"), f"Callsite did not identify the fixture script: {external}")
                assert_true("token" not in json.dumps(external) and "private-value" not in json.dumps(external), "Callsite query data was not sanitized")

                inline_page = context.new_page()
                inline_page.goto(f"{origin}/inline?token=query-secret#fragment-secret")
                inline_events = inline_page.evaluate("window.__pcrawlerEvents.slice()")
                inline_canvas = [event for event in inline_events if event["api"] == "HTMLCanvasElement.prototype.toDataURL"]
                assert_true(len(inline_canvas) == 1, "Initial inline Canvas observation count changed")
                inline = inline_canvas[0].get("callsite_sample", {})
                assert_true(inline.get("kind") == "inline" and inline.get("status") == "measured", f"Inline provenance was not identified: {inline}")

                serialized = json.dumps(build_one([action_canvas[0]], ["run"]))
                enriched = build_one([action_canvas[0]], ["run"])
                provenance = enriched["findings"][0]["observation_context"]["callsite_provenance"]
                assert_true(provenance["status"] == "measured" and provenance["kind"] == "same_origin", f"Builder did not preserve measured provenance: {provenance}")
                provenance_only = {
                    "classification": "potentially_fingerprinting_related",
                    "supporting_evidence": [{"source_field": "observation_context.callsite_provenance"}],
                    "evidence_sufficiency": {"status": "sufficient"}
                }
                accepted, reason = sufficiency_guard(provenance_only, enriched["findings"][0])
                assert_true(not accepted and reason == "fingerprinting_context_missing", "Callsite provenance alone bypassed the behavior sufficiency guard")
                for forbidden in ["Error\n", "at invokeCanvas", "query-secret", "fragment-secret", "private-value", "data:image", "request_body", "password="]:
                    assert_true(forbidden not in serialized, f"Privacy check found forbidden material: {forbidden}")
                assert_true("stack" not in serialized.lower(), "Raw stack information was exported")
                private_event = {
                    "api": "HTMLCanvasElement.prototype.toDataURL",
                    "timestamp_ms": 3,
                    "stack": "Error\\n at privateFunction (https://user:password@example.test/private.js:9:3?token=stack-secret)",
                    "request_body": "private request body",
                    "cookie": "session=private-cookie",
                    "return_value": "data:image/png;base64,raw-fingerprint",
                    "callsite_sample": {"status": "measured", "measured": True, "kind": "same_origin", "relationship": "same_origin", "script_url": "https://user:password@example.test/private.js?token=url-secret#fragment-secret"}
                }
                private_json = json.dumps(build_one([private_event], ["private"]))
                for forbidden in ["privateFunction", "password", "stack-secret", "url-secret", "fragment-secret", "private request body", "private-cookie", "data:image/png", "raw-fingerprint"]:
                    assert_true(forbidden not in private_json, f"Exported finding retained private input: {forbidden}")

                context_no_site = browser.new_context()
                context_no_site.add_init_script("window.__pcrawlerCallsiteEnabled = false;")
                context_no_site.add_init_script(MONITOR)
                no_site_page = context_no_site.new_page()
                no_site_page.goto(f"{origin}/multi")
                no_site_page.locator("#first").click()
                no_site_page.locator("#last").click()
                multi_events = no_site_page.evaluate("window.__pcrawlerEvents.slice()")
                assert_true(len(multi_events) == 2, "Multi-step fixture event count changed")
                multi = build_evidence({
                    "starting_url": f"{origin}/multi",
                    "api_observations": [{"state_id": "last", "path": ["first", "last"], "events": [multi_events[-1]]}],
                    "states": [{"id": "last", "path": ["first", "last"], "url": f"{origin}/multi", "interaction_trace": []}],
                    "raw_replay_observations": [{"path": ["first", "last"], "events": multi_events, "attribution_complete": True}]
                }, "multi.json", [])
                assert_true(multi["findings"][0]["browser_observation"]["event_count"] == 1, "Earlier action leaked into final-action finding")
                assert_true(multi["findings"][0]["observation_context"]["callsite_provenance"]["status"] == "unknown", "Unavailable provenance was not marked unknown")
                unknown = build_one([{"api": "HTMLCanvasElement.prototype.toDataURL", "timestamp_ms": 1}], ["legacy"])
                unknown_context = unknown["findings"][0]["observation_context"]["callsite_provenance"]
                assert_true(unknown_context["status"] == "unknown" and unknown_context["measured"] is False, "Legacy finding did not remain valid with unknown provenance")
                assert_true(unknown["findings"][0]["browser_observation"]["event_count"] == 1, "Legacy evidence event count changed")

                observed = page.evaluate("""() => {
                    const canvas = document.createElement('canvas')
                    const context = canvas.getContext('2d')
                    context.fillRect(0, 0, 1, 1)
                    const image = context.getImageData(0, 0, 1, 1)
                    const dataUrl = canvas.toDataURL()
                    let exception
                    try { context.getImageData(0, 0, 0, 1) } catch (error) { exception = [error.name, error.message] }
                    return {width: image.width, height: image.height, dataLength: image.data.length, dataUrl, exception}
                }""")
                unmonitored = no_site_page.evaluate("""() => {
                    const canvas = document.createElement('canvas')
                    const context = canvas.getContext('2d')
                    context.fillRect(0, 0, 1, 1)
                    const image = context.getImageData(0, 0, 1, 1)
                    const dataUrl = canvas.toDataURL()
                    let exception
                    try { context.getImageData(0, 0, 0, 1) } catch (error) { exception = [error.name, error.message] }
                    return {width: image.width, height: image.height, dataLength: image.data.length, dataUrl, exception}
                }""")
                assert_true(observed == unmonitored, "Wrapped API results or exceptions changed")
                assert_true(observed["width"] == 1 and observed["height"] == 1 and observed["dataLength"] == 4, "Wrapped Canvas result changed")
                assert_true(observed["exception"][0] == "IndexSizeError", "Wrapped Canvas exception changed")
                assert_true(len(page.evaluate("window.__pcrawlerEvents.slice()")) == 5, "Wrapped API event counts were not recorded")
                context.close()
                context_no_site.close()

                timed = {False: [], True: []}
                counts = {}
                for run in range(10):
                    enabled = bool(run % 2)
                    timing_context = browser.new_context()
                    timing_context.add_init_script(f"window.__pcrawlerCallsiteEnabled = {str(enabled).lower()};")
                    timing_context.add_init_script(MONITOR)
                    timing_page = timing_context.new_page()
                    timing_page.goto(f"{origin}/fixture")
                    start = time.perf_counter()
                    counts[enabled] = timing_page.evaluate("""() => {
                        const canvas = document.createElement('canvas')
                        const context = canvas.getContext('2d')
                        for (let index = 0; index < 200; index += 1) context.getImageData(0, 0, 1, 1)
                        return window.__pcrawlerEvents.filter(event => event.api === 'CanvasRenderingContext2D.prototype.getImageData').length
                    }""")
                    timed[enabled].append(time.perf_counter() - start)
                    timing_context.close()
                assert_true(counts[False] == counts[True] == 200, "A/B timing changed observation counts")
                medians = {key: statistics.median(value) for key, value in timed.items()}
                print(json.dumps({"same_origin_callsite": external, "inline_callsite": inline, "unavailable_status": unknown_context["status"], "event_counts": counts, "timing_repetitions_per_mode": 5, "elapsed_seconds_median": {"disabled": medians[False], "enabled": medians[True]}, "elapsed_delta_seconds_median": medians[True] - medians[False], "elapsed_seconds_range": {"disabled": [min(timed[False]), max(timed[False])], "enabled": [min(timed[True]), max(timed[True])]}}, indent=2))
            finally:
                browser.close()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


if __name__ == "__main__":
    main()
