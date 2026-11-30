"""Work counts are exact registrations; latency/memory forecasts are explicitly uncertain."""
import argparse
from collections import defaultdict
from pathlib import Path

from common import read, write_new


def estimate(session):
    session = Path(session)
    jobs, protocol = read(session / 'planned_runs.json'), read(session / 'protocol.json')
    groups = defaultdict(list)
    for j in jobs:
        groups[j['phase']].append(j)
    rows = []
    for phase, group in groups.items():
        crawls, actions, trials, calls = 0, 0, 0, 0
        for j in group:
            if j['kind'] == 'crawl':
                crawls += 1
                actions += j['budget'] * j['depth']
                calls += j['budget'] if j.get('needs_model') else 0
            elif j['kind'] == 'attribution':
                s = j['scenario']
                crawls += 1
                actions += len(s['path'])
                if s['replay_applicable']:
                    trials += 15
                    actions += 5 * (2 * len(s['path']) - 1)
            elif j['kind'] == 'model_benchmark':
                if j.get('needs_model'):
                    calls += 24 if j['agent'] == 'behavior' else 16
            else:
                crawls += 1
                trials += 15
                actions += protocol['E']['max_browser_actions']
                calls += 30 if j.get('needs_model') else 0
        rows.append({'phase': phase, 'registered_jobs': len(group), 'primary_crawls': crawls,
                     'max_recorded_action_reservation': actions, 'max_condition_trials': trials,
                     'max_llm_requests': calls, 'fresh_measured_browser_latency_seconds': None,
                     'fresh_measured_model_latency_seconds': None, 'expected_memory_bytes': None,
                     'estimated_api_charge': 0, 'charge_basis': 'local inference only; no remote API authorized',
                     'limitation': 'E may create a second fallback crawl; frozen accounting is a lower bound on discarded work'})
    write_new(session / 'resource_estimates.json', {'phases': rows,
        'development_smoke_additional_requests': 28,
        'development_smoke_basis': '6 Agent 2 plus 8 Agent 3 development inputs per model, two models; not held-out selection',
        'timeout_envelope_seconds_for_C_heldout_inference': 240 * 60,
        'forecast_basis': 'Fresh browser/model latency unavailable. C alone has a 14,400 s request-timeout envelope; this is a planning ceiling, not predicted or observed runtime.',
        'hpc_plan_required': True,
        'memory_policy': 'No stronger tag or quantization discovered. Do not infer model fit from 16 GiB host RAM. Inventory accelerator, free RAM, model files and context settings on execution host first.',
        'smoke_latency_refinement': 'Populate only after a genuine browser/model smoke succeeds; offline benchmark latency cannot estimate browser/model work.'})
    return rows


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--session', type=Path, required=True)
    a = p.parse_args()
    for row in estimate(a.session):
        print(row)
