"""New derived directory per invocation. Never fill missing performance measurements with zero."""
import argparse
import csv
import json
import statistics
from collections import Counter, defaultdict
from pathlib import Path

from common import ROOT, preservation, read, utc_id, write_new
from metrics import confusion, normalized_auc, pipeline_levels, ratio, repeated
from run_all import events, latest
from scripts.score_research_evaluation import score_record


def csv_new(path, rows, fields=None):
    fields = fields or list(dict.fromkeys(k for r in rows for k in r)) or ['status']
    with Path(path).open('x', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        for row in rows:
            writer.writerow({k: json.dumps(v, sort_keys=True) if isinstance(v, (list, dict)) else v for k, v in row.items()})


def optional(path):
    if not path or not Path(path).is_file():
        return None
    try:
        return read(path)
    except (ValueError, OSError):
        return None


def crawl_metrics(job, state, truth):
    row = {'job_id': job['job_id'], 'phase': job['phase'], 'configuration': job['configuration'],
           'strategy': job['strategy'], 'scenario_id': job['scenario']['scenario_id'],
           'route': job['scenario']['route'], 'split': job['scenario']['split'],
           'seed': job['seed'], 'depth': job['depth'], 'effective_budget': job['budget'],
           'status': state['status'], 'matched_targets': None, 'expected_targets': len(truth['targets']),
           'target_recall': None, 'actual_click_attempts': None, 'actual_browser_actions': None,
           'elapsed_seconds': state.get('elapsed_seconds'), 'time_to_first_matched_target': None,
           'actions_to_first_matched_target': None, 'first_discovery_status': 'unavailable'}
    artifact = ROOT / state['attempt'] / 'crawl.json' if state.get('attempt') else None
    row['artifact'] = str(artifact.relative_to(ROOT)) if artifact else None
    crawl = optional(artifact)
    if crawl is None:
        return row, [], None
    canonical = score_record({'artifact': str(artifact), 'status': state['status']}, truth)
    summary = crawl.get('summary', {})
    row.update({k: canonical[k] for k in ['matched_targets', 'expected_targets', 'target_recall']})
    row['canonical_score_on_available_artifact'] = True
    row.update(states=summary.get('states_discovered'), expansions=summary.get('expansions_attempted'),
               expansions_completed=len(crawl.get('api_observations', [])),
               core_reported_actions=summary.get('transitions_attempted'),
               crawler_seconds=summary.get('elapsed_seconds'), stop_reason=summary.get('stop_reason'),
               errors=len(crawl.get('errors', [])))
    observations = crawl.get('api_observations', [])
    nav = crawl.get('navigation_observations', [])
    row['raw_replay_events'] = sum(len(o['events']) for o in crawl.get('raw_replay_observations', []))
    row['distinct_api_methods'] = len({e['api'] for o in observations + nav for e in o.get('events', [])})
    row['initial_load_observations'] = sum(len(o['events']) for o in observations if not o['path'])
    row['interaction_associated_observations'] = sum(len(o['events']) for o in observations if o['path'])
    row['navigation_load_observations'] = sum(len(o['events']) for o in nav)
    decisions = crawl.get('agent_decisions', [])
    row['llm_calls'] = len(decisions) + len(crawl.get('agent_errors', []))
    latency = [d['request_latency_seconds'] for d in decisions if d.get('request_latency_seconds') is not None]
    row['llm_latency_seconds'] = sum(latency) if latency else None
    for token in ['prompt_tokens', 'completion_tokens']:
        known = [d['token_usage'][token] for d in decisions if isinstance(d.get('token_usage'), dict) and isinstance(d['token_usage'].get(token), int)]
        row[token] = sum(known) if known else None
    accounting = optional(artifact.with_name('execution_trace.json'))
    trace = []
    if accounting:
        row['actual_click_attempts'] = accounting['click_attempts']
        row['actual_browser_actions'] = accounting['completed_clicks']
        expected = {(t['api'], tuple(t['path']), t['context']) for t in truth['targets']}
        found, seen_states = set(), set()
        for step in accounting['expansions']:
            if step.get('state_id') is not None and step['state_id'] not in seen_states:
                seen_states.add(step['state_id'])
                for event in step.get('events') or []:
                    found.add((event['api'], tuple(step['path']), 'action_associated' if step['path'] else 'initial_load'))
            for n in step.get('navigation_observations') or []:
                for event in n.get('events', []):
                    found.add((event['api'], tuple(n['action_prefix']), 'navigation_load'))
            n = len(found & expected)
            t = dict(job_id=job['job_id'], scenario_id=row['scenario_id'], strategy=row['strategy'], seed=row['seed'],
                     effective_budget=row['effective_budget'], expansion=step['expansion'],
                     browser_actions=step['cumulative_completed_clicks'], click_attempts=step['cumulative_click_attempts'],
                     elapsed_seconds=step['elapsed_seconds'], matched_targets=n, target_recall=ratio(n, len(expected)))
            trace.append(t)
            if n and row['time_to_first_matched_target'] is None:
                row['time_to_first_matched_target'] = step['elapsed_seconds']
                row['actions_to_first_matched_target'] = step['cumulative_completed_clicks']
        row['first_discovery_status'] = 'reached' if row['time_to_first_matched_target'] is not None else 'not_reached_within_observed_budget'
    # Exact labels stay canonical. Show alternate API paths explicitly without granting extra credit.
    row['unmatched_observed_paths'] = canonical['unexpected_observed_api_paths']
    return row, trace, canonical


def summarize_crawls(rows, fields):
    groups = defaultdict(list)
    for row in rows:
        groups[tuple(row.get(f) for f in fields)].append(row)
    result = []
    for key, group in groups.items():
        complete = [r for r in group if r['status'] == 'completed' and r['target_recall'] is not None]
        measured = [r for r in group if r['target_recall'] is not None]
        r = dict(zip(fields, key))
        r.update(planned=len(group), completed=len(complete), failed=sum(x['status'] in ['failed', 'timeout', 'incomplete', 'interrupted'] for x in group),
                 pending=sum(x['status'] == 'pending' for x in group),
                 completed_target_hits=sum(x['matched_targets'] for x in complete) if complete else None,
                 completed_target_opportunities=sum(x['expected_targets'] for x in complete) if complete else None,
                 completed_target_recall=ratio(sum(x['matched_targets'] for x in complete), sum(x['expected_targets'] for x in complete)),
                 available_artifact_hits=sum(x['matched_targets'] for x in measured) if measured else None,
                 measured_artifacts=len(measured),
                 missing_outcomes=len(group) - len(measured))
        for metric in ['target_recall', 'elapsed_seconds', 'actual_browser_actions', 'expansions']:
            stats = repeated([x.get(metric) for x in complete])
            r[metric + '_mean'], r[metric + '_sd'] = stats['mean'], stats['sd']
        result.append(r)
    return result


def attribution(job, state):
    s = job['scenario']
    target = ROOT / state['attempt'] if state.get('attempt') else None
    obs = optional(target / 'observed/observation.json') if target else None
    validation = optional(target / 'replay/validation.json') if target else None
    counts = optional(target / 'replay/replay_accounting.json') if target else None
    observation_process = optional(target / 'observed/process_result.json') if target else None
    replay_process = optional(target / 'replay/process_result.json') if target else None
    rows = []
    for method in ['B0', 'B1', 'B2']:
        pred, decision = None, 'unavailable'
        if obs and obs.get('state'):
            observed_state = obs['state']
            events = observed_state.get('raw_replay_events', []) if method == 'B0' else observed_state.get('events', [])
            pred = any(e['api'] == s['api'] for e in events)
            decision = 'conclusive'
            if method == 'B2':
                if not s['replay_applicable']:
                    pred, decision = None, 'unsupported'
                elif pred:
                    assessment = (validation or {}).get('summary', {}).get('assessment')
                    if assessment in ['reproducible_action_associated', 'not_reproduced']:
                        pred = assessment == 'reproducible_action_associated'
                    else:
                        pred, decision = None, 'inconclusive' if validation else 'unavailable'
        rows.append({'job_id': job['job_id'], 'scenario_id': s['scenario_id'], 'scenario_type': s['type'],
                     'method': method, 'actual': s['actual_final_responsibility'], 'prediction': pred,
                     'decision_status': decision, 'status': state['status'],
                     'raw_observation': str((target / 'observed/observation.json').relative_to(ROOT)) if obs else None,
                     'raw_validation': str((target / 'replay/validation.json').relative_to(ROOT)) if validation else None,
                     'replay_assessment': (validation or {}).get('summary', {}).get('assessment'),
                     'condition_trials_attempted': counts.get('conditions_attempted') if counts else None,
                     'condition_trials_completed': sum(c['complete'] for c in counts['conditions']) if counts else None,
                     'observation_actions': obs.get('completed_clicks') if obs else None,
                     'replay_clicks': counts.get('completed_clicks') if counts else None,
                     'elapsed_seconds': ((observation_process or {}).get('elapsed_seconds') if method != 'B2'
                                         else state.get('elapsed_seconds')),
                     'validation_added_seconds': (replay_process or {}).get('elapsed_seconds') if method == 'B2' else None})
    return rows


def model_rows(job, state):
    if not state.get('attempt'):
        return [], []
    r = optional(ROOT / state['attempt'] / 'evaluation.json')
    if r is None:
        return [], []
    source = str((ROOT / state['attempt'] / 'evaluation.json').relative_to(ROOT))
    rows = []
    for name, metrics in r.get('models', r.get('metrics', {})).items():
        row = {'job_id': job['job_id'], 'model': job.get('model') or 'deterministic', 'view': name,
               'repetition': job['repetition'], 'agent': job['agent'], 'artifact': source,
               'cases': r['case_count'], 'evaluation_mode': r['evaluation_mode'], 'status': state['status']}
        row.update(metrics)
        if job['agent'] == 'behavior':
            row.update(r['selective_metrics_all_cases'].get(name, {}))
            row.update({'macro_precision': statistics.mean(v['precision'] for v in metrics['per_class'].values()),
                        'macro_recall': statistics.mean(v['recall'] for v in metrics['per_class'].values())})
            row.update(r['abstention'].get(name, {}))
            row['execution_metadata'] = r.get('model_metadata')
            if r.get('model_metadata'):
                m = r['model_metadata']
                row['accepted_proposals'] = m.get('guard_accepted')
                row['fallback_count'] = m.get('fallback_count')
                row['contract_rejections'] = sum(x['execution'].get('parsing_success') is True and x['execution'].get('contract_valid') is False for x in r.get('case_results', []))
                row['sufficiency_rejections'] = sum(x['execution'].get('contract_valid') is True and x['execution'].get('sufficiency_accepted') is False for x in r.get('case_results', []))
        else:
            row['accuracy'] = metrics['correct_decision_rate_all_cases']
            row['accepted_proposals'] = r.get('accepted_model_plans')
            row['fallback_count'] = r.get('fallback_model_plans')
            if r['evaluation_mode'] == 'genuine_local_model':
                policy_errors = {'Finding is not eligible for validation', 'Validation budget exhausted',
                                 'Unsupported-action decision does not match source evidence',
                                 'Navigation-load decision does not match source evidence',
                                 'Initial-load decision does not match source evidence',
                                 'Already-validated decision does not match source evidence'}
                row['policy_rejections'] = sum(c.get('error_category') in policy_errors for c in r['cases'])
                row['contract_rejections'] = sum(c.get('invalid_plan') is True and c.get('error_category') not in policy_errors for c in r['cases'])
                row['valid_proposals'] = sum(c.get('contract_valid') is True for c in r['cases'])
                # This taxonomy describes the existing rejection messages; it is not a stronger validator.
                row['rejection_taxonomy'] = 'Frozen validate_plan errors separated by existing rejection message; no new acceptance checks'
        rows.append(row)
    predictions = [{'job_id': job['job_id'], 'agent': job['agent'], 'artifact': source, **v}
                   for v in r.get('case_results', r.get('cases', []))]
    if job['agent'] == 'behavior' and not predictions:
        predictions = [{'job_id': job['job_id'], 'agent': 'behavior', 'artifact': source,
                        'case_id': k, 'classification': v, 'view': view}
                       for view, values in r['predictions'].items() for k, v in values.items()]
    return rows, predictions


def pipeline_row(job, state):
    row = {'job_id': job['job_id'], 'configuration': job['configuration'], 'scenario_id': job['scenario']['scenario_id'],
           'seed': job['seed'], 'status': state['status'], 'findings': None,
           **{k: None for k in ['level1', 'level2', 'level3', 'level4', 'level5', 'strict_success']}}
    if not state.get('attempt'):
        return row
    base = ROOT / state['attempt'] / 'pipeline'
    report, crawl = optional(base / 'pipeline_report.json'), optional(base / 'crawl.json')
    if report is None:
        return row
    row.update(pipeline_levels(report, crawl or {}))
    row.update(findings=len(report.get('findings', [])), elapsed_seconds=report.get('elapsed_seconds'),
               model_usage=report.get('model_usage'), global_usage=report.get('global_usage'),
               artifact=str((base / 'pipeline_report.json').relative_to(ROOT)))
    findings = report.get('findings', [])
    classes = [(f.get('behavior_analysis') or {}).get('accepted_classification') for f in findings]
    row['potentially_fingerprinting_related'] = classes.count('potentially_fingerprinting_related')
    row['insufficient_evidence'] = classes.count('insufficient_evidence')
    row['reproduced_action_associations'] = len(row['validated_findings'])
    row['inconclusive_validations'] = sum((f.get('validation_plan') or {}).get('deterministic_execution', {}).get('assessment') == 'inconclusive' for f in findings)
    row['stop_reasons'] = (crawl or {}).get('summary', {}).get('stop_reason')
    row['errors'] = report.get('errors', [])
    usage = report.get('global_usage', {})
    row['core_reported_browser_actions'] = usage.get('browser_actions')
    row['validation_trials'] = usage.get('validation_condition_trials')
    row['replay_clicks_recorded'] = usage.get('validation_action_clicks')
    fallback = report.get('configuration', {}).get('strategy_used') == 'bfs_fallback'
    row['action_measurement_status'] = 'recorded_lower_bound' if fallback or report.get('errors') or (crawl or {}).get('errors') else 'completed_recorded_actions'
    row['actual_browser_actions'] = usage.get('browser_actions') if row['action_measurement_status'] == 'completed_recorded_actions' else None
    # Recover actual attempts from preserved raw request records where the frozen summary can lose a discarded crawl.
    attempted_crawl = optional(base / 'crawl_agent_attempt.json')
    raw_exploration = attempted_crawl if attempted_crawl is not None else crawl or {}
    row['exploration_requests'] = len(raw_exploration.get('agent_decisions', [])) + len(raw_exploration.get('agent_errors', []))
    row['exploration_accepted_in_final_investigation'] = 0 if fallback else len((crawl or {}).get('agent_decisions', []))
    analysis = optional(base / 'analysis_annotations.json') or {}
    planning = optional(base / 'validation_plans.json') or {}
    annotations = analysis.get('annotations', [])
    plans = planning.get('plans', [])
    for name, metadata in [('behavior', [a.get('execution', {}) for a in annotations]),
                           ('planning', [p.get('model_execution', {}) for p in plans])]:
        actual = [m for m in metadata if m.get('attempted') is True or isinstance(m.get('latency_seconds'), (int, float))]
        row[name + '_requests'] = len(actual)
        row[name + '_accepted'] = sum(m.get('contract_valid') is True and m.get('fallback_used') is False for m in actual)
        row[name + '_rejected'] = sum(m.get('fallback_used') is True for m in actual)
        row[name + '_fallbacks'] = sum(m.get('fallback_used') is True for m in metadata)
    metadata = [d for d in raw_exploration.get('agent_decisions', [])] + [a.get('execution', {}) for a in annotations] + [p.get('model_execution', {}) for p in plans]
    latency = [m.get('latency_seconds', m.get('request_latency_seconds')) for m in metadata]
    latency = [v for v in latency if isinstance(v, (int, float))]
    row['total_recorded_model_latency_seconds'] = sum(latency) if latency else None
    for key in ['prompt_tokens', 'completion_tokens']:
        values = [m['token_usage'][key] for m in metadata if isinstance(m.get('token_usage'), dict) and isinstance(m['token_usage'].get(key), int)]
        row[key] = sum(values) if values else None
    if crawl:
        truth = read(ROOT / 'data/benchmarks/pcrawler_research/ground_truth.json')[job['scenario']['split']][job['scenario']['scenario_id']]
        score = score_record({'artifact': str(base / 'crawl.json'), 'status': state['status']}, truth)
        row['matched_targets'] = score['matched_targets']
        row['expected_targets'] = score['expected_targets']
    corrected = dict(report)
    corrected['model_usage'] = {
        'exploration': {'calls': row['exploration_requests'], 'accepted': row['exploration_accepted_in_final_investigation']},
        'behavior_analysis': {'calls': row['behavior_requests'], 'accepted': row['behavior_accepted']},
        'validation_planning': {'calls': row['planning_requests'], 'accepted': row['planning_accepted']}}
    row.update(pipeline_levels(corrected, crawl or {}))
    return row


def aggregate(session, output=None):
    session = Path(session).resolve()
    session.relative_to(ROOT / 'data/raw/additional_evaluation')
    output = Path(output) if output else ROOT / 'docs/additional_evaluation' / (session.name + '_' + utc_id())
    output.mkdir(parents=True, exist_ok=False)
    jobs = read(session / 'planned_runs.json')
    states = latest(session)
    # Ground truth is loaded only by this offline analysis process.
    truth = read(ROOT / 'data/benchmarks/pcrawler_research/ground_truth.json')
    a, b, d, traces, details, model, predictions, pipelines = [], [], [], [], [], [], [], []
    for job in jobs:
        state = states.get(job['job_id'], {'status': 'pending'})
        if job['kind'] == 'crawl':
            row, trace, detail = crawl_metrics(job, state, truth[job['scenario']['split']][job['scenario']['scenario_id']])
            (a if job['phase'] == 'A' else d).append(row)
            if job['phase'] != 'A':
                traces.extend(trace)
            if detail:
                details.append({'job_id': job['job_id'], 'canonical_score': detail})
        elif job['kind'] == 'attribution':
            b.extend(attribution(job, state))
        elif job['kind'] == 'model_benchmark':
            rows, preds = model_rows(job, state)
            model.extend(rows)
            predictions.extend(preds)
        else:
            pipelines.append(pipeline_row(job, state))
    csv_new(output / 'interaction_depth_runs.csv', a)
    csv_new(output / 'interaction_depth_summary.csv', summarize_crawls(a, ['split', 'configuration']))
    csv_new(output / 'interaction_depth_by_route.csv', summarize_crawls(a, ['split', 'scenario_id', 'configuration']))
    write_new(output / 'interaction_depth_details.json', details)
    csv_new(output / 'attribution_runs.csv', b)
    summaries = []
    for method in ['B0', 'B1', 'B2']:
        group = [r for r in b if r['method'] == method]
        observed = [r for r in group if r['raw_observation'] is not None]
        metrics = confusion(observed)
        if not observed:
            for k in ['tp', 'fp', 'tn', 'fn', 'precision', 'recall', 'f1', 'false_positive_rate', 'coverage', 'inconclusive_rate', 'unsupported_rate']:
                metrics[k] = None
        summaries.append({'method': method, 'registered': len(group), 'observed_cases': len(observed),
                          'pending_or_missing': len(group) - len(observed), **metrics})
    csv_new(output / 'attribution_summary.csv', summaries)
    csv_new(output / 'attribution_confusion_matrices.csv', [{k: r[k] for k in ['method', 'tp', 'fp', 'tn', 'fn', 'conclusive', 'unresolved', 'outside_binary']} for r in summaries])
    write_new(output / 'attribution_scenarios.json', read(session / 'attribution_scenarios.json'))
    csv_new(output / 'discovery_budget_runs.csv', d)
    csv_new(output / 'discovery_budget_summary.csv', summarize_crawls(d, ['scenario_id', 'strategy', 'effective_budget']))
    with (output / 'discovery_trace.jsonl').open('x') as f:
        for t in traces:
            f.write(json.dumps(t) + '\n')
    aucs = []
    for route, strategy, seed in sorted({(r['scenario_id'], r['strategy'], r['seed']) for r in d}):
        group = [r for r in d if (r['scenario_id'], r['strategy'], r['seed']) == (route, strategy, seed) and r['status'] == 'completed']
        common = [(r['effective_budget'], r['target_recall']) for r in group if r['effective_budget'] in [4, 8]]
        full = [(r['effective_budget'], r['target_recall']) for r in group]
        aucs.append({'scenario_id': route, 'strategy': strategy, 'seed': seed,
                     'common_range': '[4,8]', 'normalized_auc_common': normalized_auc(common) if len(common) == 2 else None,
                     'normalized_auc_route_range': normalized_auc(full),
                     'observed_range': [min(x for x, y in full), max(x for x, y in full)] if full else None})
    csv_new(output / 'discovery_efficiency_metrics.csv', aucs)
    for agent in ['behavior', 'validation']:
        csv_new(output / (agent + '_model_comparison.csv'), [r for r in model if r['agent'] == agent])
        with (output / (agent + '_model_predictions.jsonl')).open('x') as f:
            for row in predictions:
                if row['agent'] == agent:
                    f.write(json.dumps(row) + '\n')
    resources = []
    for j in jobs:
        if j['kind'] != 'model_benchmark':
            continue
        s = states.get(j['job_id'], {})
        if not s.get('attempt'):
            continue
        process = optional(ROOT / s['attempt'] / 'process_result.json') or {}
        evaluation = optional(ROOT / s['attempt'] / 'evaluation.json') or {}
        runtime = evaluation.get('model_metadata', evaluation.get('llm_runtime', {}))
        resources.append({'job_id': j['job_id'], 'agent': j['agent'], 'model': j.get('model') or 'deterministic',
                          'status': s.get('status'), 'elapsed_seconds': process.get('elapsed_seconds'),
                          'child_user_cpu_seconds': process.get('child_user_cpu_seconds'),
                          'child_system_cpu_seconds': process.get('child_system_cpu_seconds'),
                          'cumulative_children_peak_rss_bytes': process.get('cumulative_children_peak_rss_bytes'),
                          'memory_boundary': process.get('memory_boundary'),
                          'requests': runtime.get('attempted_calls', runtime.get('calls_attempted', 0)),
                          'token_usage': runtime.get('token_usage'),
                          'mean_request_latency_seconds': runtime.get('mean_latency_seconds'),
                          'artifact': str((ROOT / s['attempt'] / 'process_result.json').relative_to(ROOT))})
    csv_new(output / 'model_resource_usage.csv', resources)
    write_new(output / 'model_configuration_manifest.json', read(session / 'model_configuration_manifest.json'))
    for name in ['full_pipeline_runs', 'full_pipeline_success_levels', 'full_pipeline_agent_contributions', 'full_pipeline_costs']:
        csv_new(output / (name + '.csv'), pipelines)
    pipeline_summary = []
    for config in ['E0', 'E1', 'E2', 'E3']:
        group = [r for r in pipelines if r['configuration'] == config]
        measured = [r for r in group if r['level1'] is not None]
        pipeline_summary.append({'configuration': config, 'planned': len(group), 'measured': len(measured),
                                 'completed': sum(r['level1'] for r in measured) if measured else None,
                                 'strict_success': sum(r['strict_success'] for r in measured) if measured else None})
    csv_new(output / 'full_pipeline_summary.csv', pipeline_summary)
    run_events = events(session)
    csv_new(output / 'run_manifest.csv', [{'job_id': j['job_id'], 'phase': j['phase'], **states.get(j['job_id'], {'status': 'pending'})} for j in jobs])
    csv_new(output / 'attempt_history.csv', run_events)
    write_new(output / 'integrity.json', preservation())
    numerical = {'session': str(session.relative_to(ROOT)), 'jobs_planned': len(jobs),
                 'latest_status_counts': dict(Counter(s['status'] for s in states.values())),
                 'A': summarize_crawls(a, ['split', 'configuration']), 'B': summaries,
                 'C': model, 'D_measured_runs': sum(r['target_recall'] is not None for r in d),
                 'D_auc_by_strategy': [{'strategy': strategy, **repeated([r['normalized_auc_common'] for r in aucs if r['strategy'] == strategy])}
                                       for strategy in sorted({r['strategy'] for r in aucs})],
                 'E': pipeline_summary, 'integrity': preservation(),
                 'elapsed_recorded_attempt_seconds': sum(e.get('elapsed_seconds', 0) for e in run_events if e['status'] != 'running'),
                 'failed_attempts': [e for e in run_events if e['status'] in ['failed', 'timeout', 'interrupted', 'incomplete']]}
    write_new(output / 'numerical_results.json', numerical)
    write_new(output / 'derivation_provenance.json', {
        'raw_session_protocol_unchanged': True,
        'current_supplementary_hashes': {str(p.relative_to(ROOT)): __import__('hashlib').sha256(p.read_bytes()).hexdigest()
                                       for p in Path(__file__).parent.glob('*') if p.is_file()},
        'note': 'Supplementary derivation fixes after initial registration do not alter frozen source, benchmark bytes or saved runtime outputs. Failed derivations are preserved in separate output directories.'})
    from generate_figures import generate
    figures = generate(output)
    from reporting import write_report
    write_report(session, output, numerical, figures)
    print(output.relative_to(ROOT))
    return output


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--session', type=Path, required=True)
    p.add_argument('--output', type=Path)
    a = p.parse_args()
    aggregate(a.session, a.output)
