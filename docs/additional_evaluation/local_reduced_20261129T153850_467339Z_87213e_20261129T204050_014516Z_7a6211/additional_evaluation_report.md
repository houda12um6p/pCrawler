# Additional pCrawler evaluation — reduced local M3 protocol

## Experimental objectives

Complete a smaller supplementary evaluation locally on a MacBook Air M3 with 16 GiB unified memory. A, B and C take priority; D and E use the registered optional budgets. The original protocol, its pending manifest, historical documents and raw outputs are preserved.

## Experimental methodology

- A: seven frozen held-out routes, 14 canonical targets; A0 homepage only, A1 depth-one BFS and A2 frozen-depth BFS. One seed-42 repetition per route/configuration (21 crawls). No development-route headline or combined development/held-out score.
- B: all 16 previously frozen attribution scenarios, unchanged labels and controls. Fourteen replay-eligible paths each use five full-path, prefix-only and no-action repetitions (210 condition trials); fresh browser contexts, original asymmetric observation windows, original validator decisions. Initial/navigation observations remain outside the binary final-action task.
- C: exact Ollama qwen2.5:3b and qwen2.5:7b tags, one complete repetition on 24 Agent 2 and 16 Agent 3 held-out cases per model (80 requests). Four first-development-case compatibility requests are separate. Original prompts, temperature 0.1, guards, fallback and common 60-second request timeout; no new output-token limit or response_format. Raw and guarded views share requests. Original evaluators and corrected planning decision metrics are reused.
- D: research-store and feedback-benchmark, caps 4/8/16 clipped to frozen limits, seeds 42/43/44, four deterministic strategies (72 crawls) and Qwen 7B exploration (18 crawls). Every distinct budget is an independent execution. Primary normalized recall AUC uses [4,16], dividing by 12; [4,8] is separately retained.
- E: dynamic-panels and research-store, seed 42; deterministic E0, all-three-agent 7B E2 and selective hybrid E3 (six pipelines). Frozen route depth/state/expansion caps, three findings, one procedure, 120 browser actions, 30 shared model calls, 900-second per-pipeline safety cap. No scheduler changes or agent-specific call reservations. Strict success requires levels 1–5 through the same accepted finding chain.
- Memory: one resident model, one request at a time, matched 4096-token serving context. Exact installed digests, version and server-reported allocations are registered before held-out calls. Model-switch loads/unloads and warmup are recorded separately. Case cache recovery revalidates genuine responses, never fabricates or reissues a completed request.

Registered process budgets: A 600 s, B 900 s, C 5400 s; optional D, D_llm and E 900 s each. Costs accumulate across resumes. Budgets can leave optional cases unresolved; they are not increased selectively after unfavorable results. Actual commands, failures and partial artifacts remain in the raw session.

## Results

Registered jobs: **137**. Latest statuses: `{"completed": 137}`. Pending entries are unmeasured, not negative results.

### Experiment A — interaction depth

| Configuration | Completed/planned crawls | Canonical matches/opportunities | Recall | Mean runtime (s) | Mean completed clicks |
|---|---|---|---|---|---|
| A0 | 7/7 | 0/14 | 0.0 | 1.010750255855133 | 0 |
| A1 | 7/7 | 4/14 | 0.2857142857142857 | 2.7543466725868972 | 2 |
| A2 | 7/7 | 10/14 | 0.7142857142857143 | 7.897571743998144 | 11.285714285714286 |

Principal figure: interaction_depth_discovery.pdf, only when measured data exist. The canonical overlay path mismatch is retained separately. API invocation counts are observations, not fingerprinting detections. One repetition supplies no within-route run-to-run uncertainty; constructed interaction-dependent behavior does not establish real-site prevalence.

### Experiment B — action attribution

| Method | Observed cases | Conclusive binary decisions | TP/FP/TN/FN | Precision | Recall | Coverage |
|---|---|---|---|---|---|---|
| B0 | 16 | 14 | 5/5/3/1 | 0.5 | 0.8333333333333334 | 1.0 |
| B1 | 16 | 14 | 5/1/7/1 | 0.8333333333333334 | 0.8333333333333334 | 1.0 |
| B2 | 16 | 13 | 5/0/7/1 | 1.0 | 0.8333333333333334 | 0.9285714285714286 |

