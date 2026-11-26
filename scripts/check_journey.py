import json
from pathlib import Path

from playwright.sync_api import sync_playwright


ROOT = Path(__file__).resolve().parents[1]
URL = "http://127.0.0.1:8000/journey"
OBSERVATION_MILLISECONDS = 200
TO_DATA_URL_API = "HTMLCanvasElement.prototype.toDataURL"


def observe(browser, monitor_script, actions):
    context = browser.new_context()
    context.add_init_script(monitor_script)

    try:
        page = context.new_page()
        page.goto(URL, wait_until="networkidle")

        for action in actions:
            page.locator(action).click()

        page.wait_for_timeout(OBSERVATION_MILLISECONDS)
        events = page.evaluate("window.__pcrawlerEvents")
        return {
            "actions": actions,
            "event_count": len(events),
            "events": events,
            "states": {
                "state1": page.locator("#state1").is_visible(),
                "state2": page.locator("#state2").is_visible(),
                "state3": page.locator("#state3").is_visible()
            },
            "heading": page.locator("main section:not([hidden]) h1").text_content(),
            "message": page.locator("#journeyResult").text_content()
        }
    finally:
        context.close()


def main():
    monitor_script = (ROOT / "instrumentation" / "monitor.js").read_text(encoding="utf-8")
    output_path = ROOT / "data" / "raw" / "journey_check.json"
    output_path.parent.mkdir(parents=True, exist_ok=True)

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        try:
            state1 = observe(browser, monitor_script, [])
            state2 = observe(browser, monitor_script, ["#openProduct"])
            state3 = observe(browser, monitor_script, ["#openProduct", "#openCompare"])
        finally:
            browser.close()

    evidence = {
        "url": URL,
        "observation_milliseconds": OBSERVATION_MILLISECONDS,
        "state1": state1,
        "state2": state2,
        "state3": state3
    }
    output_path.write_text(json.dumps(evidence, indent=2) + "\n", encoding="utf-8")

    print("Journey check")
    print(f"State 1 events: {state1['event_count']}")
    print(f"State 2 events: {state2['event_count']}")
    print(f"State 3 events: {state3['event_count']}")
    print(f"Comparison message: {state3['message']}")
    print(f"Evidence: {output_path}")

    if state1["states"] != {"state1": True, "state2": False, "state3": False}:
        raise SystemExit("State 1 visibility is incorrect")
    if state1["heading"] != "Welcome to the Store" or state1["event_count"] != 0:
        raise SystemExit("State 1 did not match the expected result")
    if state2["states"] != {"state1": False, "state2": True, "state3": False}:
        raise SystemExit("State 2 visibility is incorrect")
    if state2["heading"] != "Product Details" or state2["event_count"] != 0:
        raise SystemExit("State 2 did not match the expected result")
    if state3["states"] != {"state1": False, "state2": False, "state3": True}:
        raise SystemExit("State 3 visibility is incorrect")
    if state3["heading"] != "Product Comparison":
        raise SystemExit("State 3 heading is incorrect")
    if [event["api"] for event in state3["events"]] != [TO_DATA_URL_API]:
        raise SystemExit("State 3 did not record exactly one toDataURL event")
    if state3["message"] != "Comparison completed!":
        raise SystemExit("Comparison did not complete successfully")


if __name__ == "__main__":
    main()
