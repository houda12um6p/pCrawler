# pCrawler scientific tables

These tables describe the audited implementation at `2396602665adbda4bdbd06f41a3202455744d42c` and the frozen results used in F01-F08. Fractions give the numerator and denominator named in the heading. Caps are listed as depth / states / expansions. Seconds are rounded to two decimal places here. Exact values and per-record provenance remain in the reviewed sources. N/A denotes an inapplicable measure. Unavailable denotes a missing measure. Repository-relative raw paths identify private local records. Disclose experimental Qwen use and AI assistance with research reconciliation and drafting according to institution and venue requirements. [Checked results](../final_checked_results.md) / [Claim ledger](../final_scientific_claims.md) / [Discrepancy register](../final_scientific_discrepancies.md) / [Research snapshot](../final_research_snapshot.md) / [Figure data](figures/figure_data.json) / [Figure captions](figures/README.md)

## T01. Architecture responsibilities

**Caption.** Functional roles in the controlled HTTP loopback pipeline and its supporting interface. Optional model stages require enablement and available model budget. This implementation table has no experimental denominator. RQ1, RQ2 and RQ3, claims RQ1-06, RQ2-03, RQ2-05, RQ3-02, RQ3-04 and RQ3-06. G19, G20 and G27 distinguish execution records from configuration and bookkeeping.

| Component | Responsibility and safeguards |
| --- | --- |
| Browser exploration and monitor | Discover supported interactions in the current scope and queue ordered paths. The crawler selects from this frontier, resolves locators and executes interactions in Playwright. Per-document instrumentation records selected Canvas and WebGL calls. |
| Optional Agent 1 | Proposes a frontier index and reason. The crawler validates the JSON, index and reason, then owns the selected path and action execution. A decision error or the internal call limit stops exploration with `agent_error`. |
| Orchestration-level BFS retry | After an Agent 1 subprocess exits zero and its report can be loaded, `run_pipeline()` starts a separate BFS subprocess within the remaining wall-clock budget if the report records failed agent calls or `agent_error`. The agent attempt is retained. A nonzero exit or missing report fails exploration. The orchestrator can select BFS before launch if model configuration or call budget is unavailable. |
| Structured evidence | Build findings from original crawl records, with API, ordered path, observation kind and source reference. Preserve initial-load and destination-load observations as distinct contexts. |
| Optional Agent 2 | Proposes a behavior annotation. Contract and evidence-sufficiency checks govern acceptance. Deterministic analysis supplies the default annotation and the in-stage fallback when guarded model analysis fails or is rejected. |
| Optional Agent 3 | Proposes a validation decision. The planner checks the contract, source eligibility and budget. The deterministic planner supplies the default decision and the in-stage fallback on model failure or rejection. |
| Deterministic replay | Explicit execution opt-in is required. An eligible run decision must fit the budget. The validator rechecks the source and authorized scope, resolves recorded actions, and measures the three conditions. |
| Final evidence and report | Keep the original crawl and evidence. Build final evidence separately, link available replay results to findings and record decision provenance and execution status. |
| Optional evidence feedback | Use prior completed and reproducible associations to prioritize crawler-discovered options in a later run. Purpose annotations do not establish eligibility for priority. |
| Local dashboard | Authenticated React and Flask interface for reviewed history, bounded fixture submissions, status and reports. A separate local worker invokes the existing CLI with validated arguments and the approved fixture mapping. |

Sources include [F01](figures/01_architecture.svg), [crawler and frontier](../../scripts/crawl_journey.py), [API monitor](../../instrumentation/monitor.js), [Agent 1 proposal validation](../../agents/exploration_agent.py), [pipeline orchestration and feedback](../../agents/orchestrator.py), [evidence construction](../../scripts/build_research_evidence.py), [Agent 2 guard](../../agents/behavior_analysis_agent.py), [Agent 3 planning](../../agents/validation_agent.py), [deterministic validator](../../scripts/validate_trigger.py), [offline reporting](../../scripts/generate_research_report.py), [dashboard architecture](../web_platform_architecture.md), [API](../../web_backend/app.py), [job and fixture validation](../../web_backend/jobs.py) and [worker](../../web_backend/worker.py).

## T02. Supported interaction types and replay eligibility

**Caption.** Locator behavior in the audited crawler and deterministic validator, with no sample denominator. RQ1 and RQ2, claims RQ1-01, RQ2-01 and RQ2-02. G01 and G03 qualify interpretation of action paths and load observations.

