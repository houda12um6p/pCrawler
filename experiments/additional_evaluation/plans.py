"""Plans use crawl-facing manifests only; attribution labels never become runtime inputs."""
from common import ROOT, read, py
from metrics import capped_budgets


def scenarios():
    m = read(ROOT / 'data/benchmarks/pcrawler_research/manifest.json')
    return [dict(s, split=split) for split in ['development', 'held_out'] for s in m[split]]


def plan(protocol):
    jobs = []
    seeds = protocol['seeds']
    models = protocol['models']
    model_configs = [('original', models[0] if models else None),
                     ('stronger', models[1] if len(models) > 1 else None)]
    for s in scenarios():
        for config, depth in [('A0', 0), ('A1', 1), ('A2', s['max_depth'])]:
            for seed in seeds:
                jobs.append(dict(phase='A', kind='crawl', configuration=config, scenario=s,
                                 strategy='bfs', seed=seed, depth=depth, budget=s['max_expansions']))
    # scenario definitions include evaluator labels, but the command builder passes route/path/API only.
    for s in read(ROOT / 'experiments/additional_evaluation/attribution_scenarios.json')['scenarios']:
        jobs.append(dict(phase='B', kind='attribution', scenario=s, seed=42))
    for agent in ['behavior', 'validation']:
        jobs.append(dict(phase='C', kind='model_benchmark', agent=agent, model=None, repetition=0))
        for role, model in model_configs:
            for rep in range(protocol['C']['repetitions']):
                jobs.append(dict(phase='C', kind='model_benchmark', agent=agent, model=model,
                                 model_role=role, needs_model=True, repetition=rep))
    for s in scenarios():
        if s['split'] != 'held_out':
            continue
        for strategy in protocol['D']['strategies']:
            for seed in protocol['budget_seeds']:
                for budget in capped_budgets(protocol['requested_budgets'], s['max_expansions']):
                    jobs.append(dict(phase='D', kind='crawl', configuration=strategy, scenario=s,
                                     strategy=strategy, seed=seed, depth=s['max_depth'], budget=budget))
        if s['scenario_id'] in protocol['D']['llm_routes']:
            for role, model in model_configs[1:2]:
                for seed in protocol['D']['llm_seeds']:
                    for budget in capped_budgets(protocol['D']['llm_budgets'], s['max_expansions']):
                        jobs.append(dict(phase='D_llm', kind='crawl', configuration='agent', scenario=s,
                                         strategy='agent', seed=seed, depth=s['max_depth'], budget=budget,
                                         model=model, model_role=role, needs_model=True))
    for s in scenarios():
        if s['scenario_id'] not in protocol['E']['routes']:
            continue
        configs = [('E0', None), ('E1', model_configs[0][1]),
                   ('E2', model_configs[1][1]), ('E3', model_configs[1][1])]
        for config, model in configs:
            for seed in seeds:
                jobs.append(dict(phase='E', kind='pipeline', scenario=s, configuration=config, model=model,
                                 needs_model=config != 'E0', seed=seed))
    for i, job in enumerate(jobs):
        job['job_id'] = f'{i:04d}_{job["phase"]}_{job["kind"]}'
    return jobs


def crawl_command(job, output):
    s = job['scenario']
    return py('experiments/additional_evaluation/crawl_adapter.py', '--url', 'http://127.0.0.1:8000' + s['route'],
              '--output', output, '--strategy', job['strategy'], '--seed', job['seed'],
              '--max-depth', job['depth'], '--max-states', s['max_states'],
              '--max-expansions', job['budget'], '--navigation-wait', 'domcontentloaded')


def pipeline_command(job, output, protocol):
    s, e = job['scenario'], protocol['E']
    config = job['configuration']
    command = py('scripts/run_pcrawler_pipeline.py', '--target-url', 'http://127.0.0.1:8000' + s['route'],
                 '--output-dir', output, '--strategy', 'agent' if config in ['E1', 'E2'] else 'bfs',
                 '--max-depth', s['max_depth'], '--max-states', s['max_states'],
                 '--max-expansions', s['max_expansions'], '--seed', job['seed'],
                 '--max-findings', e['max_findings'], '--max-validations', e['max_validations'],
                 '--max-browser-actions', e['max_browser_actions'], '--max-llm-calls', e['max_llm_calls'],
                 '--wall-clock-seconds', e['wall_clock_seconds'], '--execute-validation')
    if config in ['E1', 'E2', 'E3']:
        command.append('--behavior-analysis-qwen')
    if config in ['E1', 'E2']:
        command.append('--validation-planning-qwen')
    return command
