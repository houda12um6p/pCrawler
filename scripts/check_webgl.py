import json
from pathlib import Path

from playwright.sync_api import sync_playwright


ROOT = Path(__file__).resolve().parents[1]
URL = "http://127.0.0.1:8000"
OBSERVATION_MILLISECONDS = 200
WEBGL_API = "WebGLRenderingContext.prototype.getParameter"


def observe(browser, monitor_script, click_button=False, check_webgl=False):
    context = browser.new_context()
    context.add_init_script(monitor_script)

    try:
        page = context.new_page()
        page.goto(URL, wait_until="networkidle")
        webgl_available = None

        if check_webgl:
            webgl_available = page.evaluate("Boolean(document.createElement('canvas').getContext('webgl'))")

        if click_button:
            page.locator("#webglButton").click()

        page.wait_for_timeout(OBSERVATION_MILLISECONDS)
        return {
            "webgl_available": webgl_available,
            "events": page.evaluate("window.__pcrawlerEvents"),
            "message": page.locator("#result").text_content()
        }
    finally:
        context.close()


def main():
    monitor_script = (ROOT / "instrumentation" / "monitor.js").read_text(encoding="utf-8")
    output_path = ROOT / "data" / "raw" / "webgl_check.json"
    output_path.parent.mkdir(parents=True, exist_ok=True)

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        try:
            no_click = observe(browser, monitor_script)
            after_click = observe(browser, monitor_script, True, True)
        finally:
            browser.close()

    evidence = {
        "url": URL,
        "observation_milliseconds": OBSERVATION_MILLISECONDS,
        "webgl_available": after_click["webgl_available"],
        "no_click_control": no_click,
        "after_click": after_click
    }
    output_path.write_text(json.dumps(evidence, indent=2) + "\n", encoding="utf-8")

    print("WebGL monitor check")
    print(f"WebGL available: {after_click['webgl_available']}")
    print(f"No-click WebGL events: {len(no_click['events'])}")
    print(f"After-click WebGL events: {len(after_click['events'])}")
    print(f"WebGL message: {after_click['message']}")
    print(f"Evidence: {output_path}")

    if no_click["events"]:
        raise SystemExit("No-click control recorded WebGL events")
    if not after_click["webgl_available"]:
        raise SystemExit("WebGL is unavailable in this browser environment")
    if [event["api"] for event in after_click["events"]] != [WEBGL_API]:
        raise SystemExit("WebGL interaction did not record the expected event")
    if not isinstance(after_click["events"][0]["parameter"], int):
        raise SystemExit("WebGL event did not record a numeric parameter")
    if after_click["message"] != "WebGL operation executed successfully!":
        raise SystemExit("WebGL operation did not complete successfully")


if __name__ == "__main__":
    main()