| Crawler category | Discovery and locator requirements |
| --- | --- |
| ID button | Visible, enabled, unobstructed native button with a nonblank ID. Discovery drops duplicate action IDs. Replay resolves exactly one button by ID and rechecks enablement, obstruction and safety. Form submit buttons are excluded. Modal controls also pass the modal name safety filter. |
| Named button | Exact, unique role name. Discovery requires a visible, enabled, unobstructed non-tab button with explicit type `button` or an allowed modal Close or Dismiss control. Replay also requires no ID attribute and reruns the safety checks. |
| Tab | Visible, unobstructed, unselected and free of `aria-disabled="true"`. Unique exact role name inside a tablist. Its `aria-controls` resolves to exactly one tabpanel. |
| Closed details | A visible closed details element with one direct visible, unobstructed summary. The normalized summary name must resolve uniquely in scope. Summaries containing links or form controls are excluded. Replay rechecks the closed parent. |
| Link | Visible, unobstructed and uniquely named by exact role. Replay rechecks the normalized destination. Navigation requires a safe-link marker or permitted path prefix for crawler discovery, plus the origin and destination restrictions below. |
| Active-menu link | Unique exact-name menu item in the active menu, subject to the same link restrictions. Replay also checks the stored menu name and destination. |
| Active-menu button | Visible, enabled, unobstructed button with role `menuitem`, unique exact name and `data-pcrawler-safe-menu-action="true"`. Replay checks the active menu name and rejects form submission and disallowed modal-control names. |

Crawler scope is the uniquely identified active modal, one recognized active menu when no modal takes precedence, or the page when no blocking overlay prevents safe resolution. An active menu has a visible expanded trigger with a unique name and a matching visible menu. Link checks require the configured exact origin, self-navigation, a link without an ARIA-disabled flag or download, a path without encoded or backslash components, and a destination/name outside the crawler's sensitive-action denylist. Network routing restricts requests to GET/HEAD at the authorized origin and blocks redirects. The integrated validation pipeline uses HTTP loopback. Arbitrary form filling, keyboard actions, hover actions and generic menu checkbox or radio interactions are outside the supported action set.

Planner replay eligibility additionally requires an exact source finding and path, the target API in a same-document final-action trace, and a recorded supported action at each preceding state. Each link or menu-link in the raw path needs an explicitly authorized operator prefix. A safe-link marker alone does not grant planner permission. Initial-load and destination-document navigation-load findings are inapplicable to standard replay. The validator reruns locator checks and marks a final-action document change incomplete. [Discovery, scoping and locator checks](../../scripts/crawl_journey.py) / [Source eligibility and link prefix checks](../../agents/validation_agent_baseline.py) / [Exact-origin routing](../../network_safety.py) / [Replay](../../scripts/validate_trigger.py) / [F08](figures/08_observation_contexts.svg)

## T03. Benchmark composition and exploration caps

**Caption.** The exploration benchmark counts distinct API, ordered-path and context tuples per route. Agent 2 and Agent 3 count authored cases in separate benchmarks. Repeated opportunities in T04d revisit the same targets. RQ1, RQ2, RQ3 and RQ5, claims RQ1-01, RQ1-04, RQ2-01, RQ3-01 and RQ3-04. G01, G02 and G07 apply.

### T03a. Exploration v1.0

| Split | Route or subtotal | Targets | Depth / states / expansions |
| --- | --- | --- | --- |
| Development | dynamic-panels | 1 | 2 / 20 / 10 |
| Development | dialog-flow | 1 | 2 / 20 / 8 |
| Development | validator-portability | 2 | 2 / 20 / 8 |
| Development | 3 routes | 4 | Per route |
| Held out | research-store | 3 | 3 / 24 / 16 |
| Held out | feedback-benchmark | 5 | 3 / 24 / 16 |
| Held out | branching | 1 | 2 / 20 / 10 |
| Held out | overlay-flow | 1 | 2 / 20 / 10 |
| Held out | validator-navigation | 1 | 2 / 20 / 8 |
| Held out | journey | 1 | 2 / 20 / 8 |
| Held out | attribution | 2 | 2 / 20 / 8 |
| Held out | 7 routes | 14 | Per route |

Sources `data/benchmarks/pcrawler_research/manifest.json`, `data/benchmarks/pcrawler_research/ground_truth.json`.

### T03b. Authored classification and planning cases

| Benchmark or grouping | Class or decision | Development cases | Held-out cases |
| --- | --- | --- | --- |
| Agent 2 v1.3 | Likely benign | 2 | 8 |
| Agent 2 v1.3 | Potentially fingerprinting-related | 2 | 8 |
| Agent 2 v1.3 | Insufficient evidence | 2 | 8 |
| Agent 2 total | Authored classification | 6 | 24 |
| Agent 3 v1.0 | Run standard validation | 3 | 6 |
| Agent 3 v1.0 | Defer for insufficient evidence | 1 | 6 |
| Agent 3 v1.0 | Unsupported action | 1 | 1 |
| Agent 3 v1.0 | Navigation load | 1 | 1 |
| Agent 3 v1.0 | Initial load | 1 | 1 |
| Agent 3 v1.0 | Already validated | 1 | 1 |
| Agent 3 total | Authored planning | 8 | 16 |
| Agent 3 case origin | Controlled fixture specification | 4 | 8 |
| Agent 3 case origin | Constructed protocol scenario | 4 | 8 |