Principal figures: attribution_precision_recall.pdf and attribution_coverage.pdf, when observed. Inconclusive and unsupported cases are unresolved, never true negatives. A reduction in false positives must be weighed against recall/coverage loss and replay cost. Failure conditions do not count as negative observations. Extra diagnostic replay on temporal-negative paths is identified separately.

### Experiment C — model comparison

| Agent | Model | View | Cases | Accuracy | Macro F1 | Coverage | Selective accuracy | Accepted proposals | Fallbacks |
|---|---|---|---|---|---|---|---|---|---|
| behavior | qwen2.5:3b | baseline | 24 | 0.3333333333333333 | 0.16666666666666666 | 0.0 | None | 0 | 24 |
| behavior | qwen2.5:3b | raw_qwen | 24 | 0.3333333333333333 | 0.1904761904761905 | 0.8333333333333334 | 0.4 | 0 | 24 |
| behavior | qwen2.5:3b | guarded_qwen | 24 | 0.3333333333333333 | 0.16666666666666666 | 0.0 | None | 0 | 24 |
| validation | qwen2.5:3b | fixed_policy | 16 | 1.0 | n/a | n/a | n/a | 0 | 16 |
| validation | qwen2.5:3b | deterministic_baseline | 16 | 1.0 | n/a | n/a | n/a | 0 | 16 |
| validation | qwen2.5:3b | raw_qwen | 16 | 0.4375 | n/a | n/a | n/a | 0 | 16 |
| validation | qwen2.5:3b | guarded_qwen | 16 | 1.0 | n/a | n/a | n/a | 0 | 16 |
| behavior | qwen2.5:7b | baseline | 24 | 0.3333333333333333 | 0.16666666666666666 | 0.0 | None | 12 | 12 |
| behavior | qwen2.5:7b | raw_qwen | 24 | 0.4583333333333333 | 0.4185185185185185 | 0.9166666666666666 | 0.45454545454545453 | 12 | 12 |
| behavior | qwen2.5:7b | guarded_qwen | 24 | 0.75 | 0.7552447552447553 | 0.4166666666666667 | 1.0 | 12 | 12 |
| validation | qwen2.5:7b | fixed_policy | 16 | 1.0 | n/a | n/a | n/a | 0 | 16 |
| validation | qwen2.5:7b | deterministic_baseline | 16 | 1.0 | n/a | n/a | n/a | 0 | 16 |
| validation | qwen2.5:7b | raw_qwen | 16 | 0.625 | n/a | n/a | n/a | 0 | 16 |
| validation | qwen2.5:7b | guarded_qwen | 16 | 1.0 | n/a | n/a | n/a | 0 | 16 |

Principal figures: behavior_accuracy_by_model.pdf, behavior_coverage_vs_accuracy.pdf and validation_accepted_vs_fallback.pdf when measured. Selective accuracy is undefined at zero substantive predictions. Planner correctness through fallback is not an accepted model contribution. The planning benchmark simulates four-procedure selection; it executes no browser validations. One model repetition does not estimate inference variability.

### Experiment D — optional budget curves

Measured crawl artifacts: 90. See discovery_budget_runs.csv and discovery_trace.jsonl for route/seed/action/time records. Unsuccessful discovery times remain censored, never zero. The two selected routes are not the complete held-out benchmark. Primary figures compare recall with expansions, completed clicks and elapsed time; compare matched seeds and costs.

### Experiment E — optional integration

| Configuration | Measured/planned | Pipeline completion | Strict same-chain success |
|---|---|---|---|
| E0 | 2/2 | 2 | 0 |
| E2 | 2/2 | 2 | 0 |
| E3 | 2/2 | 2 | 0 |

Strict successes observed: 0. Missing model-enabled runs do not establish model failure. All invoked/accepted/rejected/fallback counts and validation chains remain separate. Reproduced association does not establish fingerprinting intent.

## Comparison with the frozen historical results

Historical checked figures and the earlier supplementary baselines remain unchanged and separate. Earlier offline supplementary baseline measurements were 8/24 Agent 2 correct with 0/24 substantive coverage, and 16/16 corrected deterministic Agent 3 planning decisions. No such observation is counted as a new reduced-protocol run. Historical raw browser evidence was absent from the supplied export; it was not reconstructed.

## Updated scientific claims

