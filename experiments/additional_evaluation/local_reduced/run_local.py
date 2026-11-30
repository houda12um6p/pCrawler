"""Separate Mac M3 protocol, serial inference, persistent phase budgets and append-only runs."""
import argparse
import fcntl
import importlib.metadata
import json
import os
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path
from urllib.request import urlopen

from support import LOCAL, PARENT, ROOT, build_plan, fixture_hashes, model_inventory, native_api, previous_integrity
from common import digest, environment, execute, preservation, py, read, utc_id, write_new
from plans import crawl_command, pipeline_command
from run_all import latest, record, run_job as parent_run_job


def source_check():
    checks = {'frozen': preservation(), 'previous_additional_evaluation': previous_integrity()}
    if not all(c['unchanged'] for c in checks.values()):
        raise RuntimeError('Preservation check failed: ' + json.dumps(checks))
    return checks


def init_session():
    source_check()
    directory = ROOT / 'data/raw/additional_evaluation' / ('local_reduced_' + utc_id())
    protocol = read(LOCAL / 'protocol_reduced_m3_v1.json')
    protocol['created_utc'] = utc_id()
    protocol['environment_at_registration'] = environment()
    protocol['benchmark_hashes'] = {str(p.relative_to(ROOT)): digest(p) for p in sorted((ROOT / 'data/benchmarks').rglob('*.json'))}
    protocol['fixture_hashes'] = fixture_hashes()
    protocol['frozen_source_hashes'] = {p: item['sha256'] for p, item in read(PARENT / 'preservation_snapshot.json')['files'].items()}
    protocol['local_profile_source_hashes'] = {str(p.relative_to(ROOT)): digest(p) for p in LOCAL.rglob('*')
                                             if p.is_file() and '__pycache__' not in p.parts}
    # Retain the exact parent prompt/request digest convention without modifying its protocol.
    import ast
    import hashlib
    hashes = {}
    for name, functions in [('exploration_agent', ['request_decision']),
                            ('behavior_analysis_agent', ['system_prompt', 'request_analysis']),
                            ('validation_agent', ['system_prompt', 'request_plan'])]:
        source = (ROOT / 'agents' / (name + '.py')).read_text()
        for n in ast.parse(source).body:
            if isinstance(n, ast.FunctionDef) and n.name in functions:
                hashes[name + '.' + n.name] = hashlib.sha256(ast.get_source_segment(source, n).encode()).hexdigest()
    protocol['prompt_request_sha256'] = hashes
    protocol['prompt_identifiers'] = ['exploration-agent-v2', 'behavior-analysis-v1', 'validation-agent-v1']
    jobs = build_plan(protocol)
    write_new(directory / 'protocol.json', protocol)
    write_new(directory / 'planned_runs.json', jobs)
    write_new(directory / 'attribution_scenarios.json', read(PARENT / 'attribution_scenarios.json'))
    write_new(directory / 'environment.json', protocol['environment_at_registration'])
    write_new(directory / 'preservation_before.json', source_check())
    write_new(directory / 'model_configuration_manifest.json', {
        'selected_tags': protocol['models'], 'selection_rationale': protocol['model_selection_rationale'],
        'status': 'User-selected tags; exact local digests and compatibility pending',
        'parallel_requests': 1, 'resident_models': 1, 'temperature': .1, 'request_timeout_seconds': 60,
        'context_length': 4096, 'remote_inference': False, 'automatic_downloads': False})
    for job in jobs:
        record(directory, job, 'pending', reason='reduced_protocol_registered')
    write_new(directory / 'resource_plan.json', {
        'jobs': dict(Counter(j['phase'] for j in jobs)), 'total_jobs': len(jobs),
        'C_held_out_calls': 80, 'C_development_calls': 4,
        'B_replay_conditions': 210,
        'D_llm_max_calls': 168,
        'E_llm_max_calls': 120,
        'action_reservations': {'A': sum(j['budget'] * j['depth'] for j in jobs if j['phase'] == 'A'),
                                'D': sum(j['budget'] * j['depth'] for j in jobs if j['phase'] == 'D'),
                                'D_llm': 504, 'E': 720},
        'runtime_forecast_minutes_NOT_measurements': {'A': [3, 10], 'B': [4, 15], 'C': [25, 90], 'D': [10, 15], 'D_llm': [5, 15], 'E': [5, 15]},
        'forecast_basis': 'Broad planning envelopes only, informed by workload counts and historical document timings; no fresh browser/model latency available in the sandbox. Hard phase budgets override forecasts and accumulate across resumes.',
        'expected_memory_NOT_measurements': '3B weights about 1.9 GB; 7B weights about 4.7 GB; total serving memory is larger due to caches/runtime and browser. Single resident model, 4096 context and serial requests; actual /api/ps and host RAM/swap recorded before held-out work.',
        'monetary_inference_cost': 0, 'cost_basis': 'Ollama local only; downloads require internet but no paid API',
        'no_HPC': True})
    return directory