The Agent 2 development outputs were reused. For Agent 3, case origin is a second breakdown of the same authored cases. A fixture-specification case supplies a protocol expectation. Browser measurements are reported separately in T05.

Sources `data/benchmarks/behavior_analysis/benchmark_v1_3.json`, `data/benchmarks/validation_agent/benchmark_v1.json`.

## T04. Exploration outcomes by experimental group

**Caption.** Discovery is the intersection of recorded and frozen API/path/context tuples. Browser transitions count recorded work, and manifest wall time measures the recorded run interval. Results describe the listed configurations. RQ1, RQ2, RQ4 and RQ5, claims RQ1-02 through RQ1-07, RQ2-01, RQ4-01, RQ5-02 and RQ5-03. Applicable discrepancies are noted per group. [F03](figures/03_held_out_discovery.svg) / [F04](figures/04_qwen_efficiency.svg) / [F07](figures/07_evidence_feedback.svg)

### T04a. Seven-route held-out matrix

Seed 42, one crawl per route and strategy, caps matched within route as in T03a. Entries are matched / eligible tuples.

| Route and crawl indices | BFS | Random | Novelty | FP-Guided |
| --- | --- | --- | --- | --- |
| research-store (000-003) | 3/3 | 3/3 | 3/3 | 3/3 |
| feedback-benchmark (004-007) | 2/5 | 3/5 | 2/5 | 2/5 |
| branching (008-011) | 1/1 | 1/1 | 1/1 | 1/1 |
| overlay-flow (012-015) | 0/1 | 0/1 | 0/1 | 0/1 |
| validator-navigation (016-019) | 1/1 | 1/1 | 1/1 | 1/1 |
| journey (020-023) | 1/1 | 1/1 | 1/1 | 1/1 |
| attribution (024-027) | 2/2 | 2/2 | 2/2 | 2/2 |

All four overlay crawls observed Canvas after dialog dismissal and the Canvas action. The frozen one-step path scored 0/1. The validator-navigation match is destination-document load. G01, G02.

### T04b. Strategy totals for the same held-out matrix

| Strategy | Matched / eligible | Tuple recall | Transitions | Mean wall time (s) |
| --- | --- | --- | --- | --- |
| BFS | 10/14 | 71.43% | 79 | 9.72 |
| Random | 11/14 | 78.57% | 80 | 9.25 |
| Novelty | 10/14 | 71.43% | 79 | 9.33 |
| FP-Guided | 10/14 | 71.43% | 79 | 9.19 |

Transitions are summed and manifest wall seconds are averaged over seven completed crawls per strategy. Random matched one additional deeper Catalog comparison tuple. These matched-within-route totals support no general strategy ranking. G01, G02, G29.

Sources `data/raw/research_evaluation/phase29_20261128T122129Z/run_manifest.json`, `data/raw/research_evaluation/phase29_20261128T122129Z/scored_results.json`, `data/raw/research_evaluation/phase29_20261128T122129Z/strategy_summary.csv`. For T04a and T04b, use manifest records[].artifact for the numbered crawls and T03a for frozen truth.

### T04c. Development scoring correction

| Configuration | Preliminary hits | Corrected hits |
| --- | --- | --- |
| BFS, seed 42, three crawls using T03a development caps | 3/4 | 4/4 |

The corrected scorer credits the previously recorded empty-path Canvas 2D getImageData event. Validator-portability changes from 1/2 to 2/2 without another crawl. G03.

Sources `data/raw/research_evaluation/phase29_20261128T121938Z/run_manifest.json`, `data/raw/research_evaluation/phase29_20261128T121938Z/scored_results_pre_correction.json`, `data/raw/research_evaluation/phase29_20261128T121938Z/scored_results.json`, `data/raw/research_evaluation/phase29_20261128T121938Z/002_dev_validator_portability_bfs_r0.json`.

### T04d. Repeated research-store opportunities

| Strategy | Hits / opportunities | Runs | Mean wall time (s) |
| --- | --- | --- | --- |
| BFS | 15/15 | 5 | 19.27 |
| Random | 15/15 | 5 | 20.07 |
| Novelty | 15/15 | 5 | 19.69 |
| FP-Guided | 15/15 | 5 | 19.57 |

Seeds 42-46, caps 3/24/16. All 20/20 crawls completed. Each matched three targets and used 14 expansions and 24 transitions. Wall time is the per-strategy mean of five manifest records. Repeated opportunities measure saturation on one fixture. G02, G29.

Sources `data/raw/research_evaluation/phase29_20261128T122617Z/run_manifest.json`, `data/raw/research_evaluation/phase29_20261128T122617Z/scored_results.json`.

### T04e. Matched cap-4 BFS and Qwen

| Arm | Matched / eligible | Matched target | Expansions / transitions |
| --- | --- | --- | --- |
| BFS | 1/5 | `getImageData` at `openCatalog` | 4 / 3 |
| Qwen | 1/5 | `toDataURL` at `openStudio` | 4 / 5 |

