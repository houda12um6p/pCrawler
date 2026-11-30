"""Reuse the two frozen evaluators; capture genuine proposals at their existing interface."""
import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT, read, write_new
from metrics import selective


def evaluate(agent, split, output, use_model):
    output = Path(output)
    if output.exists():
        raise FileExistsError(output)
    proposals = []
    started = time.monotonic()
    if agent == 'behavior':
        from scripts import evaluate_behavior_analysis as evaluator
        import agents.behavior_analysis_agent as runtime
        dataset = read(ROOT / 'data/benchmarks/behavior_analysis/benchmark_v1_3.json')
        cases = [c for c in dataset['cases'] if c['split'] == split]
        original = runtime.request_analysis

        def capture(config, finding):
            try:
                proposal, metadata = original(config, finding)
                proposals.append({'finding_id': finding['finding_id'], 'proposal': proposal, 'metadata': metadata})
                return proposal, metadata
            except runtime.AgentRequestError as e:
                proposals.append({'finding_id': finding['finding_id'], 'error': str(e), 'metadata': e.metadata})
                raise

        if use_model:
            runtime.request_analysis = capture
            try:
                predictions, execution = evaluator.run_model(cases)
            finally:
                runtime.request_analysis = original
        else:
            predictions = {'baseline': evaluator.baseline_predictions(cases)}
            execution = {}
        report = evaluator.evaluate({**dataset, 'cases': cases}, predictions)
        # Do not publish unavailable model views as if they were experimental arms.
        report['models'] = {k: v for k, v in report['models'].items() if k in predictions}
        report['abstention'] = {k: v for k, v in report['abstention'].items() if k in predictions}
        report['selective_metrics_all_cases'] = {k: selective(cases, v) for k, v in predictions.items()}
        report['predictions'] = predictions
        report.update(execution)
    else:
        from offline_imports import install_browser_import_guard
        dependency_guard = install_browser_import_guard()
        from scripts import evaluate_validation_agent as evaluator
        from agents.exploration_agent import load_configuration
        dataset = read(ROOT / 'data/benchmarks/validation_agent/benchmark_v1.json')
        original = evaluator.request_plan

        def capture(config, model_input):
            try:
                proposal, metadata = original(config, model_input)
                proposals.append({'finding_id': model_input['finding_id'], 'proposal': proposal, 'metadata': metadata})
                return proposal, metadata
            except evaluator.AgentRequestError as e:
                proposals.append({'finding_id': model_input['finding_id'], 'error': str(e), 'metadata': e.metadata})
                raise

        evaluator.request_plan = capture
        try:
            report = evaluator.evaluate_split(dataset, split, load_configuration() if use_model else None,
                                              sum(c['split'] == split for c in dataset['cases']) if use_model else 0, 4)
        finally:
            evaluator.request_plan = original
        if not use_model:
            report['metrics'] = {k: v for k, v in report['metrics'].items() if k in ['fixed_policy', 'deterministic_baseline']}
            report['models_compared'] = list(report['metrics'])
            for row in report['cases']:
                for field in ['raw_qwen_decision', 'guarded_qwen_decision', 'contract_valid', 'fallback_used', 'invalid_plan', 'error_category']:
                    row.pop(field, None)
            report['llm_runtime']['not_requested_evaluator_bookkeeping'] = report['llm_runtime']['errors']
            report['llm_runtime']['errors'] = {}
        # Frozen evaluator totals may use 0 for unavailable tokens. Supplementary canonical totals use null.
        usages = [p.get('metadata', {}).get('token_usage') for p in proposals]
        for field in ['prompt', 'completion']:
            key = field + '_tokens'
            known = [u[key] for u in usages if isinstance(u, dict) and isinstance(u.get(key), int)]
            report['llm_runtime']['total_' + key] = sum(known) if known else None
        report['llm_runtime']['usage_returned_calls'] = sum(isinstance(u, dict) for u in usages)
        report['accepted_model_plans'] = sum(r.get('contract_valid') is True and r.get('fallback_used') is False for r in report['cases']) if use_model else None
        report['fallback_model_plans'] = sum(r.get('fallback_used') is True for r in report['cases']) if use_model else None
        report['browser_import_guard_active'] = dependency_guard
    report.update(evaluation_mode='genuine_local_model' if use_model else 'deterministic_baseline_only',
                  split=split, elapsed_seconds=time.monotonic() - started,
                  proposal_capture='Original request function called unchanged; capture returns the identical object')
    write_new(output, report)
    if use_model:
        # Constructed local inputs contain no sessions. Redact possible sensitive invented strings.
        from agents.behavior_analysis_agent import safe_text
        def clean(value):
            if isinstance(value, str):
                return safe_text(value, 10000)
            if isinstance(value, list):
                return [clean(x) for x in value]
            if isinstance(value, dict):
                return {k: clean(v) for k, v in value.items()}
            return value
        write_new(output.with_name('captured_proposals.json'), clean(proposals))
    return report


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--agent', choices=['behavior', 'validation'], required=True)
    p.add_argument('--split', choices=['development', 'held_out'], default='held_out')
    p.add_argument('--output', required=True)
    p.add_argument('--run-agent', action='store_true')
    a = p.parse_args()
    result = evaluate(a.agent, a.split, a.output, a.run_agent)
    print(a.agent, result['evaluation_mode'], result.get('case_count'))
