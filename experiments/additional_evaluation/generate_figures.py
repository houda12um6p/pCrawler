"""Publication-oriented vector PDFs and PNG previews from measured rows only."""
import argparse
import csv
import json
import os
from collections import defaultdict
from pathlib import Path

os.environ.setdefault('MPLCONFIGDIR', '/private/tmp/pcrawler-additional-matplotlib' if Path('/private/tmp').exists() else '/tmp/pcrawler-additional-matplotlib')
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

COLORS = ['#0072B2', '#E69F00', '#009E73', '#CC79A7', '#D55E00']


def load(path):
    with Path(path).open() as f:
        return list(csv.DictReader(f))


def number(value):
    return float(value) if value not in [None, '', 'None'] else None


def generate(directory):
    directory = Path(directory)
    captions = []
    plt.rcParams.update({'font.size': 9, 'axes.spines.top': False, 'axes.spines.right': False,
                         'pdf.fonttype': 42, 'figure.dpi': 150, 'savefig.bbox': 'tight'})

    def save(fig, name, caption):
        for ext in ['pdf', 'png']:
            path = directory / (name + '.' + ext)
            if path.exists():
                raise FileExistsError(path)
            fig.savefig(path, dpi=180)
        plt.close(fig)
        captions.append({'figure': name + '.pdf', 'caption': caption})

    def bars(rows, metric, name, ylabel, label, caption, bounded=True):
        measured = [r for r in rows if number(r.get(metric)) is not None]
        if not measured:
            return
        fig, ax = plt.subplots(figsize=(5, 3))
        xs = list(range(len(measured)))
        ax.bar(xs, [number(r[metric]) for r in measured], color=[COLORS[i % len(COLORS)] for i in xs], width=.65)
        for x, r in zip(xs, measured):
            ax.annotate(f'{number(r[metric]):.3g}', (x, number(r[metric])), xytext=(0, 3),
                        textcoords='offset points', ha='center', fontsize=8)
        ax.set_xticks(xs, [label(r) for r in measured], rotation=20, ha='right')
        ax.set_ylabel(ylabel)
        if bounded:
            ax.set_ylim(0, 1.05)
        else:
            ax.set_ylim(bottom=0)
        ax.grid(axis='y', alpha=.2)
        fig.tight_layout()
        save(fig, name, caption)

    behavior = load(directory / 'behavior_model_comparison.csv')
    validation = load(directory / 'validation_model_comparison.csv')
    label = lambda r: r['model'] + '\n' + r['view'].replace('_qwen', '').replace('_baseline', '') + ' (n=' + r['cases'] + ')'
    bars(behavior, 'accuracy', 'behavior_accuracy_by_model', 'Accuracy', label,
         'Supplementary Agent 2 evaluation on the frozen v1.3 held-out cohort (24 authored cases, eight per class). '
         'Bars include only actually evaluated views; repetitions remain separate. The deterministic baseline correctly abstains on 8/24 cases (0.3333). '
         'No stronger-model comparison is implied when only the baseline is available; this is not real-site accuracy.')
    if behavior:
        rows = []
        for r in behavior:
            rows.extend([dict(r, measure='Accuracy', value=r['accuracy']), dict(r, measure='Substantive coverage', value=r['coverage'])])
        bars(rows, 'value', 'behavior_coverage_vs_accuracy', 'Score', lambda r: r['view'] + '\n' + r['measure'],
             'Accuracy and all-case substantive coverage on the same 24 authored held-out cases. '
             'The baseline has accuracy 8/24 and coverage 0/24. Its selective accuracy is undefined and is deliberately omitted. '
             'Coverage and accuracy measure different properties; no substantive correctness claim follows from zero coverage.')
        perclass = []
        for r in behavior:
            for cls, v in json.loads(r['per_class']).items():
                perclass.append(dict(model=r['model'], cls=cls, recall=v['recall']))
        bars(perclass, 'recall', 'behavior_per_class_results', 'Recall', lambda r: r['model'] + '\n' + r['cls'].replace('potentially_fingerprinting_related', 'potential FP').replace('insufficient_evidence', 'insufficient').replace('likely_benign', 'benign'),
             'Per-class recall on eight cases per class in the frozen v1.3 held-out benchmark. '
             'The deterministic baseline recalls all insufficient-evidence cases and neither substantive class (1, 0, 0 respectively). '
             'This authored abstaining baseline establishes a comparison point, not useful substantive analysis.')
    bars(validation, 'accuracy', 'validation_accuracy_by_model', 'Planning decision accuracy', label,
         'Agent 3 planning on 16 frozen held-out authored cases with equal modeled budget four. '
         'The fixed policy and deterministic planner each match 16/16 expected decisions. No browser validation was performed by this benchmark; '
         'baseline correctness is not an accepted model contribution.')
    rejection = []
    for r in behavior:
        if r.get('execution_metadata') not in [None, '']:
            m = json.loads(r['execution_metadata'])
            if r['view'] == 'guarded_qwen':
                for key in ['contract_valid', 'guard_accepted', 'fallback_count']:
                    rejection.append(dict(label=r['model'] + '\n' + key, value=m[key] / int(r['cases'])))
    bars(rejection, 'value', 'behavior_rejection_breakdown', 'Fraction of requests', lambda r: r['label'],
         'Contract validity, accepted outputs and fallback on actual Agent 2 request cohorts; raw and guarded views share requests. '
         'Acceptance checks structure and evidence sufficiency, not independent semantic truth.')
    planning_acceptance = []
    for r in validation:
        if r['view'] == 'guarded_qwen':
            for key in ['accepted_proposals', 'fallback_count']:
                if number(r.get(key)) is not None:
                    planning_acceptance.append(dict(label=r['model'] + '\n' + key, value=number(r[key]) / int(r['cases'])))
    bars(planning_acceptance, 'value', 'validation_accepted_vs_fallback', 'Fraction of cases', lambda r: r['label'],
         'Accepted Agent 3 proposals and deterministic fallbacks on real held-out planning requests. '
         'Correct fallback decisions are not counted as accepted model plans; the benchmark does not execute browser validation.')
    resources = load(directory / 'model_resource_usage.csv')
    bars(resources, 'mean_request_latency_seconds', 'model_latency_comparison', 'Mean request latency (s)',
         lambda r: r['model'] + '\n' + r['agent'],
         'Observed mean request latency for actual local inference cohorts; repetitions are shown separately. '
         'Missing latency is omitted; endpoint overhead is included, and no latency is imputed for deterministic baselines.', False)
    a = load(directory / 'interaction_depth_summary.csv')
    held = [r for r in a if r['split'] == 'held_out']
    bars(held, 'completed_target_recall', 'interaction_depth_discovery', 'Target discovery recall', lambda r: r['configuration'],
         'Held-out exact API/path/context recall under homepage-only, depth-one and frozen-depth BFS. '
         'Only completed observations are plotted; counts and failures are in the source table. '
         'The seven routes contain 14 deliberately interaction-dependent targets and do not estimate real-world prevalence.')
    by_route = load(directory / 'interaction_depth_by_route.csv')
    bars([r for r in by_route if r['split'] == 'held_out'], 'completed_target_recall', 'interaction_depth_by_route', 'Target discovery recall',
         lambda r: r['scenario_id'].removeprefix('held_') + '\n' + r['configuration'],
         'Per-route canonical target recall for completed BFS depth conditions on the seven frozen held-out routes. '
         'Exact path discrepancies receive no extra credit. Routes are constructed fixtures, not independent websites.')
    contexts = []
    for r in load(directory / 'interaction_depth_runs.csv'):
        if r['status'] == 'completed':
            for key in ['initial_load_observations', 'interaction_associated_observations', 'navigation_load_observations']:
                if number(r.get(key)) is not None:
                    contexts.append({'label': r['configuration'] + '\n' + key.replace('_observations', ''), 'value': r[key]})
    bars(contexts, 'value', 'interaction_depth_contexts', 'Observed API invocations', lambda r: r['label'],
         'API invocation counts by initial-load, final-action and navigation-load windows in completed depth runs. '
         'Invocations are observations, not matched targets or fingerprinting detections. Repeated path replays can incur additional raw calls.', False)
    b = load(directory / 'attribution_summary.csv')
    precision_recall = []
    for r in b:
        if number(r.get('conclusive')) and number(r['conclusive']) > 0:
            for key in ['precision', 'recall']:
                precision_recall.append({'label': r['method'] + '\n' + key, 'value': r[key]})
    bars(precision_recall, 'value', 'attribution_precision_recall', 'Score', lambda r: r['label'],
         'Precision and recall conditional on conclusive final-action decisions in the registered local attribution cases. '
         'The companion coverage figure and source table retain unresolved and unsupported cases. '
         'Initial/navigation loads are excluded from the binary denominator; this is API attribution, not purpose detection.')
    for metric, name, ylabel in [('false_positive_rate', 'attribution_false_positives', 'False-positive rate'),
                                  ('coverage', 'attribution_coverage', 'Conclusive decision coverage')]:
        bars([r for r in b if number(r.get('conclusive')) and number(r['conclusive']) > 0], metric, name, ylabel, lambda r: r['method'],
             'Final-action attribution comparison on registered authored local paths using the same observations. '
             'Conclusive binary cases only for precision and false-positive rate; coverage includes unresolved cases. '
             'Initial and navigation loads lie outside the binary task. Timing and replay asymmetries limit causal interpretation.')
    attribution_cost = load(directory / 'attribution_runs.csv')
    bars(attribution_cost, 'elapsed_seconds', 'attribution_cost', 'Measured elapsed time (s)',
         lambda r: r['scenario_id'] + '\n' + r['method'],
         'Observed acquisition time for B0/B1 and acquisition plus replay for B2 on registered paths. '
         'Raw observations are shared; costs are method-specific accounting, not additional independent acquisitions. '
         'Diagnostic negative-path replays are retained and identified in the source table.', False)
    d = load(directory / 'discovery_budget_runs.csv')
    for cost, name, xlabel in [('expansions', 'discovery_vs_expansions', 'Expansions completed'),
                               ('actual_browser_actions', 'discovery_vs_browser_actions', 'Completed browser clicks'),
                               ('elapsed_seconds', 'discovery_vs_elapsed_time', 'Wrapper elapsed time (s)')]:
        measured = [r for r in d if r['status'] == 'completed' and number(r.get(cost)) is not None and number(r.get('target_recall')) is not None]
        if not measured:
            continue
        groups = defaultdict(list)
        for r in measured:
            groups[r['strategy']].append(r)
        fig, ax = plt.subplots(figsize=(5, 3))
        for i, (strategy, rows) in enumerate(groups.items()):
            ax.scatter([number(r[cost]) for r in rows], [number(r['target_recall']) for r in rows], label=strategy, color=COLORS[i % len(COLORS)], marker=['o', '^', 's', 'D', 'x'][i % 5], alpha=.65)
        ax.set(xlabel=xlabel, ylabel='Per-route target recall', ylim=(0, 1.05), xlim=(0, None))
        ax.legend()
        fig.tight_layout()
        save(fig, name, 'Individual completed route/seed/budget outcomes on the frozen held-out fixtures. '
             'Route-specific caps are retained; equal expansions do not imply equal clicks or elapsed work. '
             'Points across heterogeneous routes are descriptive; paired route/seed comparisons are required for strategy claims.')
    pipeline = load(directory / 'full_pipeline_runs.csv')
    efficiency = load(directory / 'discovery_efficiency_metrics.csv')
    bars(efficiency, 'normalized_auc_common', 'discovery_auc', 'Normalized discovery AUC [4,8]',
         lambda r: r['strategy'] + '\n' + r['scenario_id'],
         'Trapezoid integral of canonical recall over common expansion caps [4,8], divided by four. '
         'Only paired, measured endpoints contribute; heterogeneous wider route ranges are reported separately. '
         'Each seed is an individual point of replication on constructed fixtures.')
    bars(d, 'time_to_first_matched_target', 'time_to_first_discovery', 'Time to first matched target (s)',
         lambda r: r['strategy'] + '\n' + r['scenario_id'],
         'First exact ground-truth target observation in each measured crawl. Unsuccessful runs are censored as not reached within budget in the source table and omitted from latency bars. '
         'These conditional times cannot establish overall speed without reporting censored counts.', False)
    bars(pipeline, 'elapsed_seconds', 'full_pipeline_runtime', 'Pipeline elapsed time (s)',
         lambda r: r['configuration'] + '\n' + r['scenario_id'],
         'Measured pipeline elapsed times under identical pre-registered route caps. '
         'All attempted configurations and failures remain in the tables. Completion alone does not imply all three agents contributed.', False)
    for key, name, ylabel in [('level1', 'full_pipeline_completion', 'Completed investigation'),
                              ('reproduced_action_associations', 'full_pipeline_validated_findings', 'Reproduced action associations')]:
        # Boolean CSV values are converted explicitly rather than coerced as missing zeros.
        rows = [dict(r, **{key: {'True': 1, 'False': 0}.get(r.get(key), r.get(key))}) for r in pipeline]
        bars(rows, key, name, ylabel, lambda r: r['configuration'] + '\n' + r['scenario_id'],
             'Actual pipeline completion or validated finding count under registered equal route caps. '
             'Missing runs remain unmeasured; reproduced associations establish no fingerprinting intent.', key == 'level1')
    contributions = []
    for r in pipeline:
        for key in ['exploration_accepted_in_final_investigation', 'behavior_accepted', 'planning_accepted']:
            if number(r.get(key)) is not None:
                contributions.append({'label': r['configuration'] + '\n' + key.replace('_accepted', ''), 'value': r[key]})
    bars(contributions, 'value', 'full_pipeline_agent_acceptance', 'Accepted model decisions', lambda r: r['label'],
         'Actual accepted non-fallback contributions by agent within completed investigations. '
         'Discarded exploration attempts are not accepted final-chain contributions; strict success additionally requires the same finding chain.', False)
    with (directory / 'figure_captions.json').open('x') as f:
        json.dump(captions, f, indent=2)
    return captions


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--directory', required=True)
    a = p.parse_args()
    generate(a.directory)