One crawl per arm on feedback-benchmark, seed 42, caps 3/24/4, and no replay. Both matches are action-associated. Equal discovery counts represent different target identities. T08a reports manifest seconds and resources. G04.

Sources `data/raw/research_evaluation/phase29_20261128T123715Z/run_manifest.json`, `data/raw/research_evaluation/phase29_20261128T123715Z/000_held_feedback_benchmark_bfs_r0.json`, `data/raw/research_evaluation/phase29_20261128T123715Z/001_held_feedback_benchmark_agent_r0.json`.

### T04f. Matched cap-16 evidence feedback

| Arm | Matched / eligible | Expansions / transitions | Positive-priority selections |
| --- | --- | --- | --- |
| BFS | 2/5 | 16 / 26 | N/A |
| Evidence feedback | 2/5 | 16 / 26 | 3/16 |

One pair on feedback-benchmark, seed 42, caps 3/24/16, with no model calls or new replay. Both arms matched `getImageData` at `openCatalog` and `toDataURL` at `openStudio`. Catalog moved from 2 to 5 in the expansion order, including the root. Count positive selections when `priority_score > 0`. Prior acquisition and validation are outside the comparison clock in T08b. The separate planning-only E pairs are outside this comparison. G05, G20.

Sources `data/raw/research_evaluation/phase29_20261128T123614Z/run_manifest.json`, `data/raw/research_evaluation/phase29_20261128T123614Z/000_held_feedback_benchmark_bfs_r0.json`, `data/raw/research_evaluation/phase29_20261128T123614Z/001_held_feedback_benchmark_evidence_feedback_r0.json`, `data/raw/research_evaluation/feedback_round1_20261128/feedback_five.json`, `data/raw/research_evaluation/feedback_round1_20261128/validation_five.json`.

## T05. Controlled browser validation

**Caption.** One procedure targets one API and ordered action path. Each repetition opens fresh contexts for full path, prefix-only and no-action conditions. A positive means the exact API was recorded in the condition's defined scoring window. Only complete repetitions contribute to the positive-condition denominators. Association under controlled replay leaves fingerprinting intent undetermined. RQ2, RQ3 and RQ4, claims RQ2-02, RQ2-04, RQ2-05, RQ3-06, RQ4-02, RQ4-03 and PROV-01. [F02](figures/02_validation_protocol.svg)

### T05a. Research-store targets

BFS, seed 42, caps 3/24/16, 200-action cap. The assessment in every target row is reproducible action association. The API names abbreviate `HTMLCanvasElement.prototype.toDataURL`, `CanvasRenderingContext2D.prototype.getImageData` and `WebGLRenderingContext.prototype.getParameter`, respectively.

| Target or run | Procedures | Complete / requested repetitions | Complete / planned conditions | Positive full, prefix, no action |
| --- | --- | --- | --- | --- |
| `toDataURL` after `openProducts` then `openComparison` | 1 | 5/5 | 15/15 | 5/5, 0/5, 0/5 |
| `getImageData` after `openGallery` then `openDrawingDemo` | 1 | 5/5 | 15/15 | 5/5, 0/5, 0/5 |
| `getParameter` after `openProducts` then `openViewer` then `activateViewer` | 1 | 5/5 | 15/15 | 5/5, 0/5, 0/5 |

Total: 3 procedures, 15/15 repetitions and 45/45 individual conditions. G15, G16.

Sources `data/raw/research_evaluation/phase29_20261128T123305Z/run_manifest.json`, `data/raw/research_evaluation/phase29_20261128T123305Z/000_validation_000.json`, `data/raw/research_evaluation/phase29_20261128T123305Z/000_validation_001.json`, `data/raw/research_evaluation/phase29_20261128T123305Z/000_validation_002.json`.

### T05b. Later measured A-D ablation

One run per arm on dynamic-panels, seed 42, caps 2/20/6, 120-action cap, one replay slot. All four procedures targeted `HTMLCanvasElement.prototype.toDataURL` after `tab:Specifications` then `details:Technical Information`. Every arm recorded reproducible action association.

| Target or run | Procedures | Complete / requested repetitions | Complete / planned conditions | Positive full, prefix, no action |
| --- | --- | --- | --- | --- |
| A deterministic | 1 | 5/5 | 15/15 | 5/5, 0/5, 0/5 |
| B Qwen Exploration | 1 | 5/5 | 15/15 | 5/5, 0/5, 0/5 |
| C Qwen Analysis | 1 | 5/5 | 15/15 | 5/5, 0/5, 0/5 |
| D Qwen Planning | 1 | 5/5 | 15/15 | 5/5, 0/5, 0/5 |

G17-G19 and G23 apply to ablation provenance and interval boundaries. See T08f for the recorded costs.