def spent(directory, phase):
    return sum(read(p)['elapsed_seconds'] for p in (directory / 'costs').glob('*.json') if read(p)['phase'] == phase)


def cost(directory, phase, operation, elapsed):
    write_new(directory / 'costs' / (utc_id() + '.json'),
              {'phase': phase, 'operation': operation, 'elapsed_seconds': elapsed})


def timed_native(directory, protocol, phase, endpoint, payload=None, timeout=5):
    began = time.monotonic()
    try:
        return native_api(protocol, endpoint, payload, timeout)
    finally:
        cost(directory, phase, endpoint, time.monotonic() - began)


def check_fixture(protocol):
    with urlopen('http://127.0.0.1:8000/__additional_reduced_health', timeout=3) as r:
        data = json.load(r)
    if data.get('profile') != protocol['profile'] or data.get('fixture_hashes') != protocol['fixture_hashes']:
        raise RuntimeError('Fixture identity/source mismatch; start local_reduced/fixture_server.py')


def model_settings(protocol):
    # Exact local endpoint, no request to a user-configured remote service.
    expected = protocol['model_server']['openai_base_url']
    if os.environ.get('PCRAWLER_LLM_BASE_URL', expected).rstrip('/') != expected:
        raise RuntimeError('Use the registered local endpoint ' + expected)
    if float(os.environ.get('PCRAWLER_LLM_TIMEOUT', '60')) != 60:
        raise RuntimeError('Both models require the pre-registered 60-second request timeout')
    os.environ['PCRAWLER_LLM_BASE_URL'] = expected
    os.environ['PCRAWLER_LLM_MODEL'] = 'qwen2.5:3b'
    os.environ['PCRAWLER_LLM_TIMEOUT'] = '60'


def register_runtime(directory, env):
    fingerprint = {k: env.get(k) for k in ['os', 'release', 'architecture', 'python', 'packages']}
    path = directory / 'registrations/runtime_environment.json'
    if path.exists():
        if read(path) != fingerprint:
            raise RuntimeError('Runtime changed after measurements began; use the same environment on resume')
    else:
        write_new(path, fingerprint)
    if env.get('chromium_version'):
        browser = directory / 'registrations/chromium.json'
        value = {'version': env['chromium_version'], 'playwright': env['packages']['playwright']}
        if browser.exists():
            if read(browser) != value:
                raise RuntimeError('Browser build changed within the reduced protocol')
        else:
            write_new(browser, value)


def register_inventory(directory, protocol):
    inventory = model_inventory(protocol)
    path = directory / 'registrations/model_inventory.json'
    if path.exists():
        if read(path) != inventory:
            raise RuntimeError('Installed model/version changed after registration; do not mix configurations on resume')
    else:
        write_new(path, inventory)
    return inventory


def prepare_model(directory, protocol, phase, model, previous_model):
    if previous_model and previous_model != model:
        timed_native(directory, protocol, phase, '/api/generate', {'model': previous_model, 'keep_alive': 0, 'stream': False}, 60)
    loaded = native_api(protocol, '/api/ps').get('models', [])
    for item in loaded:
        tag = item.get('name', item.get('model'))
        if tag != model:
            if tag not in protocol['models']:
                raise RuntimeError('An unrelated model is loaded on the dedicated server; stop it before this experiment')
            timed_native(directory, protocol, phase, '/api/generate', {'model': tag, 'keep_alive': 0, 'stream': False}, 60)
    import psutil
    before = {'available_ram_bytes': psutil.virtual_memory().available, 'swap_out_bytes': psutil.swap_memory().sout}
    if before['available_ram_bytes'] < 2 * 1024**3:
        raise RuntimeError('Less than 2 GiB available RAM before model load; close memory-heavy apps and resume')
    timed_native(directory, protocol, phase, '/api/generate', {'model': model, 'keep_alive': '5m', 'stream': False}, 60)
    loaded = native_api(protocol, '/api/ps').get('models', [])
    after = {'available_ram_bytes': psutil.virtual_memory().available, 'swap_out_bytes': psutil.swap_memory().sout}
    write_new(directory / 'model_loads' / (utc_id() + '.json'), {'model': model, 'before': before, 'after': after, 'ollama_loaded_models': loaded,
              'limitation': '/api/ps allocations are server-reported, not an independently measured process RSS'})
    if len(loaded) != 1 or loaded[0].get('name', loaded[0].get('model')) != model:
        raise RuntimeError('Exactly one selected model must be resident')
    context = loaded[0].get('context_length')
    if context is not None and context != 4096:
        raise RuntimeError('Server-reported context differs from the registered 4096 tokens')
    if after['available_ram_bytes'] < 1024**3 or after['swap_out_bytes'] - before['swap_out_bytes'] > 256 * 1024**2:
        raise RuntimeError('Model warmup exhausted memory headroom or caused substantial swap; close other apps and resume')