| Proposed claim | Supporting experiment | Numerical evidence | Raw evidence | Limitations | Status |
|---|---|---|---|---|---|
| Allowing deeper interaction improves recall | A | 21 completed crawls; condition values above | interaction_depth_runs.csv artifact links | One repetition; constructed paths | Requires measured matched comparison |
| Replay reduces false associations | B | 16 observed scenarios; confusion/coverage above | attribution_runs.csv raw links | Conditional coverage, timing asymmetry | Requires conclusive measured comparison |
| 7B improves useful accepted decisions over 3B | C | 14 evaluated model/view rows | model comparison CSVs and genuine response cache | One repetition; reused authored held-out set | Inconclusive until matched accepted-contribution review |
| A strategy has better discovery efficiency | D | 90 measured crawls | discovery_budget_runs.csv artifact links | Two routes, three seeds, optional budgets | Requires paired cost comparison |
| Strict three-agent completion demonstrated | E | 0 strict successes | full_pipeline_success_levels.csv/raw pipeline links | Two constructed integration routes | Not demonstrated |

## Recommended figures for the final ACM paper

Prioritize depth recall, per-route depth recall, attribution precision/recall with coverage, behavior coverage versus accuracy, discovery versus actual clicks, discovery versus elapsed time, and accepted pipeline contributions. Include only measured comparisons; no hypothetical figures are generated.

- `behavior_accuracy_by_model.pdf`: Supplementary Agent 2 evaluation on the frozen v1.3 held-out cohort (24 authored cases, eight per class). Bars include only actually evaluated views; repetitions remain separate. The deterministic baseline correctly abstains on 8/24 cases (0.3333). No stronger-model comparison is implied when only the baseline is available; this is not real-site accuracy.
- `behavior_coverage_vs_accuracy.pdf`: Accuracy and all-case substantive coverage on the same 24 authored held-out cases. The baseline has accuracy 8/24 and coverage 0/24. Its selective accuracy is undefined and is deliberately omitted. Coverage and accuracy measure different properties; no substantive correctness claim follows from zero coverage.
- `behavior_per_class_results.pdf`: Per-class recall on eight cases per class in the frozen v1.3 held-out benchmark. The deterministic baseline recalls all insufficient-evidence cases and neither substantive class (1, 0, 0 respectively). This authored abstaining baseline establishes a comparison point, not useful substantive analysis.
- `validation_accuracy_by_model.pdf`: Agent 3 planning on 16 frozen held-out authored cases with equal modeled budget four. The fixed policy and deterministic planner each match 16/16 expected decisions. No browser validation was performed by this benchmark; baseline correctness is not an accepted model contribution.
- `behavior_rejection_breakdown.pdf`: Contract validity, accepted outputs and fallback on actual Agent 2 request cohorts; raw and guarded views share requests. Acceptance checks structure and evidence sufficiency, not independent semantic truth.
- `validation_accepted_vs_fallback.pdf`: Accepted Agent 3 proposals and deterministic fallbacks on real held-out planning requests. Correct fallback decisions are not counted as accepted model plans; the benchmark does not execute browser validation.
- `model_latency_comparison.pdf`: Observed mean request latency for actual local inference cohorts; repetitions are shown separately. Missing latency is omitted; endpoint overhead is included, and no latency is imputed for deterministic baselines.
- `interaction_depth_discovery.pdf`: Held-out exact API/path/context recall under homepage-only, depth-one and frozen-depth BFS. Only completed observations are plotted; counts and failures are in the source table. The seven routes contain 14 deliberately interaction-dependent targets and do not estimate real-world prevalence.
- `interaction_depth_by_route.pdf`: Per-route canonical target recall for completed BFS depth conditions on the seven frozen held-out routes. Exact path discrepancies receive no extra credit. Routes are constructed fixtures, not independent websites.
- `interaction_depth_contexts.pdf`: API invocation counts by initial-load, final-action and navigation-load windows in completed depth runs. Invocations are observations, not matched targets or fingerprinting detections. Repeated path replays can incur additional raw calls.
- `attribution_precision_recall.pdf`: Precision and recall conditional on conclusive final-action decisions in the registered local attribution cases. The companion coverage figure and source table retain unresolved and unsupported cases. Initial/navigation loads are excluded from the binary denominator; this is API attribution, not purpose detection.
- `attribution_false_positives.pdf`: Final-action attribution comparison on registered authored local paths using the same observations. Conclusive binary cases only for precision and false-positive rate; coverage includes unresolved cases. Initial and navigation loads lie outside the binary task. Timing and replay asymmetries limit causal interpretation.
- `attribution_coverage.pdf`: Final-action attribution comparison on registered authored local paths using the same observations. Conclusive binary cases only for precision and false-positive rate; coverage includes unresolved cases. Initial and navigation loads lie outside the binary task. Timing and replay asymmetries limit causal interpretation.
- `attribution_cost.pdf`: Observed acquisition time for B0/B1 and acquisition plus replay for B2 on registered paths. Raw observations are shared; costs are method-specific accounting, not additional independent acquisitions. Diagnostic negative-path replays are retained and identified in the source table.
- `discovery_vs_expansions.pdf`: Individual completed route/seed/budget outcomes on the frozen held-out fixtures. Route-specific caps are retained; equal expansions do not imply equal clicks or elapsed work. Points across heterogeneous routes are descriptive; paired route/seed comparisons are required for strategy claims.
- `discovery_vs_browser_actions.pdf`: Individual completed route/seed/budget outcomes on the frozen held-out fixtures. Route-specific caps are retained; equal expansions do not imply equal clicks or elapsed work. Points across heterogeneous routes are descriptive; paired route/seed comparisons are required for strategy claims.
- `discovery_vs_elapsed_time.pdf`: Individual completed route/seed/budget outcomes on the frozen held-out fixtures. Route-specific caps are retained; equal expansions do not imply equal clicks or elapsed work. Points across heterogeneous routes are descriptive; paired route/seed comparisons are required for strategy claims.
- `discovery_auc.pdf`: Trapezoid integral of canonical recall over common expansion caps [4,8], divided by four. Only paired, measured endpoints contribute; heterogeneous wider route ranges are reported separately. Each seed is an individual point of replication on constructed fixtures.
- `time_to_first_discovery.pdf`: First exact ground-truth target observation in each measured crawl. Unsuccessful runs are censored as not reached within budget in the source table and omitted from latency bars. These conditional times cannot establish overall speed without reporting censored counts.
- `full_pipeline_runtime.pdf`: Measured pipeline elapsed times under identical pre-registered route caps. All attempted configurations and failures remain in the tables. Completion alone does not imply all three agents contributed.
- `full_pipeline_completion.pdf`: Actual pipeline completion or validated finding count under registered equal route caps. Missing runs remain unmeasured; reproduced associations establish no fingerprinting intent.
- `full_pipeline_validated_findings.pdf`: Actual pipeline completion or validated finding count under registered equal route caps. Missing runs remain unmeasured; reproduced associations establish no fingerprinting intent.
- `full_pipeline_agent_acceptance.pdf`: Actual accepted non-fallback contributions by agent within completed investigations. Discarded exploration attempts are not accepted final-chain contributions; strict success additionally requires the same finding chain.