Sources `data/raw/orchestrator/ablation_20261128T123832Z/A_deterministic/validation_plans.validation-finding-fc06d5135ad8e8b27f90.json`, `data/raw/orchestrator/ablation_20261128T123832Z/B_ai_exploration/validation_plans.validation-finding-ae88c595efbb0a412c2d.json`, `data/raw/orchestrator/ablation_20261128T123832Z/C_ai_analysis/validation_plans.validation-finding-03d230a4ad48dc27ccae.json`, `data/raw/orchestrator/ablation_20261128T123832Z/D_ai_validation_planning/validation_plans.validation-finding-7028f1fb8555734c91c9.json`. Child pipeline reports are identified in T08f.

### T05c. Historical Phase 30 controlled runs

Both runs used BFS on dynamic-panels, seed 42, caps 2/20/10, 120-action cap and one replay slot. Both tested the same API and path as T05b and recorded reproducible action association.

| Target or run | Procedures | Complete / requested repetitions | Complete / planned conditions | Positive full, prefix, no action |
| --- | --- | --- | --- | --- |
| Project virtual environment | 1 | 5/5 | 15/15 | 5/5, 0/5, 0/5 |
| Documented fresh temporary environment | 1 | 5/5 | 15/15 | 5/5, 0/5, 0/5 |

These are two separate controlled runs on the same fixture. Evidence for the second environment is documentary. Installation, browser build and independent external replication were not verified. The local smoke test is outside historical replay totals and T08g. G24-G28.

Sources `data/raw/phase30_reproduction_20261128T134735Z/pipeline_report.json`, `data/raw/phase30_reproduction_20261128T134735Z/validation_plans.validation-finding-2dfa85e66d989fe555b8.json`, `data/raw/phase30_clean_reproduction_20261128T134956Z/pipeline_report.json`, `data/raw/phase30_clean_reproduction_20261128T134956Z/validation_plans.validation-finding-a035d3da2703133a5f42.json`.

## T06. Behavior analysis on authored v1.3 cases

**Caption.** The held-out cohort contains 24 cases, eight per class. One original Qwen request per case supplies both raw and guarded views. The six reused development outputs are outside this cohort. Supported cases have likely benign or potentially fingerprinting-related ground truth. The guard increased authored-case accuracy while reducing substantive coverage. All six accepted proposals matched the authored potentially fingerprinting-related class. Performance is specific to these constructed cases. RQ3, claims RQ3-01 and RQ3-02. G07-G10. [F05](figures/05_agent2_classification.svg)

### T06a. Correctness, abstention and coverage

| Metric and denominator | Baseline | Raw Qwen | Guarded |
| --- | --- | --- | --- |
| Correct / all cases | 8/24 (33.33%) | 8/24 (33.33%) | 14/24 (58.33%) |
| Macro F1 | 0.1667 | 0.1905 | 0.4908 |
| Correct benign / benign cases | 0/8 | 0/8 | 0/8 |
| Correct abstentions / insufficient cases | 8/8 | 0/8 | 8/8 |
| Incorrect abstentions / supported cases | 16/16 | 4/16 | 10/16 |
| Substantive predictions / supported cases | 0/16 | 12/16 | 6/16 |
| Unsupported substantive predictions / insufficient cases | 0/8 | 8/8 | 0/8 |
| Correct / all substantive predictions | Undefined (0 predictions) | 8/20 | 6/6 |

### T06b. Per-class precision, recall and F1

Each cell is precision / recall / F1 on the 0-1 scale. Each true class has eight cases. The scorer uses zero when a class has no predicted positives.

| Class | Baseline | Raw Qwen | Guarded |
| --- | --- | --- | --- |
| Likely benign | 0.0000 / 0.0000 / 0.0000 | 0.0000 / 0.0000 / 0.0000 | 0.0000 / 0.0000 / 0.0000 |
| Potentially fingerprinting-related | 0.0000 / 0.0000 / 0.0000 | 0.4000 / 1.0000 / 0.5714 | 1.0000 / 0.7500 / 0.8571 |
| Insufficient evidence | 0.3333 / 1.0000 / 0.5000 | 0.0000 / 0.0000 / 0.0000 | 0.4444 / 1.0000 / 0.6154 |

### T06c. Complete confusion matrices

Each cell lists predicted counts in this order: likely benign / potentially fingerprinting-related / insufficient evidence / unavailable. Rows are actual labels.

| Actual class | Baseline | Raw Qwen | Guarded |
| --- | --- | --- | --- |
| Likely benign | 0 / 0 / 8 / 0 | 0 / 4 / 4 / 0 | 0 / 0 / 8 / 0 |
| Potentially fingerprinting-related | 0 / 0 / 8 / 0 | 0 / 8 / 0 / 0 | 0 / 6 / 2 / 0 |
| Insufficient evidence | 0 / 0 / 8 / 0 | 0 / 8 / 0 / 0 | 0 / 0 / 8 / 0 |

### T06d. Proposal outcomes within one request cohort

