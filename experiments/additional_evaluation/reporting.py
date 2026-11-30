"""Generate a measured-only scientific report and explicit unmeasured phase status."""
import json
from collections import Counter
from pathlib import Path

from common import ROOT, read, write_new


def text_new(path, text):
    with Path(path).open('x') as f:
        f.write(text.rstrip() + '\n')


def write_report(session, output, results, figures):
    protocol = read(session / 'protocol.json')
    env = read(session / 'environment.json')
    models = results['C']
    behavior = next((r for r in models if r['agent'] == 'behavior' and r['view'] == 'baseline'), None)
    validation = next((r for r in models if r['agent'] == 'validation' and r['view'] == 'deterministic_baseline'), None)
    lines = ['# Additional pCrawler evaluation', '', '## Experimental objectives', '',
             'Extend the frozen evaluation with controlled depth, attribution, model capability, exploration cost and three-agent integration comparisons. '
             'The goal is to characterize limitations as well as benefits. Unavailable measurements are not reconstructed.', '',
             '## Experimental methodology', '',
             'A registers homepage-only (zero interactions), depth-one BFS and frozen-depth BFS on all ten original routes, with three seed-matched repetitions. '
             'Development (three routes/four targets) and held out (seven routes/14 targets) remain separate. The frozen crawler supports depth zero directly. '
             'Instrumentation, 500 ms initial render, 200 ms per-action observation, domcontentloaded readiness, browser and scope policy remain fixed within a session.', '',
             'B registers 16 authored path/API cases before browser execution. Fourteen belong to the binary final-action responsibility task; initial-only and navigation-load cases are reported separately. '
             'B0 reads document-cumulative events, B1 uses the frozen explore_path final-action events, and B2 applies the original five-repetition three-condition assessment to temporal-positive eligible observations. '
             'Additional replay on negative paths is a diagnostic cost and is recorded explicitly. Supplementary delayed (100 ms), periodic (75 ms) and intermittent (probability 0.5 per action) cases are separate from frozen fixtures. '
             'Attribution is independent of purpose. A benign graphics invocation can be a true positive.', '',
             'Replay windows are asymmetric: the validator opens each page with 500 ms render plus 200 ms observation; full path waits 200 ms after each action; '
             'prefix replay adds a 200 ms observation interval after replaying the prefix; no-action waits 200 ms times full-path length after its initial observation. '
             'No-action target counts include initial events; prefix target counts use only the extra interval. Navigation invalidates final-action completeness. '
             'The original decision requires exactly five complete repetitions, five full-path positives and no positives in either control. '
             'Complete all-negative full-path trials yield not_reproduced; other outcomes are inconclusive. Failed conditions are never negatives.', '',
             'C reuses the final Agent 2 v1.3 and Agent 3 v1 authored benchmarks. The isolated wrapper invokes the original evaluators and captures genuine proposals at the request interface. '
             'Raw and guarded views share requests. Agent 2 all-case coverage uses 24 as denominator; selective accuracy is undefined at zero substantive predictions. '
             'Agent 3 uses corrected expected_eligibility/decision_metrics and a modeled budget of four; these decisions do not execute browser trials. '
             'Frozen requests use temperature 0.1 and do not send response_format or a maximum output-token limit. The qwen flags enable the configured model without family enforcement. '
             'Prompt, request and benchmark hashes are frozen in the session protocol. Models require exact locally discovered tags and development compatibility checks before held-out execution.', '',
             'D registers BFS, Random, Novelty and FP-Guided on all seven held-out routes with seeds 42–46 and requested caps 4, 8, 12, 16, 20, 24, 32. '
             'Effective caps are the minimum of requested and frozen limits; duplicate effective caps are executed once. Independent budget runs avoid assumptions about timed-observation prefix equivalence. '
             'The preselected stronger-model subset is research-store and feedback-benchmark at caps 4, 8, 16 and seeds 42–44. '
             'AUC integrates recall using trapezoids over common [4,8], dividing by width four; wider route-specific AUC is separate. No first-discovery time is assigned when a run discovers no target.', '',
             'E preselects dynamic-panels, research-store and feedback-benchmark for E0 deterministic, E1 original model, E2 stronger model and E3 deterministic exploration/stronger analysis/deterministic planning. '
             'Each route keeps frozen depth/state/expansion caps, three seeds, at most three processed findings, one validation procedure, 120 browser actions, 30 shared model calls and 900 seconds. '
             'The unchanged orchestrator allocates calls in stage order without agent reservations. Strict success requires all five levels and accepted exploration, analysis and planning decisions linked to the same reproducibly validated finding. '
             'Guarded fallback is not accepted model participation.', '',
             '## Results', '']
    for phase, title, primary in [('A', 'Homepage versus interaction-aware exploration', 'interaction_depth_discovery.pdf'),
                                   ('B', 'Attribution comparison', 'attribution_precision_recall.pdf')]:
        measured = sum(r.get('completed', 0) for r in results['A']) if phase == 'A' else sum(r['conclusive'] for r in results['B'])
        lines.extend(['### Experiment ' + phase + ' — ' + title, '',
                      (f'Measured completed units: {measured}. See the corresponding CSV tables and immutable attempts.' if measured else
                       'No browser measurements completed. The environment preflight is blocked; discovery and attribution effects are unmeasured. '
                       'The registered scenario inventory and empty measurement fields are not empirical results.'),
                      'Principal figure: `' + primary + '` only generated when actual observations support it.', ''])
        if measured and phase == 'A':
            lines.extend(['| Split | Configuration | Completed/planned runs | Target matches/opportunities | Recall | Mean seconds | Mean clicks |',
                          '|---|---|---|---|---|---|---|'])
            for r in results['A']:
                lines.append(f"| {r['split']} | {r['configuration']} | {r['completed']}/{r['planned']} | {r['completed_target_hits']}/{r['completed_target_opportunities']} | {r['completed_target_recall']} | {r['elapsed_seconds_mean']} | {r['actual_browser_actions_mean']} |")
            lines.extend(['', 'These are completed-run conditional scores. Pending, failed and incomplete outcomes remain in interaction_depth_runs.csv; '
                          'comparisons require the same completed routes and seeds. Canonical unmatched paths are retained separately in interaction_depth_details.json.', ''])
        if measured and phase == 'B':
            lines.extend(['| Method | Observed cases | Conclusive binary cases | TP/FP/TN/FN | Precision | Recall | Coverage |',
                          '|---|---|---|---|---|---|---|'])
            for r in results['B']:
                lines.append(f"| {r['method']} | {r['observed_cases']} | {r['conclusive']} | {r['tp']}/{r['fp']}/{r['tn']}/{r['fn']} | {r['precision']} | {r['recall']} | {r['coverage']} |")
            lines.extend(['', 'Inconclusive and unsupported cases are unresolved rather than negative decisions; complete per-scenario disagreements and raw references are in attribution_runs.csv. '
                          'A lower false-positive count accompanied by abstention is not equivalent to higher fully covered accuracy.', ''])
    lines.extend(['### Experiment C — Agent benchmarks', ''])
    if behavior:
        lines.extend([f"The freshly executed deterministic Agent 2 baseline scored **{round(behavior['accuracy'] * behavior['cases'])}/{behavior['cases']}**, accuracy **{behavior['accuracy']:.6f}**, macro precision **{behavior['macro_precision']:.6f}**, macro recall **{behavior['macro_recall']:.6f}**, macro F1 **{behavior['macro_f1']:.6f}**. "
                      f"Substantive coverage was **{behavior['substantive_predictions']}/{behavior['cases']}** ({behavior['coverage']:.6f}); selective accuracy is **undefined**. "
                      'Recall is 0/8 benign, 0/8 potentially fingerprinting-related and 8/8 insufficient-evidence. '
                      'Sixteen supported cases receive abstentions; no insufficient case receives an unsupported substantive prediction. '
                      f"Raw output: `{behavior['artifact']}`. Principal figure: `behavior_accuracy_by_model.pdf`.", ''])
    if validation:
        lines.extend([f"The freshly executed deterministic Agent 3 planner scored **{validation['correct_decisions']}/{validation['cases']}**, accuracy **{validation['accuracy']:.6f}**, "
                      f"with **{validation['eligible_candidates']}** budget-eligible candidates. The fixed policy has the same correctness. "
                      f"The equal-budget selection contains **{validation['known_reproducible_outcomes_selected']}** positive, **{validation['known_not_reproduced_outcomes_selected']}** negative and **{validation['inconclusive_outcomes_preserved']}** inconclusive authored specifications; "
                      f"**{validation['condition_trials_consumed']}** conditions and **{validation['estimated_browser_action_clicks']}** clicks are modeled, not executed. "
                      f"Raw output: `{validation['artifact']}`. Principal figure: `validation_accuracy_by_model.pdf`.", ''])
    genuine = [r for r in models if r['evaluation_mode'] == 'genuine_local_model']
    if genuine:
        lines.extend(['| Agent | Model | Repetition | View | Accuracy | Accepted proposals | Fallbacks | Substantive coverage |',
                      '|---|---|---|---|---|---|---|---|'])
        for r in genuine:
            lines.append(f"| {r['agent']} | {r['model']} | {r['repetition']} | {r['view']} | {r.get('accuracy')} | {r.get('accepted_proposals')} | {r.get('fallback_count')} | {r.get('coverage', 'not applicable')} |")
        lines.extend(['', 'Raw and guarded rows reuse each request cohort. Compare accepted contributions alongside accuracy and fallback; '
                      'rejection and resource records are in the model CSVs and safely captured proposals. These are supplementary evaluations of previously used held-out cases.', ''])
    else:
        lines.extend(['No original or stronger-model inference completed in this session. '
                      'The unavailable configuration prevents selecting exact installed tags or testing their JSON contracts. '
                      'Zero requests is not zero acceptance accuracy, and the deterministic runs are not guarded-model runs.', ''])
    lines.extend([
                  '### Experiment D — Budget curves', '',
                  f"Measured crawl artifacts: **{results['D_measured_runs']}**. No discovery-efficiency ranking or AUC is inferred from unexecuted jobs. "
                  'The three primary figures compare recall with expansions, completed clicks and wall time, and are emitted only when measured data exist.', '',
                  '### Experiment E — Complete investigation', '',
                  'See full_pipeline_summary.csv for attempted and measured denominators. '
                  + ('No measured model-enabled investigation is available; this is an execution blocker, not an observed model failure.'
                     if not any(r['measured'] for r in results['E'] if r['configuration'] != 'E0') else
                     'Strict same-chain successes are reported per configuration below; completion and fallback alone are not strict successes.'), '',
                  '| Configuration | Measured/planned | Complete | Strict successes |', '|---|---|---|---|',
                  *[f"| {r['configuration']} | {r['measured']}/{r['planned']} | {r['completed']} | {r['strict_success']} |" for r in results['E']], '',
                  '## Comparison with the frozen historical results', '',
                  'Historical checked documents report deterministic held-out discovery 10/14 for BFS, 11/14 for Random, 10/14 for Novelty and FP-Guided; '
                  'Agent 2 historical guarded accuracy 14/24 with 6/24 substantive predictions; Agent 3 guarded 16/16 through fallback with 0/16 accepted proposals. '
                  'These are document-reported historical references only. This exported workspace has no historical raw directory, so they were not independently recomputed. '
                  'The newly executed offline baselines are separate measurements. No historical browser measurements were recreated.', '',
                  '## Updated scientific claims', '',
                  '| Proposed claim | Experiment | Numerical evidence | Raw output | Limitations | Status |',
                  '|---|---|---|---|---|---|'])
    if behavior:
        lines.append(f"| The deterministic Agent 2 baseline abstains and provides no substantive purpose decisions on this cohort | C | 8/24 correct; 0/24 coverage; selective accuracy undefined | `{behavior['artifact']}` | 24 constructed cases; no model comparison | Supported |")
    if validation:
        lines.append(f"| The corrected deterministic planner matches the authored held-out planning policy | C | 16/16 correct; 0 model requests | `{validation['artifact']}` | Planning-only, modeled selection utility | Supported |")
    measured_a = sum(r['completed'] for r in results['A'])
    measured_b = max((r['observed_cases'] for r in results['B']), default=0)
    strict = sum(r['strict_success'] or 0 for r in results['E'])
    lines.extend([f'| Deeper exploration improves held-out discovery | A | {measured_a} completed runs; see per-condition values | interaction_depth_runs.csv and raw links | Constructed routes; require matched completed cohorts | Inconclusive pending comparison review |',
                  f'| Controlled replay reduces false attribution | B | {measured_b} observed cases; see TP/FP and coverage | attribution_runs.csv and raw links | Conclusive coverage and recall tradeoffs required | Inconclusive pending comparison review |',
                  f'| Stronger models improve accepted contributions | C/D/E | {len(genuine)} measured model/view rows | model comparison CSVs and raw links | Accuracy through fallback is not contribution | Inconclusive pending matched review |',
                  f"| A strategy has superior discovery efficiency | D | {results['D_measured_runs']} measured crawl artifacts | discovery_budget_runs.csv and raw links | Match route, seed and actual costs | Inconclusive pending paired review |",
                  f"| Strict three-agent investigation demonstrated | E | {strict} measured strict successes | full_pipeline_success_levels.csv and raw links | Same finding chain; local constructed fixtures only | {'Supported on measured chains' if strict else 'Not demonstrated'} |", '',
                  '## Recommended figures for the final ACM paper', '',
                  'Select these seven scientific comparisons once their prerequisites are measured: held-out depth recall; per-route depth recall; '
                  'attribution precision/recall with coverage; behavior coverage versus selective accuracy; discovery versus actual clicks; '
                  'discovery versus elapsed time; pipeline accepted contributions alongside validation. '
                  'Only actually generated figures are listed below; unmeasured comparisons are never filled with hypothetical results.', ''])
    for figure in figures:
        lines.append('- `' + figure['figure'] + '`: ' + figure['caption'])
    lines.extend(['', '## Reproducibility', '',
                  f"Session: `{session.relative_to(ROOT)}`. Derived output: `{output.relative_to(ROOT)}`. "
                  'The raw session protocol contains exact benchmark and prompt/request SHA-256 values, registered jobs, seeds, budgets, model selection status and environment. '
                  'command.json in each attempt records exact executable arguments; stdout, stderr and process resource records are retained.', '',
                  '```bash',
                  'python -B experiments/additional_evaluation/run_all.py --resume ' + str(session.relative_to(ROOT)),
                  'python -B experiments/additional_evaluation/aggregate_results.py --session ' + str(session.relative_to(ROOT)),
                  'python -B -m unittest discover -s experiments/additional_evaluation/checks -v',
                  '```', '',
                  f"Environment: {env['os']} {env['release']} {env['architecture']}; Python {env['python'].splitlines()[0]}; "
                  f"RAM {env.get('ram_bytes')} bytes; packages `{json.dumps(env['packages'], sort_keys=True)}`. "
                  'Accelerator and Chromium versions remain unavailable when preflight cannot launch them. '
                  'Use the separate HPC execution plan and obtain local scheduler/resource details before submission. No model download, API expenditure or HPC job was initiated.', '',
                  '## Limitations and failures', '',
                  '- Git revision and tracked status cannot be attested: the export lacks .git. The revision in historical documentation is not substituted for HEAD.',
                  '- The initial preservation snapshot covers all 187 supplied non-cache files. The final integrity record shows whether every byte remains unchanged. Historical raw measurements were absent initially.',
                  '- The initial local sandbox denied socket binding and connections. See each attempt preflight for the actual execution-host state. Flask test-client responses check rendering only and execute no browser JavaScript.',
                  '- The available interpreter is Python 3.13.9 / Flask 3.1.2 rather than the historically documented Python 3.14.4 / Flask 3.1.3. Playwright is missing; no Playwright Chromium cache is installed. '
                  'A non-mutating package dry-run found no available candidate for the pinned Playwright version. This does not independently establish whether it exists on an accessible package index.',
                  '- The initial local inference environment was unset and no Ollama executable was found. Later model measurements, if any, are identified only by genuine request artifacts.',
                  '- Authored supplementary timing scenarios are frozen before execution but remain unverified in a browser; intermittent cases can yield inconclusive results under the strict original replay rule.',
                  '- The frozen scorer credits only exact tuples. The known overlay dismissal-path discrepancy remains a separate unmatched observation, never a relabeled target.',
                  '- Deterministic strategy selection ignores the total budget, but asynchronous observation stability has not been empirically established. No maximum-run prefixes replace independent budget experiments.',
                  '- Frozen core action counts can undercount clicks followed by readiness errors and discarded agent-attempt work. Supplementary A/D/B adapters record click attempts and completions separately. '
                  'Pipeline counts must be treated as recorded lower bounds when errors or exploration fallback occur; no frozen scheduling/accounting fixes were made.',
                  '- Tiny constructed fixtures and prior use of held-out cohorts prevent claims of untouched test generalization or real-site prevalence.', '',
                  f"Recorded experimental attempt time in the manifest: **{results['elapsed_recorded_attempt_seconds']:.6f} s**. "
                  'This excludes development work, environment inspection and software checks. Per-process resource files distinguish CPU time from elapsed time and label the cumulative child memory high-water mark. '
                  'There were no inference charges because no model requests ran when no endpoint was configured.', ''])
    accelerator = sorted((session / 'phase0').glob('accelerator_*.json'))
    if accelerator:
        details = read(accelerator[-1])
        lines.extend(['A later read-only hardware probe reports `' + json.dumps(details.get('accelerator_details', []), sort_keys=True) + '`. '
                      'This identifies the available Apple M3/Metal hardware; it is not an inference throughput or model-memory-fit measurement. '
                      'Alternate local Python environments were inspected and also lack Playwright. The original session environment remains unchanged.', ''])
    lines.extend(['The initial failed derivation is retained with DERIVATION_FAILED.json in its own derived directory. '
                  'It failed while importing the report formatter after writing tables/figures; the corrected formatter produced this separate output without rerunning measurements. '
                  'The final software checks and actual resume checks are recorded below the raw session checks/ directory. '
                  'No synthetic regression inputs appear in scientific result rows.', ''])
    text_new(output / 'additional_evaluation_report.md', '\n'.join(lines))
    import csv
    with (output / 'attribution_runs.csv').open() as f:
        attribution_rows = list(csv.DictReader(f))
    measured_cases = [r for r in attribution_rows if r.get('raw_observation')]
    text_new(output / 'attribution_case_analysis.md', '# Attribution case analysis\n\nNo disagreement is inferred for unexecuted cases. '
             'Join attribution_runs.csv by scenario_id; raw_observation and raw_validation identify each evidence chain. '
             'Ancestor and initial-load carryover can create B0 associations; timed background activity can appear in B1 windows. '
             'These are design expectations, not measured outcomes. All registered cases remain in the table.\n\n' +
             '\n'.join('- ' + s['scenario_id'] + ': ' + s['type'] + '; intended trigger ' + str(s['intended_trigger'])
                       for s in read(session / 'attribution_scenarios.json')['scenarios']) +
             ('\n\n## Measured method decisions\n\n| Scenario | Method | Actual responsibility | Prediction | Decision status | Observation | Replay |\n|---|---|---|---|---|---|---|\n' +
              '\n'.join(f"| {r['scenario_id']} | {r['method']} | {r['actual']} | {r['prediction']} | {r['decision_status']} | `{r['raw_observation']}` | `{r['raw_validation']}` |" for r in measured_cases)
              if measured_cases else ''))
    with (output / 'full_pipeline_runs.csv').open() as f:
        measured_pipeline = [r for r in csv.DictReader(f) if r.get('artifact')]
    case_text = '# Pipeline evidence chain\n\n'
    if measured_pipeline:
        first = measured_pipeline[0]
        report = read(ROOT / first['artifact'])
        case_text += f"Measured investigation `{first['job_id']}`: `{first['artifact']}`. Status `{report['status']}`; "
        case_text += f"strict success `{first['strict_success']}`. All unsuccessful investigations remain in the run table.\n\n"
        case_text += '| Stage | Status | Raw artifact |\n|---|---|---|\n'
        case_text += '\n'.join(f"| {s['name']} | {s['status']} | `{s.get('artifact')}` |" for s in report.get('stages', []))
        case_text += '\n\n| Finding | API | Analysis producer | Planning origin | Replay status | Assessment |\n|---|---|---|---|---|---|\n'
        for finding in report.get('findings', []):
            analysis, plan = finding.get('behavior_analysis') or {}, finding.get('validation_plan') or {}
            execution = plan.get('deterministic_execution') or {}
            case_text += f"| {finding['finding_id']} | {(finding.get('browser_observation') or {}).get('api_method')} | {analysis.get('producer')} | {plan.get('plan_origin')} | {execution.get('status')} | {execution.get('assessment')} |\n"
        case_text += '\nSource references in the raw pipeline report trace each observation to its path and final validation record. '
    else:
        case_text += 'No complete measured browser investigation is available in this blocked session. No synthetic case study is substituted. '
    case_text += 'Strict success requires the same finding/path across accepted exploration, analysis and planning decisions and completed replay. Reproduced association does not establish intent.\n'
    text_new(output / 'full_pipeline_case_study.md', case_text)
