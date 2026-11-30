"""Append-only, resumable, serial supplementary experiments. See README before inference."""
import argparse
import json
import os
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

from common import HERE, ROOT, digest, environment, execute, preservation, py, read, utc_id, write_new
from plans import crawl_command, pipeline_command, plan


def events(directory):
    return [read(p) for p in sorted((directory / 'events').glob('*.json'))]


def latest(directory):
    result = {}
    for event in events(directory):
        result[event['job_id']] = event
    return result


def record(directory, job, status, **extra):
    event = dict(job_id=job['job_id'], status=status, utc=utc_id(), **extra)
    write_new(directory / 'events' / (event['utc'] + '.json'), event)
    return event


def runnable(previous, retry_failed=False):
    if previous is None or previous['status'] == 'pending':
        return True
    if previous['status'] == 'completed':
        return False
    return retry_failed


def run_job(job, directory, protocol):
    if job['kind'] == 'crawl':
        result = execute(crawl_command(job, directory / 'crawl.json'), directory, 180, job.get('model'))
        if result['status'] == 'completed':
            crawl = read(directory / 'crawl.json')
            if crawl.get('errors') or crawl.get('agent_errors'):
                result['status'] = 'incomplete'
        return result
    if job['kind'] == 'pipeline':
        return execute(pipeline_command(job, directory / 'pipeline', protocol), directory,
                       protocol['E']['wall_clock_seconds'] + 15, job.get('model'))
    if job['kind'] == 'model_benchmark':
        command = py('experiments/additional_evaluation/run_model_comparison.py', '--agent', job['agent'],
                     '--split', 'held_out', '--output', directory / 'evaluation.json')
        if job.get('needs_model'):
            command.append('--run-agent')
        return execute(command, directory, 1800, job.get('model'))
    s = job['scenario']
    # No actual/intent/labels in commands or runtime evidence.
    observed = directory / 'observed'
    observed.mkdir()
    command = py('experiments/additional_evaluation/browser_adapter.py', '--route', s['route'],
                 '--path', json.dumps(s['path'], separators=(',', ':')), '--output', observed / 'observation.json')
    result = execute(command, observed, 60)
    if result['status'] != 'completed' or not s['replay_applicable']:
        return result
    replay = directory / 'replay'
    replay.mkdir()
    command = py('experiments/additional_evaluation/replay_adapter.py', '--url', 'http://127.0.0.1:8000' + s['route'],
                 '--path', json.dumps(s['path'], separators=(',', ':')), '--api', s['api'],
                 '--runs', 5, '--output', replay / 'validation.json')
    validation = execute(command, replay, 300)
    result['elapsed_seconds'] += validation['elapsed_seconds']
    result['status'] = validation['status']
    return result


def fixture_start(directory):
    """Use only our owned server; refuse an unknown existing listener."""
    from urllib.request import urlopen
    try:
        with urlopen('http://127.0.0.1:8000/', timeout=1):
            raise RuntimeError('Port 8000 already serves content; stop it before starting this isolated suite')
    except OSError:
        pass
    log = (directory / ('fixture_' + utc_id() + '.log')).open('x')
    process = subprocess.Popen(py('experiments/additional_evaluation/supplementary_fixtures.py'),
                               cwd=ROOT, stdout=log, stderr=log)
    try:
        for _ in range(50):
            if process.poll() is not None:
                raise RuntimeError('Fixture server exited')
            try:
                with urlopen('http://127.0.0.1:8000/dynamic-panels', timeout=1) as r:
                    if r.status == 200:
                        return process, log
            except OSError:
                time.sleep(0.1)
        raise RuntimeError('Fixture server readiness failed')
    except BaseException:
        process.terminate()
        process.wait(timeout=5)
        log.close()
        raise


