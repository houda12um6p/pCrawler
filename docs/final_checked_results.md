# pCrawler checked scientific results

These are the canonical numerical selections from the accepted Step 31.1.4 audit. Historical raw evidence is preserved locally under Git-ignored `data/raw/`. Use [the claim ledger](final_scientific_claims.md) for wording and [the discrepancy register](final_scientific_discrepancies.md) for qualifications. Baseline, raw and guarded views of one model run share its requests. Tables use separate experimental units. Bare artifact filenames in a source cell belong to the directory of the preceding full path.

## Exploration benchmark

The crawl-facing `data/benchmarks/pcrawler_research/manifest.json` and evaluation-only `data/benchmarks/pcrawler_research/ground_truth.json` both declare v1.0. Counting scenarios and distinct API, ordered path and context tuples gives three development routes with four targets and seven held-out routes with 14 targets. In the table, `toDataURL`, `getImageData` and `getParameter` denote the Canvas element, Canvas 2D context and WebGL rendering context methods respectively. Caps are depth / states / expansions.

| Split | Scenario ID | Targets | API and path requirement | Caps |
| --- | --- | ---: | --- | --- |
| Development | `dev_dynamic_panels` | 1 | `toDataURL` after Specifications tab and Technical Information details | 2 / 20 / 10 |
| Development | `dev_dialog_flow` | 1 | `toDataURL` after preview and technical-details button | 2 / 20 / 8 |
| Development | `dev_validator_portability` | 2 | Initial-load `getImageData` and action-associated `toDataURL` after opening the validator panel and running Canvas | 2 / 20 / 8 |
| Held out | `held_research_store` | 3 | `toDataURL` in product comparison, `getImageData` in gallery drawing, `getParameter` in the product viewer | 3 / 24 / 16 |
| Held out | `held_feedback_benchmark` | 5 | Catalog and deeper Catalog comparison `getImageData`, Studio and Help diagnostics `toDataURL`, Studio export `getParameter` | 3 / 24 / 16 |
| Held out | `held_branching` | 1 | `toDataURL` after browsing products and opening comparison | 2 / 20 / 10 |
| Held out | `held_overlay_flow` | 1 | Frozen label `toDataURL` at `["runOverlayCanvas"]` | 2 / 20 / 10 |
| Held out | `held_validator_navigation` | 1 | Destination-document load `toDataURL` after the navigation link | 2 / 20 / 8 |
| Held out | `held_journey` | 1 | `toDataURL` after opening product and comparison | 2 / 20 / 8 |
| Held out | `held_attribution` | 2 | `toDataURL` at `openPanel` and `getImageData` at `openPanel` then `openAnalysis` | 2 / 20 / 8 |

**Caption qualification.** Exact action strings and target contexts are defined by the ground-truth file. Labels describe constructed fixture expectations. They do not estimate website prevalence or behavior purpose.

### Held-out discovery

Source directory `data/raw/research_evaluation/phase29_20261128T122129Z/`. The numbered crawls are identified by `run_manifest.json` -> `records[].artifact`. Independent scoring intersected deduplicated observed tuples with the frozen targets, reproducing `scored_results.json` and `strategy_summary.csv`. See `scripts/score_research_evaluation.py` -> `score_record()` and `score_directory()`.