| Outcome | Requests / 24 | Recorded reason categories |
| --- | --- | --- |
| Parsed | 24/24 | N/A |
| Contract valid | 17/24 | N/A |
| Guard accepted | 6/24 | N/A |
| Deterministic fallback | 18/24 | N/A |
| Contract rejection | 7/24 | 2 invalid contract fields, 5 contract or response rejected |
| Sufficiency rejection | 11/24 | 11 missing fingerprinting context |

Acceptance checks structure and cited evidence sufficiency. Baseline substantive accuracy is undefined because baseline emitted zero substantive predictions. No additional inference cohort is represented by the guarded view.

Sources `data/benchmarks/behavior_analysis/benchmark_v1_3.json`, `data/raw/behavior_analysis/evaluation/held_out_v1_3_20261128.json`, `data/raw/behavior_analysis/evaluation/held_out_proposals_v1_3_20261128.json`, `data/raw/behavior_analysis/evaluation/held_out_annotations_v1_3_20261128.json`, `data/raw/behavior_analysis/evaluation/held_out_metrics_v1_3_20261128.json`. Per-class and confusion-matrix data also appear under agent2_classification in figure_data.json.

## T07. Validation planning decisions and deterministic fallback

**Caption.** Agent 3 v1.0 compares four views on 8 development and 16 held-out authored cases. The model views reuse the original Qwen requests. Eligible selection uses the eligible-case denominator before case-order budget truncation. Exact non-run decisions use the expected non-run denominator. RQ3 and RQ4, claims RQ3-04, RQ3-07 and RQ4-05. G08, G11-G14. [F06](figures/06_agent3_planning.svg)

### T07a. Corrected decision results

| Split | View | Correct / all | Exact / expected non-run | Selected / eligible |
| --- | --- | --- | --- | --- |
| Development | Fixed policy | 8/8 | 5/5 | 3/3 |
| Development | Deterministic baseline | 8/8 | 5/5 | 3/3 |
| Development | Raw Qwen | 3/8 | 0/5 | 3/3 |
| Development | Guarded | 8/8 | 5/5 | 3/3 |
| Held out | Fixed policy | 16/16 | 10/10 | 6/6 |
| Held out | Deterministic baseline | 16/16 | 10/10 | 6/6 |
| Held out | Raw Qwen | 10/16 | 4/10 | 6/6 |
| Held out | Guarded | 16/16 | 10/10 | 6/6 |

### T07b. Model proposal outcomes and recorded rejection reasons

| Outcome and denominator | Development | Held out |
| --- | --- | --- |
| Parsed / requests | 8/8 | 16/16 |
| Accepted / requests | 0/8 | 0/16 |
| Deterministic fallback / requests | 8/8 | 16/16 |
| Raw ineligible or over-budget / raw run proposals | 4/7 | 5/11 |
| Invalid limitations | 3/8 | 7/16 |
| Finding is not eligible for validation | 4/8 | 4/16 |
| Non-execution decisions must not request a validation procedure | 1/8 | 5/16 |

Reason-code correction treats two held-out incomplete-trace cases as deferrals, raising baseline and guarded correctness from 14/16 to 16/16. The development missed-positive correction excludes an already-validated case. Original model responses and benchmark labels were reused with zero new requests. All guarded correctness comes from deterministic fallback.

### T07c. Held-out equal-budget simulation

| Simulated measure | Result for each view |
| --- | --- |
| Procedures selected under case-order cap | 4/4 |
| Positive / negative / inconclusive selected | 2 / 1 / 1 |
| Modeled conditions | 60 |
| Estimated clicks | 60 |
| Unselected positive specifications | 3 |
| Budget-ineligible among unselected positive specifications | 1 |

Selection depends on case order. These values describe a simulation from fixture specifications. No benchmark proposal ran in a browser.

Sources `data/benchmarks/validation_agent/benchmark_v1.json`, `data/raw/validation_agent/evaluation/development_qwen_20261128.json`, `data/raw/validation_agent/evaluation/development_qwen_finalmetrics_20261128.json`, `data/raw/validation_agent/evaluation/held_out_qwen_20261128.json`, `data/raw/validation_agent/evaluation/held_out_qwen_finalmetrics_20261128.json`, `scripts/evaluate_validation_agent.py`.

## T08. Computational costs and measurement boundaries

**Caption.** Within each comparison, use the same elapsed-time boundary. Manifest wall time, internal pipeline elapsed time, outer wrapper time, sums of sequential recorded durations and model request latency measure different intervals. Request latencies may include endpoint overhead and are shown separately from enclosing intervals. RQ1, RQ2, RQ3 and RQ4, claims RQ1-05, RQ1-06, RQ2-04, RQ3-02, RQ3-04, RQ4-01 through RQ4-03 and RQ4-05. Configurations repeat T04-T07. Discrepancies are identified by group.

### T08a. Matched cap-4 manifest wall time

One run per arm, seed 42, caps 3/24/4, no replay. Use manifest records[].wall_seconds. Request time and tokens sum the original agent_decisions entries.

