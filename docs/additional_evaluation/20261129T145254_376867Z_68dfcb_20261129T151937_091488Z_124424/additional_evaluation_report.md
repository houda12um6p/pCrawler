# Additional pCrawler evaluation

## Experimental objectives

Extend the frozen evaluation with controlled depth, attribution, model capability, exploration cost and three-agent integration comparisons. The goal is to characterize limitations as well as benefits. Unavailable measurements are not reconstructed.

## Experimental methodology

A registers homepage-only (zero interactions), depth-one BFS and frozen-depth BFS on all ten original routes, with three seed-matched repetitions. Development (three routes/four targets) and held out (seven routes/14 targets) remain separate. The frozen crawler supports depth zero directly. Instrumentation, 500 ms initial render, 200 ms per-action observation, domcontentloaded readiness, browser and scope policy remain fixed within a session.

B registers 16 authored path/API cases before browser execution. Fourteen belong to the binary final-action responsibility task; initial-only and navigation-load cases are reported separately. B0 reads document-cumulative events, B1 uses the frozen explore_path final-action events, and B2 applies the original five-repetition three-condition assessment to temporal-positive eligible observations. Additional replay on negative paths is a diagnostic cost and is recorded explicitly. Supplementary delayed (100 ms), periodic (75 ms) and intermittent (probability 0.5 per action) cases are separate from frozen fixtures. Attribution is independent of purpose. A benign graphics invocation can be a true positive.

Replay windows are asymmetric: the validator opens each page with 500 ms render plus 200 ms observation; full path waits 200 ms after each action; prefix replay adds a 200 ms observation interval after replaying the prefix; no-action waits 200 ms times full-path length after its initial observation. No-action target counts include initial events; prefix target counts use only the extra interval. Navigation invalidates final-action completeness. The original decision requires exactly five complete repetitions, five full-path positives and no positives in either control. Complete all-negative full-path trials yield not_reproduced; other outcomes are inconclusive. Failed conditions are never negatives.

C reuses the final Agent 2 v1.3 and Agent 3 v1 authored benchmarks. The isolated wrapper invokes the original evaluators and captures genuine proposals at the request interface. Raw and guarded views share requests. Agent 2 all-case coverage uses 24 as denominator; selective accuracy is undefined at zero substantive predictions. Agent 3 uses corrected expected_eligibility/decision_metrics and a modeled budget of four; these decisions do not execute browser trials. Frozen requests use temperature 0.1 and do not send response_format or a maximum output-token limit. The qwen flags enable the configured model without family enforcement. Prompt, request and benchmark hashes are frozen in the session protocol. Models require exact locally discovered tags and development compatibility checks before held-out execution.

D registers BFS, Random, Novelty and FP-Guided on all seven held-out routes with seeds 42–46 and requested caps 4, 8, 12, 16, 20, 24, 32. Effective caps are the minimum of requested and frozen limits; duplicate effective caps are executed once. Independent budget runs avoid assumptions about timed-observation prefix equivalence. The preselected stronger-model subset is research-store and feedback-benchmark at caps 4, 8, 16 and seeds 42–44. AUC integrates recall using trapezoids over common [4,8], dividing by width four; wider route-specific AUC is separate. No first-discovery time is assigned when a run discovers no target.

E preselects dynamic-panels, research-store and feedback-benchmark for E0 deterministic, E1 original model, E2 stronger model and E3 deterministic exploration/stronger analysis/deterministic planning. Each route keeps frozen depth/state/expansion caps, three seeds, at most three processed findings, one validation procedure, 120 browser actions, 30 shared model calls and 900 seconds. The unchanged orchestrator allocates calls in stage order without agent reservations. Strict success requires all five levels and accepted exploration, analysis and planning decisions linked to the same reproducibly validated finding. Guarded fallback is not accepted model participation.

## Results

### Experiment A — Homepage versus interaction-aware exploration

No browser measurements completed. The environment preflight is blocked; discovery and attribution effects are unmeasured. The registered scenario inventory and empty measurement fields are not empirical results.
Principal figure: `interaction_depth_discovery.pdf` only generated when actual observations support it.

### Experiment B — Attribution comparison

No browser measurements completed. The environment preflight is blocked; discovery and attribution effects are unmeasured. The registered scenario inventory and empty measurement fields are not empirical results.
Principal figure: `attribution_precision_recall.pdf` only generated when actual observations support it.

### Experiment C — Agent benchmarks

The freshly executed deterministic Agent 2 baseline scored **8/24**, accuracy **0.333333**, macro precision **0.111111**, macro recall **0.333333**, macro F1 **0.166667**. Substantive coverage was **0/24** (0.000000); selective accuracy is **undefined**. Recall is 0/8 benign, 0/8 potentially fingerprinting-related and 8/8 insufficient-evidence. Sixteen supported cases receive abstentions; no insufficient case receives an unsupported substantive prediction. Raw output: `data/raw/additional_evaluation/20261129T145254_376867Z_68dfcb/attempts/0106_C_model_benchmark/20261129T145254_420645Z_89096e/evaluation.json`. Principal figure: `behavior_accuracy_by_model.pdf`.