| Route and crawl indices | BFS | Random | Novelty | FP-Guided |
| --- | ---: | ---: | ---: | ---: |
| Research-store, 000-003 | 3/3 | 3/3 | 3/3 | 3/3 |
| Feedback-benchmark, 004-007 | 2/5 | 3/5 | 2/5 | 2/5 |
| Branching, 008-011 | 1/1 | 1/1 | 1/1 | 1/1 |
| Overlay-flow, 012-015 | 0/1 | 0/1 | 0/1 | 0/1 |
| Validator-navigation, 016-019 | 1/1 | 1/1 | 1/1 | 1/1 |
| Journey, 020-023 | 1/1 | 1/1 | 1/1 | 1/1 |
| Attribution, 024-027 | 2/2 | 2/2 | 2/2 | 2/2 |
| **Matched / eligible** | **10/14** | **11/14** | **10/14** | **10/14** |
| Missed | 4 | 3 | 4 | 4 |
| Discovery (%) | 71.4286 | 78.5714 | 71.4286 | 71.4286 |
| Mean of seven route recalls (%) | 77.1429 | 80.0000 | 77.1429 | 77.1429 |
| Total browser transitions | 79 | 80 | 79 | 79 |
| Mean manifest wall time (s) | 9.72 | 9.25 | 9.33 | 9.19 |

The last two rows sum `browser_transitions` and average `wall_seconds` over seven manifest records per strategy. Random's extra match was deeper Catalog comparison `getImageData`. All strategies missed Help diagnostics and Studio export.

**Caption qualification.** One run per route and strategy, seed 42, with matched caps within route. Validator-navigation is a load observation. All four overlay runs observed Canvas after a dialog dismissal followed by the Canvas action. The frozen one-step tuple scored zero in each run. See G01-G02.

### Development correction and repeated research-store

| Group and exact source | Configuration and denominator | Verified result |
| --- | --- | --- |
| `data/raw/research_evaluation/phase29_20261128T121938Z/` -> `run_manifest.json`, `002_dev_validator_portability_bfs_r0.json`, `scored_results_pre_correction.json`, `strategy_summary_pre_correction.csv`, `scored_results.json`, `strategy_summary.csv` | BFS, seed 42, one crawl on each development route, four target opportunities | Preliminary **3/4**, corrected **4/4**. The saved empty-path Canvas 2D `getImageData` event makes validator-portability **1/2 to 2/2** under the initial-load rule. |
| `data/raw/research_evaluation/phase29_20261128T122617Z/` -> `run_manifest.json`, numbered crawls 000-019, `scored_results.json`, `strategy_summary.csv` | Four strategies, five repeats each, seeds 42-46, depth 3, state cap 24, expansion cap 16 | **20/20 completed**, **3/3 per crawl**, **15/15 per strategy**. Each used 14 expansions and 24 transitions. Mean manifest wall times were 19.27, 20.07, 19.69 and 19.57 s for BFS, Random, Novelty and FP-Guided. |

**Caption qualification.** The development result audits scoring. The repeat denominator revisits three distinct targets and shows saturation on one fixture. Neither group adds independent held-out routes. See G03.

### Matched Qwen/BFS and evidence feedback

Source for the cap-4 comparison is `data/raw/research_evaluation/phase29_20261128T123715Z/`, specifically `run_manifest.json`, `000_held_feedback_benchmark_bfs_r0.json`, and `001_held_feedback_benchmark_agent_r0.json`. Context is action-associated. Discovery was recomputed using the frozen tuples. Times use `records[].wall_seconds`. Model costs sum the original `agent_decisions[]` request durations and returned usage.

| Cap-4 arm | Exact matched target | Matched / eligible | Expansions / transitions | Wall time (s) | Calls / accepted | Request time (s) | Prompt / completion tokens |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| BFS | `getImageData` at `openCatalog` | 1/5 | 4 / 3 | 7.015243986 | 0 / 0 | Inapplicable | Inapplicable |
| Qwen | `toDataURL` at `openStudio` | 1/5 | 4 / 5 | 49.637289673 | 4 / 4 | 41.506847 | 1,176 / 111 |

The unrounded difference is 42.622045687 s and the ratio is 7.075632690. **Caption qualification.** One browser run per arm, seed 42, depth 3 and state cap 24. Equal expansion caps, different actual transitions, different matched targets, and no executed validation. Request latency includes endpoint overhead. See G04.