def execute_cost(command, attempt, timeout, model, directory, phase):
    result = execute(command, attempt, max(.1, timeout), model)
    cost(directory, phase, 'process:' + str(attempt.relative_to(ROOT)), result['elapsed_seconds'])
    return result


def smoke_model(directory, protocol, phase, model, seconds):
    folder = directory / 'compatibility' / model.replace(':', '_')
    summary = folder / 'compatibility.json'
    if summary.exists():
        return read(summary)['compatible']
    folder.mkdir(parents=True, exist_ok=True)
    outcomes, began = [], time.monotonic()
    for agent in ['behavior', 'validation']:
        outputs = sorted(folder.glob(agent + '_*/evaluation.json'))
        if outputs:
            report = read(outputs[-1])
        else:
            remaining = min(seconds - (time.monotonic() - began),
                            protocol['phase_wall_budget_seconds'][phase] - spent(directory, phase))
            if remaining < 65:
                return False
            attempt = folder / (agent + '_' + utc_id())
            attempt.mkdir()
            command = py('experiments/additional_evaluation/local_reduced/model_cases.py', '--agent', agent,
                         '--development-smoke', '--output', attempt / 'evaluation.json',
                         '--cache', folder / (agent + '_cases'), '--seconds', min(remaining, 150))
            result = execute_cost(command, attempt, min(remaining, 160), model, directory, phase)
            if result['status'] != 'completed':
                return False  # incomplete smoke can resume its genuine case cache
            report = read(attempt / 'evaluation.json')
        outcomes.append(report['model_metadata'].get('parsing_success', 0) > 0 if agent == 'behavior'
                        else report['llm_runtime'].get('successful_responses', 0) > 0)
    write_new(summary, {'model': model, 'compatible': all(outcomes), 'cases_per_agent': 1,
                       'criterion': 'Parseable genuine response per downstream agent; contract rejection remains an experimental outcome'})
    return all(outcomes)


def execute_job(job, attempt, directory, protocol, available):
    if job['kind'] == 'model_benchmark':
        return execute_cost(py('experiments/additional_evaluation/local_reduced/model_cases.py', '--agent', job['agent'],
                               '--output', attempt / 'evaluation.json', '--cache', directory / 'case_cache' / job['job_id'],
                               '--seconds', max(.1, available - 3)), attempt, available, job['model'], directory, job['phase'])
    if job['kind'] == 'crawl':
        result = execute_cost(crawl_command(job, attempt / 'crawl.json'), attempt, min(180, available), job.get('model'), directory, job['phase'])
        if result['status'] == 'completed':
            crawl = read(attempt / 'crawl.json')
            if crawl.get('errors') or crawl.get('agent_errors'):
                result['status'] = 'incomplete'
        return result
    if job['kind'] == 'pipeline':
        return execute_cost(pipeline_command(job, attempt / 'pipeline', protocol), attempt, min(915, available), job.get('model'), directory, job['phase'])
    # B remains the complete existing 15-condition protocol per eligible path.
    # The caller reserves 360 seconds so the existing two subprocess caps fit.
    began = time.monotonic()
    result = parent_run_job(job, attempt, protocol)
    cost(directory, job['phase'], 'attribution:' + job['job_id'], time.monotonic() - began)
    return result