The freshly executed deterministic Agent 3 planner scored **16/16**, accuracy **1.000000**, with **6** budget-eligible candidates. The fixed policy has the same correctness. The equal-budget selection contains **2** positive, **1** negative and **1** inconclusive authored specifications; **60** conditions and **60** clicks are modeled, not executed. Raw output: `data/raw/additional_evaluation/20261129T145254_376867Z_68dfcb/attempts/0113_C_model_benchmark/20261129T145254_513493Z_a86a30/evaluation.json`. Principal figure: `validation_accuracy_by_model.pdf`.

No original or stronger-model inference completed in this session. The unavailable configuration prevents selecting exact installed tags or testing their JSON contracts. Zero requests is not zero acceptance accuracy, and the deterministic runs are not guarded-model runs.

### Experiment D — Budget curves

Measured crawl artifacts: **0**. No discovery-efficiency ranking or AUC is inferred from unexecuted jobs. The three primary figures compare recall with expansions, completed clicks and wall time, and are emitted only when measured data exist.

### Experiment E — Complete investigation

See full_pipeline_summary.csv for attempted and measured denominators. No measured model-enabled investigation is available; this is an execution blocker, not an observed model failure.

| Configuration | Measured/planned | Complete | Strict successes |
|---|---|---|---|
| E0 | 0/9 | None | None |
| E1 | 0/9 | None | None |
| E2 | 0/9 | None | None |
| E3 | 0/9 | None | None |

## Comparison with the frozen historical results

Historical checked documents report deterministic held-out discovery 10/14 for BFS, 11/14 for Random, 10/14 for Novelty and FP-Guided; Agent 2 historical guarded accuracy 14/24 with 6/24 substantive predictions; Agent 3 guarded 16/16 through fallback with 0/16 accepted proposals. These are document-reported historical references only. This exported workspace has no historical raw directory, so they were not independently recomputed. The newly executed offline baselines are separate measurements. No historical browser measurements were recreated.

## Updated scientific claims

| Proposed claim | Experiment | Numerical evidence | Raw output | Limitations | Status |
|---|---|---|---|---|---|
| The deterministic Agent 2 baseline abstains and provides no substantive purpose decisions on this cohort | C | 8/24 correct; 0/24 coverage; selective accuracy undefined | `data/raw/additional_evaluation/20261129T145254_376867Z_68dfcb/attempts/0106_C_model_benchmark/20261129T145254_420645Z_89096e/evaluation.json` | 24 constructed cases; no model comparison | Supported |
| The corrected deterministic planner matches the authored held-out planning policy | C | 16/16 correct; 0 model requests | `data/raw/additional_evaluation/20261129T145254_376867Z_68dfcb/attempts/0113_C_model_benchmark/20261129T145254_513493Z_a86a30/evaluation.json` | Planning-only, modeled selection utility | Supported |
| Deeper exploration improves held-out discovery | A | 0 completed runs; see per-condition values | interaction_depth_runs.csv and raw links | Constructed routes; require matched completed cohorts | Inconclusive pending comparison review |
| Controlled replay reduces false attribution | B | 0 observed cases; see TP/FP and coverage | attribution_runs.csv and raw links | Conclusive coverage and recall tradeoffs required | Inconclusive pending comparison review |
| Stronger models improve accepted contributions | C/D/E | 0 measured model/view rows | model comparison CSVs and raw links | Accuracy through fallback is not contribution | Inconclusive pending matched review |
| A strategy has superior discovery efficiency | D | 0 measured crawl artifacts | discovery_budget_runs.csv and raw links | Match route, seed and actual costs | Inconclusive pending paired review |
| Strict three-agent investigation demonstrated | E | 0 measured strict successes | full_pipeline_success_levels.csv and raw links | Same finding chain; local constructed fixtures only | Not demonstrated |

## Recommended figures for the final ACM paper

Select these seven scientific comparisons once their prerequisites are measured: held-out depth recall; per-route depth recall; attribution precision/recall with coverage; behavior coverage versus selective accuracy; discovery versus actual clicks; discovery versus elapsed time; pipeline accepted contributions alongside validation. Only actually generated figures are listed below; unmeasured comparisons are never filled with hypothetical results.