Source for feedback is `data/raw/research_evaluation/phase29_20261128T123614Z/` -> `run_manifest.json`, `000_held_feedback_benchmark_bfs_r0.json`, `001_held_feedback_benchmark_evidence_feedback_r0.json`. The manifest links `data/raw/research_evaluation/feedback_round1_20261128/feedback_five.json`, supported by `crawl.json`, `evidence_five.json` and `validation_five.json` in that acquisition directory.

| Cap-16 arm | Matched / eligible | Matched targets | Expansions / transitions | Positive-priority selections | Wall time (s) |
| --- | ---: | --- | ---: | ---: | ---: |
| BFS | 2/5 | Catalog and Studio | 16 / 26 | Inapplicable | 22.426196 |
| Evidence feedback | 2/5 | Catalog and Studio | 16 / 26 | 3/16 | 21.865849 |

Positive priority counts selections with `priority_score > 0`. Feedback chose Account, Help and Studio before Catalog, moving Catalog from second to fifth overall. The acquisition validator establishes **5/5 full-path, 0/5 prefix and 0/5 no-action** positives for Catalog. **Caption qualification.** One pair, seed 42, depth 3, state cap 24, no model and no new replay during the comparison. Acquisition work is outside the table's elapsed times. See G05 and G20.

### Agent 1 candidate ordering

From `data/raw/agent_order_bias_initial/decisions.json` and `data/raw/agent_order_bias/decisions.json`, group by snapshot and permutation, compare `selected_original_path` within each two-request pair, and sum request records. Each directory's `decisions.csv` and `summary.json` provide cross-checks.

| Batch | Valid / attempted | Original versus reverse path differences | Same-order agreements | Request latency sum (s) | Prompt / completion tokens |
| --- | ---: | ---: | ---: | ---: | ---: |
| Initial | 24/24 | 3/3 snapshots | 10/12 pairs | 116.9660 | 7,896 / 762 |
| Final | 24/24 | 3/3 snapshots | 10/12 pairs | 62.5416 | 7,896 / 781 |

**Caption qualification.** Qwen 2.5 3B made live requests on saved candidate lists. Each batch used three selected snapshots, four presentation orders and two requests per order. No chosen path was replayed as part of these tests. The third snapshot differs across batches. The counts do not establish a universal position preference. See G06.

## Agent 2 classification and guard

Freeze `data/benchmarks/behavior_analysis/benchmark_v1_3.json`. Join by case ID to the four files in `data/raw/behavior_analysis/evaluation/`: `held_out_v1_3_20261128.json`, `held_out_proposals_v1_3_20261128.json`, `held_out_annotations_v1_3_20261128.json` and `held_out_metrics_v1_3_20261128.json`. Recomputed from all 24 cases with one original `qwen2.5:3b` request per case. Use `scripts/evaluate_behavior_analysis.py` -> `score_cases()` and `evaluate()`: full-cohort accuracy, equal-weight mean of the three class F1 values, and separate abstention and coverage denominators.

| Actual label | Baseline predictions | Raw predictions | Guarded predictions |
| --- | ---: | ---: | ---: |
| Likely benign | 0 / 0 / 8 / 0 | 0 / 4 / 4 / 0 | 0 / 0 / 8 / 0 |
| Potentially fingerprinting-related | 0 / 0 / 8 / 0 | 0 / 8 / 0 / 0 | 0 / 6 / 2 / 0 |
| Insufficient evidence | 0 / 0 / 8 / 0 | 0 / 8 / 0 / 0 | 0 / 0 / 8 / 0 |

Prediction order is benign / potentially fingerprinting-related / insufficient / unavailable. Each row contains eight authored cases.

| Metric | Baseline | Raw | Guarded |
| --- | ---: | ---: | ---: |
| Correct / all | 8/24 | 8/24 | 14/24 |
| Macro F1 | 0.1667 | 0.1905 | 0.4908 |
| Correct abstentions / insufficient cases | 8/8 | 0/8 | 8/8 |
| Incorrect abstentions / supported cases | 16/16 | 4/16 | 10/16 |
| Substantive predictions / supported cases | 0/16 | 12/16 | 6/16 |
| Unsupported substantive predictions / insufficient cases | 0/8 | 8/8 | 0/8 |
| Correct / all substantive predictions | Undefined | 8/20 | 6/6 |