def run(args):
    directory = args.session.resolve()
    directory.relative_to(ROOT / 'data/raw/additional_evaluation')
    protocol, jobs = read(directory / 'protocol.json'), read(directory / 'planned_runs.json')
    if protocol.get('profile') != 'local_reduced_m3_v1':
        raise RuntimeError('This runner cannot modify the original pending manifest')
    source_check()
    for name in ['benchmark_hashes', 'frozen_source_hashes', 'local_profile_source_hashes']:
        for path, expected in protocol[name].items():
            if digest(ROOT / path) != expected:
                raise RuntimeError('Registered file changed: ' + path)
    with (directory / '.reduced_execution.lock').open('a') as guard:
        fcntl.flock(guard, fcntl.LOCK_EX | fcntl.LOCK_NB)
        env = environment()
        write_new(directory / 'preflights' / (utc_id() + '.json'), env)
        states = latest(directory)
        phase, began, executed, current_model = args.phase, time.monotonic(), 0, None
        model_error = None
        try:
            for job in jobs:
                if job['phase'] != phase:
                    continue
                old = states.get(job['job_id'], {})
                if old.get('status') == 'completed':
                    for p, sha in old.get('artifact_hashes', {}).items():
                        if digest(ROOT / p) != sha:
                            raise RuntimeError('Completed artifact changed: ' + p)
                    continue
                if old.get('status') == 'failed' and not args.retry_failed:
                    continue
                remaining = min(args.seconds - (time.monotonic() - began), protocol['phase_wall_budget_seconds'][phase] - spent(directory, phase))
                reservation = 360 if phase == 'B' else 65 if job.get('needs_model') else 1
                reason = None
                if args.max_jobs is not None and executed >= args.max_jobs:
                    reason = 'invocation_job_budget'
                elif remaining < reservation:
                    reason = 'registered_phase_or_invocation_budget'
                elif job['kind'] != 'model_benchmark' and not env['browser_ready']:
                    reason = 'browser_preflight_unavailable'
                elif job['kind'] != 'model_benchmark':
                    try:
                        check_fixture(protocol)
                    except Exception as e:
                        reason = 'fixture_preflight_unavailable:' + type(e).__name__
                if not reason and job.get('needs_model'):
                    try:
                        if model_error:
                            raise RuntimeError(model_error)
                        model_settings(protocol)
                        register_inventory(directory, protocol)
                        register_runtime(directory, env)
                        if current_model != job['model']:
                            previous_model = current_model
                            current_model = job['model']
                            prepare_model(directory, protocol, phase, job['model'], previous_model)
                        if not smoke_model(directory, protocol, phase, job['model'], remaining):
                            raise RuntimeError('Development compatibility unavailable; genuine responses retained')
                    except Exception as e:
                        model_error = type(e).__name__ + ': ' + str(e)
                        reason = 'model_preflight_unavailable'
                        write_new(directory / 'blockers' / (utc_id() + '.json'), {'phase': phase, 'model': job['model'], 'reason': model_error})
                if reason:
                    record(directory, job, 'pending', reason=reason)
                    continue
                register_runtime(directory, env)
                remaining = min(args.seconds - (time.monotonic() - began), protocol['phase_wall_budget_seconds'][phase] - spent(directory, phase))
                if remaining < reservation:
                    record(directory, job, 'pending', reason='budget_after_model_preparation')
                    continue
                attempt = directory / 'attempts' / job['job_id'] / utc_id()
                attempt.mkdir(parents=True)
                record(directory, job, 'running', attempt=str(attempt.relative_to(ROOT)))
                print('Starting', job['job_id'], job.get('model') or job.get('configuration', ''), flush=True)
                result = execute_job(job, attempt, directory, protocol, remaining)
                status = result.pop('status')
                if result.get('returncode') == 75:
                    status = 'interrupted'
                files = {str(p.relative_to(ROOT)): digest(p) for p in attempt.rglob('*') if p.is_file()}
                record(directory, job, status, attempt=str(attempt.relative_to(ROOT)), artifact_hashes=files, **result)
                executed += 1
                print(job['job_id'], status, f"{result['elapsed_seconds']:.2f}s", flush=True)
                if status in ['interrupted', 'timeout']:
                    break
        finally:
            if current_model:
                try:
                    timed_native(directory, protocol, phase, '/api/generate', {'model': current_model, 'keep_alive': 0, 'stream': False}, 60)
                except Exception:
                    pass
            write_new(directory / 'execution_summaries' / (utc_id() + '.json'), {
                'phase': phase, 'jobs_executed': executed, 'invocation_elapsed_seconds': time.monotonic() - began,
                'phase_process_seconds_used': spent(directory, phase),
                'latest_status_counts': dict(Counter(s['status'] for s in latest(directory).values())),
                'preservation': source_check()})
    print('Reduced session:', directory.relative_to(ROOT))


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest='command', required=True)
    sub.add_parser('init')
    for name in ['run', 'status']:
        p = sub.add_parser(name)
        p.add_argument('--session', type=Path, required=True)
        if name == 'run':
            p.add_argument('--phase', choices=['A', 'B', 'C', 'D', 'D_llm', 'E'], required=True)
            p.add_argument('--seconds', type=int, default=1800)
            p.add_argument('--max-jobs', type=int)
            p.add_argument('--retry-failed', action='store_true')
    args = parser.parse_args()
    if args.command == 'init':
        print(init_session().relative_to(ROOT))
    elif args.command == 'status':
        print(json.dumps({'statuses': dict(Counter(s['status'] for s in latest(args.session).values())),
                          'phase_process_seconds_used': {p: spent(args.session, p) for p in read(args.session / 'protocol.json')['phase_wall_budget_seconds']}}, indent=2))
    else:
        if args.seconds < 1 or (args.max_jobs is not None and args.max_jobs < 1):
            parser.error('Budgets must be positive')
        run(args)


if __name__ == '__main__':
    main()
