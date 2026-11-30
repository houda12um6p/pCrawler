"""Authored-path observation using the frozen browser setup and temporal logic."""
import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.crawl_journey import explore_path
import scripts.crawl_journey as crawler
from crawl_adapter import ClickCounter
from playwright.sync_api import sync_playwright


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--route', required=True)
    p.add_argument('--path', required=True)
    p.add_argument('--output', required=True)
    a = p.parse_args()
    output = Path(a.output)
    if output.exists():
        raise SystemExit('Output exists')
    # Only local pre-registered paths are accepted by the supplementary runner.
    if not a.route.startswith('/') or a.route.startswith('//') or any(c in a.route for c in '?#'):
        raise SystemExit('Invalid fixture route')
    start = time.monotonic()
    counter = ClickCounter()
    original_locator = crawler.action_locator
    crawler.action_locator = lambda *args, **kw: counter.wrap(original_locator(*args, **kw))
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        try:
            state, error, actions, blocked, readiness = explore_path(
                browser, (Path(__file__).resolve().parents[2] / 'instrumentation/monitor.js').read_text(),
                'http://127.0.0.1:8000' + a.route, json.loads(a.path), False, [],
                'http://127.0.0.1:8000', 'domcontentloaded')
        finally:
            browser.close()
    with output.open('x') as f:
        json.dump({'state': state, 'error': error, 'recorded_actions': actions,
                   'actual_click_attempts': counter.attempts, 'completed_clicks': counter.completed,
                   'blocked_requests': blocked, 'readiness': readiness,
                   'elapsed_seconds': time.monotonic() - start}, f, indent=2)
    if error:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