Saved execution flags yield **24 parsed, 17 contract-valid, 6 guard-accepted, 18 fallbacks**, comprising seven contract and 11 sufficiency rejections. All six accepted proposals match authored fingerprinting-related labels. Correct benign decisions were 0/8. Request measurements from the proposal execution fields sum to 518.2665 s and 11,073 prompt / 6,903 completion tokens.

**Caption qualification.** Constructed cases with eight examples per label, one inference cohort shared by raw and guarded views, and six reused development outputs outside this held-out denominator. Guard acceptance checks structure and citations. It does not independently establish semantic truth. See G07-G10.

## Agent 3 planning and fallback

Use `data/benchmarks/validation_agent/benchmark_v1.json` and `data/raw/validation_agent/evaluation/` -> `development_qwen_20261128.json`, `held_out_qwen_20261128.json`, `development_qwen_finalmetrics_20261128.json` and `held_out_qwen_finalmetrics_20261128.json`. Recompute exact label correctness from the frozen cases and original `cases[]` decisions. The deterministic plan and `scripts/evaluate_validation_agent.py` -> `decision_metrics()` reproduce the canonical corrected results.

| Split | Fixed policy / baseline correct | Raw correct | Guarded correct | Parsed / accepted / fallback | Raw ineligible or over-budget / all run proposals | Raw / guarded exact non-run decisions |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Development | 8/8 each | 3/8 | 8/8 | 8 / 0 / 8 | 4/7 | 0/5 / 5/5 |
| Held out | 16/16 each | 10/16 | 16/16 | 16 / 0 / 16 | 5/11 | 4/10 / 10/10 |

| Recorded rejection | Development | Held out |
| --- | ---: | ---: |
| Invalid limitations | 3 | 7 |
| Finding is not eligible for validation | 4 | 4 |
| Non-execution decision requests procedure | 1 | 5 |

All 24 parsed proposals were invalid and fell back. Under the held-out cap of four, every view selects cases `heldout-09` through `heldout-12` in case order: two positive, one negative and one inconclusive fixture-spec outcome. This represents **60 modeled conditions and 60 estimated clicks**, with **three unselected positive specifications including one budget-ineligible case**. Original `llm_runtime` fields record mean request times of 15.5804 s across eight development calls and 15.4301 s across 16 held-out calls, with prompt/completion totals 3,352/1,392 and 6,794/3,141.

**Caption qualification.** Authored planning cases. Equal-budget selection is a simulation. No benchmark plan was executed. The corrected results reuse original proposals and resources with zero additional requests. All guarded correctness comes from the deterministic baseline. Agent 3 per-call cost records are unavailable. See G08 and G11-G14.

## Controlled validation

For each validator below, count complete repetitions and re-filter full-path final-action events, prefix control-interval events, and no-action initial plus observation-window events by exact target API. The execution unit is one procedure per target. In these records each procedure completes five repetitions, each with three conditions. All rows below have assessment `reproducible_action_associated`.