| Arm | Transitions | Wall (s) | Calls / accepted | Request sum (s) | Prompt / completion tokens |
| --- | --- | --- | --- | --- | --- |
| BFS | 3 | 7.02 | 0 / 0 | N/A | N/A |
| Qwen | 5 | 49.64 | 4 / 4 | 41.51 | 1,176 / 111 |

Accepted outputs are frontier choices. G04, G23.

Sources `data/raw/research_evaluation/phase29_20261128T123715Z/run_manifest.json`, `data/raw/research_evaluation/phase29_20261128T123715Z/001_held_feedback_benchmark_agent_r0.json`.

### T08b. Cap-16 feedback comparison wall time

One pair, seed 42, caps 3/24/16. Use manifest records[].wall_seconds. Both arms used zero model calls and executed no replay. Request time, accepted model proposals and tokens are N/A.

| Arm | Transitions | Comparison wall (s) |
| --- | --- | --- |
| BFS | 26 | 22.43 |
| Evidence feedback | 26 | 21.87 |

The clock excludes prior evidence acquisition and validation. G05, G20.

Sources `data/raw/research_evaluation/phase29_20261128T123614Z/run_manifest.json`, `data/raw/research_evaluation/feedback_round1_20261128/feedback_five.json`, `data/raw/research_evaluation/feedback_round1_20261128/validation_five.json`.

### T08c. Research-store combined recorded duration

Seed 42, BFS, caps 3/24/16. One crawl and three procedures, zero model calls. Request seconds, accepted model outputs and tokens are N/A.

| Component | Browser actions | Recorded duration (s) |
| --- | --- | --- |
| Crawl transitions | 24 | 19.54 |
| Replay clicks for `toDataURL` | 15 | 22.63 |
| Replay clicks for `getImageData` | 15 | 22.25 |
| Replay clicks for `getParameter` | 25 | 25.90 |
| Combined | 79 | 90.33 |

Sum records[0].wall_seconds and its validation_results[].wall_seconds. The combined row sums unrounded inputs. G15, G16.

Sources `data/raw/research_evaluation/phase29_20261128T123305Z/run_manifest.json`, `data/raw/research_evaluation/phase29_20261128T123305Z/scored_results.json`.

### T08d. Agent 2 request resources

Twenty-four held-out original Qwen requests, as in T06. Sum recorded proposal execution latency and token usage. Browser actions are N/A.

| Requests | Accepted | Request sum (s) | Prompt tokens | Completion tokens |
| --- | --- | --- | --- | --- |
| 24 | 6 | 518.27 | 11,073 | 6,903 |

Raw and guarded views share these requests. G08, G09.

Sources `data/raw/behavior_analysis/evaluation/held_out_proposals_v1_3_20261128.json`, `data/raw/behavior_analysis/evaluation/held_out_metrics_v1_3_20261128.json`.

### T08e. Agent 3 original request aggregates

Development and held-out authored splits as in T07. Use the original llm_runtime mean and token totals. Per-request values and token-field coverage are unavailable. Browser actions are N/A.

| Split | Calls / accepted | Mean request (s) | Prompt tokens | Completion tokens |
| --- | --- | --- | --- | --- |
| Development | 8 / 0 | 15.58 | 3,352 | 1,392 |
| Held out | 16 / 0 | 15.43 | 6,794 | 3,141 |

Corrected decision results reuse these calls. A cost per accepted proposal is undefined. G11, G14.

Sources `data/raw/validation_agent/evaluation/development_qwen_20261128.json`, `data/raw/validation_agent/evaluation/held_out_qwen_20261128.json`.

### T08f. Later measured A-D ablation

Dynamic-panels, one run per arm, seed 42, caps 2/20/6, 120-action cap, one replay slot. Each arm recorded 8 crawl transitions and 15 replay clicks. The primary timing field is the child pipeline_report.json elapsed_seconds. Wrapper wall time is the separately saved ablation_summary.json runs[arm].wall_time_seconds.

| Arm | Actions | Pipeline elapsed (s) | Wrapper wall (s) | Calls / accepted |
| --- | --- | --- | --- | --- |
| A deterministic | 23 | 36.17 | 36.23 | 0 / 0 |
| B Qwen Exploration | 23 | 60.38 | 60.45 | 6 / 6 |
| C Qwen Analysis | 23 | 62.76 | 62.80 | 1 / 0 |
| D Qwen Planning | 23 | 56.28 | 56.32 | 1 / 0 |

| Arm | Request sum (s) | Prompt tokens | Completion tokens |
| --- | --- | --- | --- |
| A deterministic | N/A | N/A | N/A |
| B Qwen Exploration | 25.93 | 1,498 | 199 |
| C Qwen Analysis | 27.87 | 547 | 319 |
| D Qwen Planning | 21.79 | 483 | 234 |

All arms had the same recorded browser-action counts and observed association yield. Total computational work differed because of optional model requests. Analysis and Planning each used deterministic fallback. Request fields come from B crawl decisions, C annotation execution, and D plan model execution. Earlier reconstructed A-D timings remain outside this comparison. Complete stage-duration series are unavailable. G17-G19, G23.

