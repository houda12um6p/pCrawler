"""New local profile; all earlier supplementary and frozen artifacts remain read-only."""
import hashlib
import json
import sys
from pathlib import Path
from urllib.request import Request, urlopen

LOCAL = Path(__file__).resolve().parent
PARENT = LOCAL.parent
sys.path.insert(0, str(PARENT))
from common import ROOT, digest, read, write_new


def previous_integrity():
    files = read(LOCAL / 'previous_artifacts_snapshot.json')['files']
    changed = [p for p, sha in files.items() if not (ROOT / p).is_file() or digest(ROOT / p) != sha]
    return {'checked_files': len(files), 'changed_or_missing': changed, 'unchanged': not changed}


def fixture_hashes():
    paths = sorted((ROOT / 'fixtures').rglob('*.html')) + [ROOT / 'fixtures/app.py', ROOT / 'instrumentation/monitor.js', PARENT / 'supplementary_fixtures.py']
    return {str(p.relative_to(ROOT)): digest(p) for p in paths}


def native_api(protocol, endpoint, payload=None, timeout=5):
    origin = protocol['model_server']['native_origin']
    if origin != 'http://127.0.0.1:11435' or not endpoint.startswith('/api/'):
        raise ValueError('Reduced profile permits only its registered loopback Ollama server')
    req = Request(origin + endpoint, data=json.dumps(payload).encode() if payload is not None else None,
                  headers={'Content-Type': 'application/json'}, method='POST' if payload is not None else 'GET')
    with urlopen(req, timeout=timeout) as r:
        return json.load(r)


def model_inventory(protocol):
    tags = native_api(protocol, '/api/tags')['models']
    selected = {}
    for tag in protocol['models']:
        match = next((r for r in tags if r.get('name', r.get('model')) == tag), None)
        if match is None:
            raise RuntimeError('Missing installed local model: ' + tag)
        shown = native_api(protocol, '/api/show', {'model': tag})
        selected[tag] = {'digest': match.get('digest'), 'size_bytes': match.get('size'),
                         'details': match.get('details'), 'parameters': shown.get('parameters'),
                         'model_info': shown.get('model_info'),
                         'template_sha256': hashlib.sha256(shown.get('template', '').encode()).hexdigest(),
                         'system_sha256': hashlib.sha256(shown.get('system', '').encode()).hexdigest()}
    return {'models': selected, 'ollama_version': native_api(protocol, '/api/version').get('version')}


def build_plan(protocol):
    from plans import scenarios
    from metrics import capped_budgets
    jobs = []
    all_routes = scenarios()
    for s in all_routes:
        if s['split'] != 'held_out':
            continue
        for config, depth in [('A0', 0), ('A1', 1), ('A2', s['max_depth'])]:
            jobs.append(dict(phase='A', kind='crawl', configuration=config, scenario=s,
                             strategy='bfs', seed=42, depth=depth, budget=s['max_expansions']))
    for s in read(PARENT / 'attribution_scenarios.json')['scenarios']:
        jobs.append(dict(phase='B', kind='attribution', scenario=s, seed=42))
    # All 3B requests finish before any 7B request, unlike agent-major alternating order.
    for role, model in zip(['original', 'stronger'], protocol['models']):
        for agent in ['behavior', 'validation']:
            jobs.append(dict(phase='C', kind='model_benchmark', agent=agent, model=model,
                             model_role=role, needs_model=True, repetition=0))
    for s in all_routes:
        if s['scenario_id'] not in protocol['D']['routes']:
            continue
        for strategy in protocol['D']['strategies']:
            for seed in protocol['budget_seeds']:
                for budget in capped_budgets(protocol['requested_budgets'], s['max_expansions']):
                    jobs.append(dict(phase='D', kind='crawl', configuration=strategy, scenario=s,
                                     strategy=strategy, seed=seed, depth=s['max_depth'], budget=budget))
        for seed in protocol['D']['llm_seeds']:
            for budget in capped_budgets(protocol['D']['llm_budgets'], s['max_expansions']):
                jobs.append(dict(phase='D_llm', kind='crawl', configuration='agent', scenario=s,
                                 strategy='agent', seed=seed, depth=s['max_depth'], budget=budget,
                                 model='qwen2.5:7b', needs_model=True))
    for config in protocol['E']['configurations']:
        for s in all_routes:
            if s['scenario_id'] in protocol['E']['routes']:
                jobs.append(dict(phase='E', kind='pipeline', scenario=s, configuration=config,
                                 model=None if config == 'E0' else 'qwen2.5:7b', needs_model=config != 'E0', seed=42))
    # Spread optional budget truncation across preselected routes prospectively.
    fixed = [j for j in jobs if j['phase'] not in ['D', 'D_llm', 'E']]
    for phase in ['D', 'D_llm']:
        optional = [j for j in jobs if j['phase'] == phase]
        fixed.extend(sorted(optional, key=lambda j: (j['seed'], j['budget'], j['scenario']['scenario_id'],
                     protocol['D']['strategies'].index(j['strategy']) if j['strategy'] != 'agent' else 0)))
    fixed.extend(j for j in jobs if j['phase'] == 'E')
    jobs = fixed
    for index, job in enumerate(jobs):
        job['job_id'] = f'{index:04d}_{job["phase"]}_{job["kind"]}'
    return jobs