| Exact validator source | Target | Full / prefix / no-action positive conditions | Complete individual conditions | Replay clicks |
| --- | --- | ---: | ---: | ---: |
| `data/raw/research_evaluation/phase29_20261128T123305Z/000_validation_000.json` | Research-store `toDataURL`, product comparison | 5/5, 0/5, 0/5 | 15/15 | 15 |
| `data/raw/research_evaluation/phase29_20261128T123305Z/000_validation_001.json` | Research-store `getImageData`, gallery drawing | 5/5, 0/5, 0/5 | 15/15 | 15 |
| `data/raw/research_evaluation/phase29_20261128T123305Z/000_validation_002.json` | Research-store `getParameter`, product viewer | 5/5, 0/5, 0/5 | 15/15 | 25 |
| `data/raw/validation_agent/attribution_end_to_end_20261128.validation-finding-f0dbff4ea3e1fc0bed7f.json` | Attribution `toDataURL` at `openPanel`, deterministic fallback | 5/5, 0/5, 0/5 | 15/15 | 5 |
| `data/raw/orchestrator/phase28_demo_20261128/validation_plans.validation-finding-dab3d425e3732c72e4a2.json` | Dynamic-panels `toDataURL` after Specifications and Technical Information | 5/5, 0/5, 0/5 | 15/15 | 15 |

The research-store `run_manifest.json` records one BFS crawl at seed 42, cap 16, 24 crawl transitions and three procedures. The 55 replay clicks give **79 total actions**. Summing `records[0].wall_seconds` and the three `validation_results[].wall_seconds` gives **90.325191 s**, matching the canonical score. The Phase 28 `pipeline_report.json` records one BFS finding and baseline plan, zero model calls, **8 crawl transitions + 15 replay clicks = 23 actions**, and **28.849487 s** internal elapsed.

**Caption qualification.** Research-store totals **three procedures, 15 repetitions and 45 individual conditions**. Report each target separately. The 90.33 s is a summed duration, with a different boundary from Phase 28 pipeline elapsed. The replay shows action association under controlled conditions. See G15-G16.

## Integrated pipeline

For the later measured ablation, the source root is `data/raw/orchestrator/ablation_20261128T123832Z/`. Every row's `pipeline_report.json`, `crawl.json`, annotation, plan and linked validator show one finding, one completed procedure, 15 complete conditions, **5/5, 0/5, 0/5** and **23 actions**. Four states, six expansions and eight exploration transitions were recorded per arm. Use pipeline `elapsed_seconds`, and obtain model cost from the original crawl decisions or annotation/plan execution fields.

| Subdirectory | Active model component | Calls / accepted | Request seconds | Prompt / completion tokens | Pipeline seconds |
| --- | --- | ---: | ---: | ---: | ---: |
| `A_deterministic` | None | 0 / 0 | Inapplicable | Inapplicable | 36.17 |
| `B_ai_exploration` | Exploration | 6 / 6 | 25.9330 | 1,498 / 199 | 60.38 |
| `C_ai_analysis` | Behavior Analysis | 1 / 0 | 27.8675 | 547 / 319 | 62.76 |
| `D_ai_validation_planning` | Validation Planning | 1 / 0 | 21.7950 | 483 / 234 | 56.28 |

**Caption qualification.** Single run per arm, loopback dynamic-panels, seed 42, depth 2, state cap 20, expansion cap 6 and one validation slot. C's annotation and D's plan used deterministic fallback. The wrapper times in `ablation_summary.json` are separate. See G17-G19 and G23.

| Optional attempt and exact source | Recorded and checked outcome | Pipeline elapsed (s) |
| --- | --- | ---: |
| `data/raw/research_evaluation/full_optional_qwen_20261128T1240/pipeline_report.json` | Exploration failed with `exploration_failed:1`. Four downstream stages skipped, zero recorded actions/calls and no saved crawl. | 9.92 |
| `data/raw/research_evaluation/full_optional_qwen_20261128T1245/pipeline_report.json` and `crawl.json` | Six accepted choices out of six Exploration calls, six expansions, eight transitions, zero findings, zero downstream calls and zero procedures. | 26.19 |
| `data/raw/research_evaluation/qwen_analysis_validation_20261128T1250/pipeline_report.json` and `validation_plans.validation-finding-4504b436cb855e2b2f4c.json` | One finding, one Analysis and one Planning request, neither accepted. Two fallbacks and one deterministic procedure with **5/5, 0/5, 0/5** and **15/15 conditions**. | 85.30 |