- `behavior_accuracy_by_model.pdf`: Supplementary Agent 2 evaluation on the frozen v1.3 held-out cohort (24 authored cases, eight per class). Bars include only actually evaluated views; repetitions remain separate. The deterministic baseline correctly abstains on 8/24 cases (0.3333). No stronger-model comparison is implied when only the baseline is available; this is not real-site accuracy.
- `behavior_coverage_vs_accuracy.pdf`: Accuracy and all-case substantive coverage on the same 24 authored held-out cases. The baseline has accuracy 8/24 and coverage 0/24. Its selective accuracy is undefined and is deliberately omitted. Coverage and accuracy measure different properties; no substantive correctness claim follows from zero coverage.
- `behavior_per_class_results.pdf`: Per-class recall on eight cases per class in the frozen v1.3 held-out benchmark. The deterministic baseline recalls all insufficient-evidence cases and neither substantive class (1, 0, 0 respectively). This authored abstaining baseline establishes a comparison point, not useful substantive analysis.
- `validation_accuracy_by_model.pdf`: Agent 3 planning on 16 frozen held-out authored cases with equal modeled budget four. The fixed policy and deterministic planner each match 16/16 expected decisions. No browser validation was performed by this benchmark; baseline correctness is not an accepted model contribution.

## Reproducibility

Session: `data/raw/additional_evaluation/20261129T145254_376867Z_68dfcb`. Derived output: `docs/additional_evaluation/20261129T145254_376867Z_68dfcb_20261129T151937_091488Z_124424`. The raw session protocol contains exact benchmark and prompt/request SHA-256 values, registered jobs, seeds, budgets, model selection status and environment. command.json in each attempt records exact executable arguments; stdout, stderr and process resource records are retained.

```bash
python -B experiments/additional_evaluation/run_all.py --resume data/raw/additional_evaluation/20261129T145254_376867Z_68dfcb
python -B experiments/additional_evaluation/aggregate_results.py --session data/raw/additional_evaluation/20261129T145254_376867Z_68dfcb
python -B -m unittest discover -s experiments/additional_evaluation/checks -v
```

Environment: Darwin 24.5.0 arm64; Python 3.13.9 | packaged by Anaconda, Inc. | (main, Oct 21 2025, 19:11:29) [Clang 20.1.8 ]; RAM 17179869184 bytes; packages `{"Flask": "3.1.2", "matplotlib": "3.10.6", "numpy": "2.3.5", "playwright": null, "psutil": "7.0.0"}`. Accelerator and Chromium versions remain unavailable when preflight cannot launch them. Use the separate HPC execution plan and obtain local scheduler/resource details before submission. No model download, API expenditure or HPC job was initiated.

## Limitations and failures

- Git revision and tracked status cannot be attested: the export lacks .git. The revision in historical documentation is not substituted for HEAD.
- The initial preservation snapshot covers all 187 supplied non-cache files. The final integrity record shows whether every byte remains unchanged. Historical raw measurements were absent initially.
- The initial local sandbox denied socket binding and connections. See each attempt preflight for the actual execution-host state. Flask test-client responses check rendering only and execute no browser JavaScript.
- The available interpreter is Python 3.13.9 / Flask 3.1.2 rather than the historically documented Python 3.14.4 / Flask 3.1.3. Playwright is missing; no Playwright Chromium cache is installed. A non-mutating package dry-run found no available candidate for the pinned Playwright version. This does not independently establish whether it exists on an accessible package index.
- The initial local inference environment was unset and no Ollama executable was found. Later model measurements, if any, are identified only by genuine request artifacts.
- Authored supplementary timing scenarios are frozen before execution but remain unverified in a browser; intermittent cases can yield inconclusive results under the strict original replay rule.
- The frozen scorer credits only exact tuples. The known overlay dismissal-path discrepancy remains a separate unmatched observation, never a relabeled target.
- Deterministic strategy selection ignores the total budget, but asynchronous observation stability has not been empirically established. No maximum-run prefixes replace independent budget experiments.
- Frozen core action counts can undercount clicks followed by readiness errors and discarded agent-attempt work. Supplementary A/D/B adapters record click attempts and completions separately. Pipeline counts must be treated as recorded lower bounds when errors or exploration fallback occur; no frozen scheduling/accounting fixes were made.
- Tiny constructed fixtures and prior use of held-out cohorts prevent claims of untouched test generalization or real-site prevalence.

Recorded experimental attempt time in the manifest: **0.154288 s**. This excludes development work, environment inspection and software checks. Per-process resource files distinguish CPU time from elapsed time and label the cumulative child memory high-water mark. There were no inference charges because no model requests ran when no endpoint was configured.

A later read-only hardware probe reports `[{"spdisplays_metal": "spdisplays_supported", "spdisplays_vendor": "sppci_vendor_Apple", "sppci_model": "Apple M3"}]`. This identifies the available Apple M3/Metal hardware; it is not an inference throughput or model-memory-fit measurement. Alternate local Python environments were inspected and also lack Playwright. The original session environment remains unchanged.

The initial failed derivation is retained with DERIVATION_FAILED.json in its own derived directory. It failed while importing the report formatter after writing tables/figures; the corrected formatter produced this separate output without rerunning measurements. The final software checks and actual resume checks are recorded below the raw session checks/ directory. No synthetic regression inputs appear in scientific result rows.