def new_session(args):
    directory = ROOT / 'data/raw/additional_evaluation' / utc_id()
    directory.mkdir(parents=True, exist_ok=False)
    protocol = read(HERE / 'protocol.json')
    env = environment()
    if args.models:
        models = args.models.split(',')
        if len(models) != 2 or len(set(models)) != 2 or any(m not in env['installed_models'] for m in models):
            raise SystemExit('--models requires two distinct exact locally discovered model IDs, original then stronger')
        if models[0] != 'qwen2.5:3b':
            raise SystemExit('The matched original baseline must use the discovered qwen2.5:3b tag')
        if not args.model_rationale:
            raise SystemExit('Record --model-rationale before held-out evaluation')
        if env.get('timeout_seconds') != protocol['C']['timeout_seconds']:
            raise SystemExit('Set PCRAWLER_LLM_TIMEOUT=60 for the registered matched timeout')
        protocol['models'] = models
        protocol['model_selection_rationale'] = args.model_rationale
    protocol['environment'] = env
    protocol['created_utc'] = utc_id()
    protocol['benchmark_hashes'] = {str(p.relative_to(ROOT)): digest(p) for p in sorted((ROOT / 'data/benchmarks').rglob('*.json'))}
    protocol['runtime_hashes'] = {str(p.relative_to(ROOT)): digest(p) for folder in ['agents', 'instrumentation'] for p in sorted((ROOT / folder).glob('*')) if p.is_file()}
    protocol['supplementary_source_hashes'] = {str(p.relative_to(ROOT)): digest(p) for p in sorted(HERE.glob('*')) if p.is_file()}
    protocol['prompt_identifiers'] = ['exploration-agent-v2', 'behavior-analysis-v1', 'validation-agent-v1']
    # Hash complete request functions, including the exploration prompt literal.
    import ast
    prompt_hashes = {}
    for name, functions in [('exploration_agent', ['request_decision']), ('behavior_analysis_agent', ['system_prompt', 'request_analysis']), ('validation_agent', ['system_prompt', 'request_plan'])]:
        source = (ROOT / 'agents' / (name + '.py')).read_text()
        import hashlib
        for node in ast.parse(source).body:
            if isinstance(node, ast.FunctionDef) and node.name in functions:
                prompt_hashes[name + '.' + node.name] = hashlib.sha256(ast.get_source_segment(source, node).encode()).hexdigest()
    protocol['prompt_request_sha256'] = prompt_hashes
    protocol['deviations'].append('Offline Agent 3 can use an import-only Playwright guard when the package is absent; browser calls raise immediately. Pure planning, contracts and model requests remain original.')
    write_new(directory / 'protocol.json', protocol)
    write_new(directory / 'environment.json', env)
    write_new(directory / 'preservation_before.json', preservation())
    write_new(directory / 'attribution_scenarios.json', read(HERE / 'attribution_scenarios.json'))
    jobs = plan(protocol)
    write_new(directory / 'planned_runs.json', jobs)
    write_new(directory / 'model_configuration_manifest.json', {
        'selected_tags': protocol['models'], 'selection_rationale': protocol['model_selection_rationale'],
        'status': 'development compatibility pending' if protocol['models'] else 'blocked: no installed tags discovered',
        'remote_inference': False, 'automatic_downloads': False,
        'structured_output': 'No server-enforced response_format in frozen runtime; plain JSON contract checked after response',
        'qwen_flags': 'Enable configured model; no family enforcement in runtime'})
    return directory, protocol, env, jobs