**Caption qualification.** Separate attempts with different realized work. Successful processing of an empty finding list is distinct from discovery or classification. Both E-arm pairs are planning-only: see the supplementary records below. G20-G23 apply.

## Historical Phase 30 reproductions

Use each row's `crawl.json`, linked validator where present, `analysis_annotations.json` and `pipeline_report.json`. Both historical runs recorded the dynamic-panels `toDataURL` tuple after Specifications and Technical Information, BFS, seed 42, depth 2 and expansion cap 10. Each run had 12 crawl transitions and zero model calls.

| Source directory | Findings / procedures | Repetitions / complete conditions | Positive full / prefix / no action | Total actions | Pipeline elapsed (s) |
| --- | ---: | ---: | ---: | ---: | ---: |
| `data/raw/phase30_reproduction_20261128T134735Z/` | 1 / 1 | 5 / 15 | 5/5, 0/5, 0/5 | 27 | 37.08 |
| `data/raw/phase30_clean_reproduction_20261128T134956Z/` | 1 / 1 | 5 / 15 | 5/5, 0/5, 0/5 | 27 | 37.02 |

The historical validators are `validation_plans.validation-finding-2dfa85e66d989fe555b8.json` and `validation_plans.validation-finding-a035d3da2703133a5f42.json` respectively.

**Caption qualification.** Two historical runs on the same fixture. The second was documented as using a fresh temporary virtual environment. Setup and browser build were not independently attested. See G24-G28.

## Local smoke test

The seven JSON files under `data/raw/pipeline_20261128T155944Z/` match the external backup by name, size and SHA-256. Its crawl records BFS, seed 42, four states, eight expansions, 12 transitions and one action-associated dynamic-panels observation on the same path as the reproductions. Its pipeline and plan record zero model calls, validation disabled, and zero executed procedures, repetitions or individual conditions. This run is excluded from historical reproduction counts and timing comparisons.

## Supplementary and historical context

| Source | Checked result and interpretation |
| --- | --- |
| `data/raw/agent_baseline_pilot/runs.csv`, `summary.json`, and each `<run_id>.json` | 18/18 completed. In BFS, Random, Novelty, FP-Guided, Qwen order, cap-4 discovery sums were 1/5, 3/15, 2/5, 2/5, 3/15. Cap-8 sums were 2/5, 6/15, 2/5, 2/5, 6/15. Source labels are `fixtures/feedback_benchmark_ground_truth.json`. The pilot rule requires matching state, path, attribution and exact API sequence in the trace. Keep separate from research v1.0. |
| `data/raw/evidence_context/attribution_analysis_original_20261128.json` and `attribution_analysis_enriched_20261128.json` | Two requests per variant on the same two browser-derived findings. Each had 0/2 acceptances and 2/2 contract fallbacks. This case study has no labeled accuracy denominator. |
| `data/raw/orchestrator/ablation_20261128T113817Z/ablation_summary_final_2.json` and child pipeline and validator records | Each A-D run recorded one finding and one procedure. Overall elapsed values 28.97, 66.84, 64.74 and 49.06 s are reconstruction-qualified. Exclude from the main timing table. |
| E arms under `data/raw/orchestrator/ablation_20261128T113817Z/` and `data/raw/orchestrator/ablation_20261128T123832Z/` | Original `E_feedback_control/crawl.json` and `E_feedback_enabled/crawl.json` show identical order, zero positive priorities, one observation and eight actions per arm in each pair. Execution disabled. |
| `data/raw/research_evaluation/aggregate_20261128T131226Z.json` and `data/raw/research_evaluation/aggregate_20261128T131226Z.csv` | Descriptive sums checked against all six linked groups. BFS 35/46, Random 26/29, Novelty 25/29, FP-Guided 25/29, feedback 2/5, agent 1/5. The groups mix route sets, caps, repeated targets and timing scopes. Embedded ablation and pipeline objects do not add runs to these sums. |
