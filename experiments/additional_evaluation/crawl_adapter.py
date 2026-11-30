"""Observe frozen crawler execution without changing selection, timing or scoring."""
import sys
import time
from pathlib import Path

from common import ROOT, write_new


class ClickCounter:
    def __init__(self):
        self.attempts = 0
        self.completed = 0

    def wrap(self, locator):
        owner = self

        class Locator:
            def __getattr__(self, key):
                return getattr(locator, key)

            def click(self, *args, **kwargs):
                owner.attempts += 1
                result = locator.click(*args, **kwargs)
                owner.completed += 1
                return result

        return Locator()


def main():
    from scripts import crawl_journey as crawler
    # Forward the exact original CLI arguments; instrumentation only observes function calls.
    trace = []
    counter = ClickCounter()
    original_locator, original_explore = crawler.action_locator, crawler.explore_path
    crawler.action_locator = lambda *a, **kw: counter.wrap(original_locator(*a, **kw))
    start = time.perf_counter()

    def explore(*args, **kwargs):
        before_attempts, before_completed = counter.attempts, counter.completed
        result = original_explore(*args, **kwargs)
        state, error, reported_actions, blocked, readiness = result
        trace.append({'expansion': len(trace) + 1, 'path': list(args[3]),
                      'elapsed_seconds': time.perf_counter() - start,
                      'click_attempts': counter.attempts - before_attempts,
                      'completed_clicks': counter.completed - before_completed,
                      'cumulative_click_attempts': counter.attempts,
                      'cumulative_completed_clicks': counter.completed,
                      'core_reported_actions': reported_actions,
                      'state_id': state.get('id') if state else None,
                      'events': state.get('events') if state else None,
                      'navigation_observations': state.get('navigation_observations') if state else None,
                      'error': error})
        return result

    crawler.explore_path = explore
    output = Path(sys.argv[sys.argv.index('--output') + 1])
    if output.exists() or output.with_name('execution_trace.json').exists():
        raise SystemExit('Output exists')
    try:
        crawler.main()
    finally:
        write_new(output.with_name('execution_trace.json'), {
            'adapter': 'Observational click and expansion counters; original functions invoked unchanged',
            'click_attempts': counter.attempts, 'completed_clicks': counter.completed, 'expansions': trace})


if __name__ == '__main__':
    main()