## Reproducibility

Raw session: `data/raw/additional_evaluation/local_reduced_20261129T153850_467339Z_87213e`. Derived directory: `docs/additional_evaluation/local_reduced_20261129T153850_467339Z_87213e_20261129T204050_014516Z_7a6211`.

Use local_reduced/MACOS_TERMINAL.md for installation, dedicated fixture/Ollama servers, independent phases and resume. protocol.json contains exact benchmark/prompt/request/source hashes and all reduced settings. preflights/ records the environment for each invocation. registrations/model_inventory.json freezes actual installed digests before inference. Every attempted job has exact command.json and process output; completed case caches preserve genuine responses.

## Limitations and failures

- A/C/E use one repetition; no run-to-run variability or strong significance claims.
- D uses two branching fixtures and three seeds; no whole-benchmark or real-web generalization.
- Local Air M3 thermal throttling and unified-memory pressure can affect timing; server/model state is recorded, not assumed.
- Phase process budgets accumulate across resumes and may leave D/E pending. All failed, partial and unexecuted work remains in manifests.
- The tool sandbox initially denied loopback sockets and lacked Playwright/model inference. Browser/model runs require normal macOS Terminal where those prerequisites work.
- Frozen validator window asymmetries, exact-path mismatches and core action-accounting limitations are retained and disclosed in the parent evaluation.
- Missing metrics remain null/blank. Mock model responses are confined to software tests; no synthetic measurement enters these tables.
- The original source export has no Git metadata; current revision cannot be attested. SHA-256 records support byte preservation.