Sources `data/raw/orchestrator/ablation_20261128T123832Z/A_deterministic/pipeline_report.json`, `data/raw/orchestrator/ablation_20261128T123832Z/B_ai_exploration/pipeline_report.json`, `data/raw/orchestrator/ablation_20261128T123832Z/C_ai_analysis/pipeline_report.json`, `data/raw/orchestrator/ablation_20261128T123832Z/D_ai_validation_planning/pipeline_report.json`, `data/raw/orchestrator/ablation_20261128T123832Z/ablation_summary.json`, `data/raw/orchestrator/ablation_20261128T123832Z/B_ai_exploration/crawl.json`, `data/raw/orchestrator/ablation_20261128T123832Z/C_ai_analysis/analysis_annotations.json`, `data/raw/orchestrator/ablation_20261128T123832Z/D_ai_validation_planning/validation_plans.json`.

### T08g. Historical Phase 30 pipeline elapsed time

Same controlled fixture and configurations as T05c. Use pipeline_report.json elapsed_seconds. Browser actions sum crawl transitions and replay clicks. Model calls were zero. Accepted model outputs, request seconds and tokens are N/A.

| Run | Crawl transitions | Replay clicks | Actions | Pipeline elapsed (s) |
| --- | --- | --- | --- | --- |
| Project virtual environment | 12 | 15 | 27 | 37.08 |
| Documented fresh temporary environment | 12 | 15 | 27 | 37.02 |

The local smoke test is excluded. G24-G28.

Sources `data/raw/phase30_reproduction_20261128T134735Z/pipeline_report.json`, `data/raw/phase30_clean_reproduction_20261128T134956Z/pipeline_report.json`.

## T09. Research limitations and unresolved evidence gaps

**Caption.** Scope limits and open provenance questions for RQ1-RQ5. Claim IDs and discrepancy references identify the affected conclusions. This interpretive table has no pooled sample denominator.

| Topic | Supported qualification or unresolved gap | References |
| --- | --- | --- |
| Fixture scope and interpretation | Controlled fixtures and selected Canvas and WebGL methods support local observation and replay. Fingerprinting intent, public-web detection accuracy and website prevalence remain undetermined. | RQ1-07, RQ2-05, RQ3-07 |
| Exact-tuple scoring | The overlay miss is an exact-path mismatch despite observed Canvas activity. Empty-path initial load and destination navigation load use separate scoring contexts. | RQ1-02, RQ2-01, G01, G03 |
| Small comparisons and reused targets | Single-run pairs, one run per held-out route and strategy, repeats on one fixture, and selected Agent 1 frontiers bound inference. Mixed-budget aggregation supports no general ranking or general AI superiority. | RQ1-04 to RQ1-07, RQ5-01, RQ5-02, RQ5-04, G04-G06, G29 |
| Historical source and benchmark provenance | The current frozen benchmark reproduces recorded scoring. Exact pre-run benchmark bytes and historical working-tree contents are unresolved. | RQ1-01, RQ1-02, PROV-02, G02 |
| Authored benchmarks and exposure | Classification and planning outcomes concern authored examples. Earlier Agent 2 benchmarks had label-correlated identifiers, exposure or reused labels. Final held-out v1.3 is reported separately from those versions and reused development outputs. | RQ3-01, RQ3-04, G07 |
| Behavior analysis guard | Guarding reduces unsupported substantive predictions but abstains on more supported cases. All views had 0/8 correct benign classifications. Structural and evidence-sufficiency acceptance alone leaves semantic validity unresolved outside the authored cohort. | RQ3-01, RQ3-02, G09, G10 |
| Planning and fallback | The benchmark rejected all Qwen plans. Deterministic fallback accounts for guarded correctness, and modeled selection outcomes depend on case order and budget eligibility. | RQ3-04, RQ3-07, G11-G13 |
| Missing model details | Complete rejected response objects are unavailable. Agent 3 saves aggregates, leaving per-call costs and token-field completeness unresolved. | RQ3-02, RQ3-04, RQ4-05, G08, G14 |
| Timing provenance | Earlier A-D end-to-end timing is reconstruction-qualified. Later wrapper and internal elapsed clocks differ. A complete per-stage series and the detailed failure diagnostic for the first optional run are unavailable. | RQ4-03, RQ4-04, G17, G18, G21, G23 |
| Historical reproduction and environment | Two controlled runs on the same fixture establish repeatability under the recorded protocol. Fresh environment setup is documented for one run. Exact setup, historical checkout and browser-build provenance remain unresolved. Independent external replication was not established. | RQ2-04, PROV-01, PROV-02, G24-G28 |

Sources for individual qualifications are indexed by claim and discrepancy ID, with the archived run registry in the snapshot. [Claim ledger](../final_scientific_claims.md) / [G01-G29 register](../final_scientific_discrepancies.md) / [Research snapshot](../final_research_snapshot.md)
