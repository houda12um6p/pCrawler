"""Case-resumable adapter around unchanged evaluators and genuine request functions."""
import argparse
import hashlib
import json
import os
import time
from pathlib import Path

from support import ROOT
from common import digest, read, utc_id, write_new
from metrics import selective


def atomic_record(path, value):
    """Publish a complete, self-hashed JSON record exclusively; retain partial staging files."""
    path.parent.mkdir(parents=True, exist_ok=True)
    encoded = json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()
    envelope = {'value': value, 'sha256': hashlib.sha256(encoded).hexdigest()}
    staging = path.parent / ('staging_' + utc_id() + '.json')
    write_new(staging, envelope)
    os.link(staging, path)  # exclusive destination; no overwrite


def verified_record(path):
    envelope = read(path)
    encoded = json.dumps(envelope['value'], sort_keys=True, separators=(',', ':'), allow_nan=False).encode()
    if hashlib.sha256(encoded).hexdigest() != envelope['sha256']:
        raise RuntimeError('Saved case/response changed: ' + str(path))
    return envelope['value']


def dataset_for(agent):
    name = 'behavior_analysis/benchmark_v1_3.json' if agent == 'behavior' else 'validation_agent/benchmark_v1.json'
    return read(ROOT / 'data/benchmarks' / name)


def one_case(agent, case, cache, configuration):
    """Cache actual responses before guards; recovered responses are reanalysis, not new calls."""
    cache = Path(cache)
    result_path, response_path = cache / 'case_result.json', cache / 'genuine_response.json'
    if result_path.exists():
        result = verified_record(result_path)
        if digest(response_path) != result['response_sha256']:
            raise RuntimeError('Genuine response digest mismatch')
        if verified_record(response_path)['case_id'] != case['case_id']:
            raise RuntimeError('Cached result belongs to another case')
        return result['report']
    if agent == 'behavior':
        import agents.behavior_analysis_agent as runtime
        from scripts import evaluate_behavior_analysis as evaluator
        attribute = 'request_analysis'
    else:
        from offline_imports import install_browser_import_guard
        install_browser_import_guard()
        from scripts import evaluate_validation_agent as evaluator
        runtime = evaluator
        attribute = 'request_plan'
    original = getattr(runtime, attribute)
    recovered = response_path.exists()

    def capture(config, model_input):
        if response_path.exists():
            saved = verified_record(response_path)
        else:
            try:
                proposal, metadata = original(config, model_input)
                saved = {'success': True, 'proposal': proposal, 'metadata': metadata,
                         'source': 'genuine original runtime request', 'case_id': case['case_id']}
            except runtime.AgentRequestError as e:
                saved = {'success': False, 'category': str(e), 'metadata': e.metadata,
                         'source': 'genuine original runtime request error', 'case_id': case['case_id']}
            atomic_record(response_path, saved)
        if saved['case_id'] != case['case_id']:
            raise RuntimeError('Cached response belongs to another case')
        if not saved['success']:
            raise runtime.AgentRequestError(saved['category'], saved['metadata'])
        return saved['proposal'], saved['metadata']

    setattr(runtime, attribute, capture)
    try:
        if agent == 'behavior':
            # run_model loads exactly the registered environment, with unchanged request payloads.
            predictions, execution = evaluator.run_model([case])
            report = {'predictions': predictions, **execution}
        else:
            report = evaluator.evaluate_split({'cases': [case]}, case['split'], configuration, 1, 4)
    finally:
        setattr(runtime, attribute, original)
    report['response_recovered_for_reanalysis'] = recovered
    atomic_record(result_path, {'report': report, 'response_sha256': digest(response_path)})
    return report


