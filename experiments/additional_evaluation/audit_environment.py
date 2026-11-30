"""Record actual setup diagnostics and in-process fixture checks, separate from experiments."""
import argparse
import time
from collections import Counter
from pathlib import Path

from common import ROOT, environment, execute, preservation, py, read, utc_id, write_new
from plans import scenarios


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--session', type=Path, required=True)
    a = p.parse_args()
    target = a.session.resolve() / 'phase0' / utc_id()
    target.mkdir(parents=True)
    env = environment()
    write_new(target / 'environment.json', env)
    from supplementary_fixtures import app
    responses = []
    start = time.monotonic()
    with app.test_client() as client:
        for route in [s['route'] for s in scenarios()] + ['/supplementary/delayed', '/supplementary/periodic', '/supplementary/intermittent']:
            r = client.get(route)
            responses.append({'route': route, 'status': r.status_code, 'response_bytes': len(r.data)})
    write_new(target / 'fixture_inprocess_smoke.json', {'responses': responses,
              'elapsed_seconds': time.monotonic() - start,
              'limitation': 'Flask test client executes no JavaScript and is not a browser experiment'})
    for name, command, timeout in [
        ('fixture_bind', py('experiments/additional_evaluation/supplementary_fixtures.py'), 3),
        ('homepage_browser_smoke', py('scripts/crawl_journey.py', '--url', 'http://127.0.0.1:8000/dynamic-panels',
                                     '--max-depth', 0, '--max-states', 20, '--max-expansions', 10,
                                     '--output', target / 'homepage_browser_smoke/crawl.json'), 20)]:
        directory = target / name
        directory.mkdir()
        result = execute(command, directory, timeout)
        print(name, result)
    write_new(target / 'integrity.json', preservation())
    print(target.relative_to(ROOT))


if __name__ == '__main__':
    main()
