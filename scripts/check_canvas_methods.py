import json
from pathlib import Path

from playwright.sync_api import sync_playwright


ROOT = Path(__file__).resolve().parents[1]
URL = "http://127.0.0.1:8000"
OBSERVATION_MILLISECONDS = 200


def observe(browser, monitor_script, button_id=None):
    context = browser.new_context()
    context.add_init_script(monitor_script)

    try:
        page = context.new_page()
        page.goto(URL, wait_until="networkidle")

        if button_id:
            page.locator(button_id).click()

        page.wait_for_timeout(OBSERVATION_MILLISECONDS)
        return {
            "events": page.evaluate("window.__pcrawlerEvents"),
            "message": page.locator("#result").text_content()
        }
    finally:
        context.close()


def main():
    monitor_script = (ROOT / "instrumentation" / "monitor.js").read_text(encoding="utf-8")
    output_path = ROOT / "data" / "raw" / "canvas_methods_check.json"
    output_path.parent.mkdir(parents=True, exist_ok=True)

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        try:
            no_click = observe(browser, monitor_script)
            to_data_url = observe(browser, monitor_script, "#testButton")
            get_image_data = observe(browser, monitor_script, "#readPixelsButton")
        finally:
            browser.close()

    evidence = {
        "url": URL,
        "observation_milliseconds": OBSERVATION_MILLISECONDS,
        "no_click_control": no_click,
        "to_data_url": to_data_url,
        "get_image_data": get_image_data
    }
    output_path.write_text(json.dumps(evidence, indent=2) + "\n", encoding="utf-8")

    print("Canvas methods check")
    print(f"No-click events: {len(no_click['events'])}")
    print(f"toDataURL events: {len(to_data_url['events'])}")
    print(f"getImageData events: {len(get_image_data['events'])}")
    print(f"Canvas message: {to_data_url['message']}")
    print(f"Pixel read message: {get_image_data['message']}")
    print(f"Evidence: {output_path}")

    if no_click["events"]:
        raise SystemExit("No-click control recorded Canvas events")
    if [event["api"] for event in to_data_url["events"]] != ["HTMLCanvasElement.prototype.toDataURL"]:
        raise SystemExit("toDataURL condition did not record the expected event")
    if [event["api"] for event in get_image_data["events"]] != ["CanvasRenderingContext2D.prototype.getImageData"]:
        raise SystemExit("getImageData condition did not record the expected event")
    if to_data_url["message"] != "Canvas operation executed successfully!":
        raise SystemExit("Canvas operation did not complete successfully")
    if get_image_data["message"] != "Pixel read executed successfully!":
        raise SystemExit("Pixel read did not complete successfully")


if __name__ == "__main__":
    main()