def merged_report(agent, dataset, cases, reports, model):
    if agent == 'behavior':
        from scripts.evaluate_behavior_analysis import evaluate
        predictions = {name: {} for name in ['baseline', 'raw_qwen', 'guarded_qwen']}
        executions = []
        for r in reports:
            for name, values in r['predictions'].items():
                predictions[name].update(values)
            executions.extend(r['case_results'])
        result = evaluate({**dataset, 'cases': cases}, predictions)
        result['predictions'] = predictions
        result['case_results'] = executions
        result['selective_metrics_all_cases'] = {name: selective(cases, values) for name, values in predictions.items()}
        flags = [r['execution'] for r in executions]
        latency = [r['latency_seconds'] for r in flags if isinstance(r.get('latency_seconds'), (int, float))]
        usage = [r.get('token_usage') for r in flags]
        known_keys = {key for u in usage if isinstance(u, dict) for key, value in u.items() if isinstance(value, (int, float)) and not isinstance(value, bool)}
        result['model_metadata'] = {
            'model': model, 'prompt_version': 'behavior-analysis-v1', 'temperature': .1, 'timeout_seconds': 60,
            'attempted_calls': len(flags), 'parsing_success': sum(r.get('parsing_success') is True for r in flags),
            'successful_http_responses': sum(r.get('request_success') is True for r in flags),
            'contract_valid': sum(r.get('contract_valid') is True for r in flags),
            'guard_accepted': sum(r.get('sufficiency_accepted') is True for r in flags),
            'fallback_count': sum(r.get('fallback_used') is True for r in flags),
            'mean_latency_seconds': sum(latency) / len(latency) if latency else None,
            'total_latency_seconds': sum(latency) if latency else None,
            'token_usage': {key: sum(u.get(key, 0) for u in usage if isinstance(u, dict) and isinstance(u.get(key, 0), (int, float))) for key in known_keys} or None}
    else:
        from scripts.evaluate_validation_agent import decision_metrics
        rows = [r['cases'][0] for r in reports]
        names = {'fixed_policy': 'fixed_policy', 'deterministic_baseline': 'deterministic_baseline',
                 'raw_qwen': 'raw_qwen_decision', 'guarded_qwen': 'guarded_qwen_decision'}
        metrics = {}
        for name, field in names.items():
            predictions = {r['case_id']: r[field] for r in rows}
            records = {r['case_id']: ({'contract_valid': True, 'fallback_used': False, 'invalid_plan': False}
                       if name in ['fixed_policy', 'deterministic_baseline'] else r) for r in rows}
            metrics[name] = decision_metrics(cases, predictions, records, 4)
        latencies = [r['llm_runtime']['mean_latency_seconds'] for r in reports if r['llm_runtime']['mean_latency_seconds'] is not None]
        totals = {}
        for token in ['prompt', 'completion']:
            amounts = [r['llm_runtime']['total_' + token + '_tokens'] for r in reports
                       if r['llm_runtime'].get('usage_returned_calls', 0) > 0
                       and isinstance(r['llm_runtime'].get('total_' + token + '_tokens'), int)]
            totals['total_' + token + '_tokens'] = sum(amounts) if amounts else None
        result = {'case_count': len(cases), 'cases': rows, 'metrics': metrics, 'equal_validation_budget': 4,
                  'accepted_model_plans': sum(r.get('contract_valid') is True and r.get('fallback_used') is False for r in rows),
                  'fallback_model_plans': sum(r.get('fallback_used') is True for r in rows),
                  'llm_runtime': {'model': model, 'calls_attempted': len(cases),
                                  'successful_responses': sum(r['llm_runtime']['successful_responses'] for r in reports),
                                  'mean_latency_seconds': sum(latencies) / len(latencies) if latencies else None,
                                  'usage_returned_calls': sum(r['llm_runtime'].get('usage_returned_calls', 0) for r in reports), **totals}}
    result.update(evaluation_mode='genuine_local_model', split=cases[0]['split'],
                  persistence='Each case records one genuine request; recovery may revalidate its saved response with zero additional requests',
                  recovered_case_count=sum(r.get('response_recovered_for_reanalysis') is True for r in reports))
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--agent', choices=['behavior', 'validation'], required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--cache', type=Path, required=True)
    parser.add_argument('--seconds', type=float, required=True)
    parser.add_argument('--development-smoke', action='store_true')
    args = parser.parse_args()
    if args.output.exists():
        raise SystemExit('Output exists')
    from agents.exploration_agent import load_configuration
    configuration = load_configuration()
    if configuration['model'] not in ['qwen2.5:3b', 'qwen2.5:7b'] or configuration['base_url'] != 'http://127.0.0.1:11435/v1' or configuration['timeout'] != 60:
        raise SystemExit('Configuration differs from reduced registered model/endpoint/timeout')
    dataset = dataset_for(args.agent)
    split = 'development' if args.development_smoke else 'held_out'
    cases = [c for c in dataset['cases'] if c['split'] == split]
    if args.development_smoke:
        cases = cases[:1]  # first case, independent of its label
    began, reports, new_requests = time.monotonic(), [], 0
    for case in cases:
        cache = args.cache / case['case_id']
        if not (cache / 'case_result.json').exists() and args.seconds - (time.monotonic() - began) < configuration['timeout'] + 2:
            print('Resumable boundary before', case['case_id'], flush=True)
            raise SystemExit(75)
        already_requested = (cache / 'genuine_response.json').exists()
        r = one_case(args.agent, case, cache, configuration)
        new_requests += int(not already_requested)
        # Preserve provider-unavailable usage as null, including request errors.
        if args.agent == 'validation':
            saved = verified_record(cache / 'genuine_response.json')
            usage = saved.get('metadata', {}).get('token_usage')
            r['llm_runtime']['usage_returned_calls'] = int(isinstance(usage, dict))
            for token in ['prompt', 'completion']:
                amount = usage.get(token + '_tokens') if isinstance(usage, dict) else None
                r['llm_runtime']['total_' + token + '_tokens'] = amount
        reports.append(r)
        print(args.agent, len(reports), '/', len(cases), case['case_id'], flush=True)
    result = merged_report(args.agent, dataset, cases, reports, configuration['model'])
    result['elapsed_seconds'] = time.monotonic() - began
    result['development_smoke'] = args.development_smoke
    result['new_requests_this_invocation'] = new_requests
    result['cohort_requests_including_saved_cases'] = len(cases)
    write_new(args.output, result)


if __name__ == '__main__':
    main()
