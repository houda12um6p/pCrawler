import json
import time
from pathlib import Path

from playwright.sync_api import sync_playwright


ROOT = Path(__file__).resolve().parents[1]
URL = "http://127.0.0.1:8000"
OBSERVATION_SECONDS = 0.2


def observe(browser, monitor_script, click_button):
    context = browser.new_context()
    context.add_init_script(monitor_script)
    page = context.new_page()
    page.goto(URL, wait_until="networkidle")

    if click_button:
        page.locator("#testButton").click()

    time.sleep(OBSERVATION_SECONDS)
    result = {
        "events": page.evaluate("window.__pcrawlerEvents"),
        "message": page.locator("#result").text_content()
    }
    context.close()
    return result


def main():
    monitor_script = (ROOT / "instrumentation" / "monitor.js").read_text(encoding="utf-8")
    output_path = ROOT / "data" / "raw" / "canvas_check.json"
    output_path.parent.mkdir(parents=True, exist_ok=True)

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        try:
            control = observe(browser, monitor_script, False)
            after_click = observe(browser, monitor_script, True)
        finally:
            browser.close()

    evidence = {
        "url": URL,
        "observation_seconds": OBSERVATION_SECONDS,
        "no_click_control": control,
        "after_click": after_click
    }
    output_path.write_text(json.dumps(evidence, indent=2) + "\n", encoding="utf-8")

    print("Canvas monitor check")
    print(f"No-click events: {len(control['events'])}")
    print(f"After-click events: {len(after_click['events'])}")
    print(f"Success message: {after_click['message']}")
    print(f"Evidence: {output_path}")

    if len(control["events"]) != 0:
        raise SystemExit("No-click control recorded Canvas events")
    if len(after_click["events"]) != 1:
        raise SystemExit("Click condition did not record exactly one Canvas event")
    if after_click["message"] != "Canvas operation executed successfully!":
        raise SystemExit("Canvas operation did not complete successfully")


if __name__ == "__main__":
    main()