def smoke_models(directory, protocol):
    """Development only, exact unchanged interfaces; never pick a winner by held-out scores."""
    ok = set()
    for model in protocol['models']:
        found = list((directory / 'compatibility').glob('*/compatibility.json'))
        previous = [read(p) for p in found if read(p)['model'] == model]
        if previous:
            if previous[-1]['compatible']:
                ok.add(model)
            continue
        target = directory / 'compatibility' / utc_id()
        target.mkdir(parents=True)
        outcomes = []
        # Complete development split for both downstream contracts (14 requests per model).
        for agent in ['behavior', 'validation']:
            attempt = target / agent
            attempt.mkdir()
            result = execute(py('experiments/additional_evaluation/run_model_comparison.py', '--agent', agent,
                                '--split', 'development', '--run-agent', '--output', attempt / 'evaluation.json'),
                             attempt, 900, model)
            if result['status'] != 'completed':
                outcomes.append(False)
                continue
            r = read(attempt / 'evaluation.json')
            outcomes.append(r.get('model_metadata', {}).get('parsing_success', 0) > 0 if agent == 'behavior'
                            else r.get('llm_runtime', {}).get('successful_responses', 0) > 0)
        compatible = all(outcomes)
        write_new(target / 'compatibility.json', {'model': model, 'compatible': compatible,
                  'criterion': 'At least one parseable genuine response for each downstream agent; contract rejections remain outcomes'})
        if compatible:
            ok.add(model)
    return ok


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument('--resume', type=Path)
    p.add_argument('--phases', default='A,B,C,D,D_llm,E')
    p.add_argument('--seconds', type=int, default=6600, help='Stop before next job at this session budget')
    p.add_argument('--max-jobs', type=int)
    p.add_argument('--retry-failed', action='store_true')
    p.add_argument('--models', help='Two exact installed IDs: original,stronger; only for new session')
    p.add_argument('--model-rationale')
    p.add_argument('--plan-only', action='store_true')
    args = p.parse_args(argv)
    if not preservation()['unchanged']:
        raise SystemExit('Frozen file integrity check failed')
    if args.resume:
        directory = args.resume.resolve()
        directory.relative_to(ROOT / 'data/raw/additional_evaluation')
        protocol, env, jobs = read(directory / 'protocol.json'), environment(), read(directory / 'planned_runs.json')
        if args.models:
            raise SystemExit('Model configurations are immutable on resume; create a new session')
        for path, expected in protocol['benchmark_hashes'].items():
            if digest(ROOT / path) != expected:
                raise SystemExit('Benchmark changed since registration')
        write_new(directory / 'preflights' / (utc_id() + '.json'), env)
    else:
        directory, protocol, env, jobs = new_session(args)
    print('Session:', directory.relative_to(ROOT), flush=True)
    lock = directory / '.execution.lock'
    # Advisory lock prevents simultaneous resume without deleting historical lock records.
    import fcntl
    with lock.open('a') as guard:
        try:
            fcntl.flock(guard, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise SystemExit('Session already executing')
        start = time.monotonic()
        states = latest(directory)
        selected = set(args.phases.split(','))
        server, log = None, None
        # Never call a remote/changed unavailable configuration, including when resuming.
        compatible = smoke_models(directory, protocol) if (protocol['models'] and not args.plan_only
                     and env['model_ready'] and env.get('timeout_seconds') == protocol['C']['timeout_seconds']
                     and all(m in env['installed_models'] for m in protocol['models'])) else set()
        executed = 0
        try:
            for job in jobs:
                previous = states.get(job['job_id'])
                if previous and previous['status'] == 'completed':
                    for path, expected in previous.get('artifact_hashes', {}).items():
                        if not (ROOT / path).is_file() or digest(ROOT / path) != expected:
                            raise SystemExit('Completed artifact changed; preserved run will not be rerun: ' + path)
                if job['phase'] not in selected or not runnable(previous, args.retry_failed):
                    continue
                reason = None
                browser = job['kind'] != 'model_benchmark'
                if args.plan_only:
                    reason = 'plan_only'
                elif browser and not env['browser_ready']:
                    reason = 'browser_preflight_unavailable'
                elif job.get('needs_model') and (not job.get('model') or job['model'] not in compatible):
                    reason = 'model_selection_or_compatibility_unavailable'
                elif time.monotonic() - start >= args.seconds or (args.max_jobs is not None and executed >= args.max_jobs):
                    reason = 'session_resource_budget'
                if reason:
                    # Avoid duplicate pending events on a resume with unchanged prerequisites.
                    if not previous or previous.get('reason') != reason:
                        record(directory, job, 'pending', reason=reason)
                    continue
                if browser and server is None:
                    try:
                        server, log = fixture_start(directory)
                    except RuntimeError as e:
                        record(directory, job, 'pending', reason=str(e))
                        env['browser_ready'] = False
                        continue
                attempt = directory / 'attempts' / job['job_id'] / utc_id()
                attempt.mkdir(parents=True)
                record(directory, job, 'running', attempt=str(attempt.relative_to(ROOT)))
                try:
                    result = run_job(job, attempt, protocol)
                except BaseException as e:
                    record(directory, job, 'interrupted', attempt=str(attempt.relative_to(ROOT)), error=type(e).__name__)
                    raise
                artifact_hashes = {str(p.relative_to(ROOT)): digest(p) for p in attempt.rglob('*') if p.is_file()}
                record(directory, job, result.pop('status'), attempt=str(attempt.relative_to(ROOT)),
                       artifact_hashes=artifact_hashes, **result)
                executed += 1
                print(job['job_id'], latest(directory)[job['job_id']]['status'], flush=True)
        finally:
            if server:
                server.terminate()
                server.wait(timeout=5)
                log.close()
            write_new(directory / 'execution_summaries' / (utc_id() + '.json'), {
                'observed_runner_seconds': time.monotonic() - start, 'jobs_executed': executed,
                'latest_status_counts': dict(Counter(v['status'] for v in latest(directory).values())),
                'preservation': preservation()})
    print('Finished at resumable boundary:', directory.relative_to(ROOT))


if __name__ == '__main__':
    main()
