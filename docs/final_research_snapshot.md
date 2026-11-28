# pCrawler final research snapshot

## Scope and source state

This snapshot freezes the accepted Step 31.1 evidence base for the controlled browser API observation and validation study. It accompanies the [scientific claim ledger](final_scientific_claims.md), [checked results](final_checked_results.md) and [G01-G29 discrepancy register](final_scientific_discrepancies.md). Use the ledger's supported and qualified wording, the checked table denominators and the discrepancy treatments together. No new experiment was run to prepare this snapshot.

| Item | Recorded revision and scope |
| --- | --- |
| Current source | `evaluation-and-validation` at `2396602665adbda4bdbd06f41a3202455744d42c`, matching the locally fetched `origin/main` from the user's manual synchronization. The tracked tree was unchanged when this snapshot was prepared. |
| Backup source | `before-dashboard` at `83d311088f5d3ed23e43113c786a6911ac862787`. |
| Historical Phase 29 source | `11dfd17bffb74140ba985737728b8c3a8e63d39c` appears in the single-pass, repeated, validation-enabled, feedback and matched-Qwen manifests. The development manifest has no recorded revision. |
| Benchmark provenance | The recorded Phase 29 revision does not contain the tracked research benchmark files. They first appear in tracked history at `c3e709e`. The audited benchmark files reproduce the saved scores. Historical pre-run bytes and any uncommitted source changes remain unverified. |
| Other experiments | The Agent 2 artifacts record a normalized final benchmark digest. Agent 3 records the benchmark path and matching expected decisions. Neither evaluation pins the full historical code state. The integrated and reproduction reports do not independently pin the historical checkout or environment. See G02 and G24-G25. |

## Canonical benchmark inputs

Both SHA-256 columns are computed over the named benchmark file. The LF column normalizes CRLF to LF before hashing. It identifies the historical digest convention where a recorded digest is available. It does not imply a file rewrite.

| File under `data/benchmarks/` | Working-copy SHA-256 | LF-normalized SHA-256 |
| --- | --- | --- |
| `pcrawler_research/manifest.json` | `d164be34b9d41a15d4f049bc2eb95cdd4c8131bcd1e0b57dcf71a6d50028d595` | `0fc55f9ba37d10dc0ac8e03246222fbcecec84c3b1ececd1b2a226c1a25ac952` |
| `pcrawler_research/ground_truth.json` | `66cc2c82efc722df4b3fd82e51c73c014dae336653a7cbbe3586495f22b51a27` | `16c13647f27a013699c555afb21b28f90bbcb6d1d5acfa1131c7c198c91da360` |
| `behavior_analysis/benchmark_v1_3.json` | `4bc6b737eae459523df6cfde3a605828d7e3d5b3d99c885eba90e7fb28cec66f` | `afc5f9a747d929474e9c463096917f95e4f4de6a16ec01edb3a4d1af8b6f2e08` |
| `behavior_analysis/benchmark_context.json` | `736b7da0e3d6e0beb88aa378ef75c9053eab181d4b3552f47980261e8d6e3ea1` | `de1b0c2c764a2e3fd5270e435c5b1a1c345820fabf698b2fb545eb306088d23b` |
| `validation_agent/benchmark_v1.json` | `89701065a01a937ccafb6c188b06ee2dbc8e04049bd0ce79dda40bd92c1276d9` | `4183616e5031e63d33fff4154b3d1b6e348e3d896f84ec05c2f9edaac1279c99` |

Research benchmark v1.0 contains three development routes and four targets, and seven held-out routes and 14 targets. The manifest supplies routes and caps. The separate labels define exact fixture API/path/context tuples. Agent 2 v1.3 has six development and 24 held-out authored cases, with two and eight per class respectively. Six development predictions are reused. Agent 3 v1.0 has eight development and 16 held-out authored planning cases. It includes fixture-spec and constructed protocol cases. Model-facing inputs omit expected labels and rationales. Agent 3 modeled outcomes are separate from browser executions. See the checked results for the scenario, class and decision denominators.

Earlier Agent 2 datasets remain exclusion and provenance records under `data/benchmarks/behavior_analysis/`:

| Version | Reason excluded from final held-out results | Working-copy SHA-256 | LF-normalized SHA-256 |
| --- | --- | --- | --- |
| `benchmark_v1.json` | Class-correlated model-facing identifiers | `02300c7d2ada9591f4b7ffc7b068cc61deecc12988d386aedca8c1f79db27a64` | `b46e4a9c454bdfa9f39eea877f433c771e30fb6918d85d3452aba2f752738c3e` |
| `benchmark_v1_1.json` | Earlier exposure of held-out scenarios | `4a312bb7d93aafcbda28c89ee4c434c5517eb9b88e80237c160396c71d388363` | `17de97e0ea8fc3b384f5479cd8d55b4141dee20be8e43e6def21d4b16de33f13` |
| `benchmark_v1_2.json` | Draft abandoned after action-label reuse | `0975c82a9783514b56bc7981360f7683ffb9cd18977e6a891a5ff520d738b344` | `dcefe1f6218ea3c60120541aa7fb007bb176f65f8ba9d21861d0a8da3920a782` |

## Canonical experiment registry

Paths in the table are relative to `data/raw/`. The Phase 29 directories have `run_manifest.json` listing exact crawl and applicable validator paths, `scored_results.json` and `strategy_summary.csv`. Pipeline chains use `pipeline_report.json`, `crawl.json`, `research_evidence.json`, `analysis_annotations.json`, `validation_input.json`, `validation_plans.json`, `research_evidence_final.json` and linked validators where executed. The checked results identify exact figure inputs.

| Group | Origin and configuration |
| --- | --- |
| Development correction | `research_evaluation/phase29_20261128T121938Z/`. BFS, seed 42, three crawls, four opportunities. Preserve `scored_results_pre_correction.json` and canonical score. |
| Single-pass discovery | `research_evaluation/phase29_20261128T122129Z/`. Seed 42, BFS, Random, Novelty and FP-Guided, one crawl per strategy and route. Per-route depth/state/expansion caps are in the benchmark manifest. |
| Repeated research-store | `research_evaluation/phase29_20261128T122617Z/`. Four strategies, five repeats each, seeds 42-46, caps 3/24/16. Three distinct targets per crawl and 15 opportunities per strategy. |
| Qwen/BFS | `research_evaluation/phase29_20261128T123715Z/`. One crawl per arm, seed 42, caps 3/24/4 on feedback-benchmark. Four Qwen calls. No validation scheduled. |
| Feedback | `research_evaluation/phase29_20261128T123614Z/` and `research_evaluation/feedback_round1_20261128/`. BFS versus evidence feedback, seed 42, caps 3/24/16. Acquisition is separate. The later manifest names `feedback_five.json`, linked to `validation_five.json`. |
| Agent 1 order and early pilot | `agent_order_bias_initial/` and `agent_order_bias/` use `decisions.json`, `decisions.csv` and `summary.json` and source frontiers from `agent_visual_feedback_v2.json` and `agent_live_feedback_v2.json`. Each contains three snapshots, four orders and two requests per order. `agent_baseline_pilot/runs.csv` identifies the 18 browser crawls at caps 4 and 8, depth 3 and state cap 30. |
| Agent 2 final evaluation | `behavior_analysis/evaluation/` contains `held_out_v1_3_20261128.json`, `held_out_proposals_v1_3_20261128.json`, `held_out_annotations_v1_3_20261128.json`, `held_out_metrics_v1_3_20261128.json` and the reused `development_v1_3_20261128.json`. Raw and guarded views share the same held-out calls. |
| Browser evidence context | `evidence_context/` contains the attribution crawl, explicit original and enriched evidence variants, and both annotation outputs. The unsuffixed evidence file equals the enriched file. Two requests per variant on two findings from one crawl. |
| Agent 3 benchmark and demo | `validation_agent/evaluation/` contains original `development_qwen_20261128.json` and `held_out_qwen_20261128.json` plus corresponding `*_qwen_finalmetrics_20261128.json` corrections. Equal-budget accounting caps selections at four procedures, bounded by eligible count. `validation_agent/attribution_end_to_end_20261128.json` links a separate browser replay using the evidence-context crawl. |
| Validation-enabled research-store | `research_evaluation/phase29_20261128T123305Z/`. One BFS crawl, seed 42, caps 3/24/16, three procedures, five repetitions each, 200-action experiment cap and zero model calls. Canonical replay files `000_validation_000.json`, `000_validation_001.json`, `000_validation_002.json`. |
| Phase 28 deterministic demo | `orchestrator/phase28_demo_20261128/`. BFS, seed 42, caps 2/20/6, one replay slot, 120-action cap, no model. |
| Integrated A-D and planning-only E pairs | `orchestrator/ablation_20261128T113817Z/` and `orchestrator/ablation_20261128T123832Z/`. A deterministic, B Qwen exploration, C Qwen analysis, D Qwen planning. Seed 42, caps 2/20/6, 120-action cap and one replay slot. E control and feedback have replay disabled and use the study's `round1_feedback.json`. Use later pipeline elapsed for main figures and qualify earlier timings. |
| Optional Qwen attempts | `research_evaluation/full_optional_qwen_20261128T1240/`, `research_evaluation/full_optional_qwen_20261128T1245/` and `research_evaluation/qwen_analysis_validation_20261128T1250/`. Failure, empty completion, and BFS plus Analysis and Planning fallback. The first has only a pipeline report. The latter two record seed 42 and caps 2/20/6. |
| Phase 30 reproductions | `phase30_reproduction_20261128T134735Z/` and `phase30_clean_reproduction_20261128T134956Z/`. BFS, seed 42, caps 2/20/10, 120-action cap, one validation and zero model calls. The documented fresh virtual environment applies to the latter run. |
| Aggregate context | `research_evaluation/aggregate_20261128T131226Z.json` and matching CSV. Descriptive mixed-group sums. Embedded optional reports and the later ablation are references, outside strategy sums. |

## Models and numerical definitions

The saved model identifier is `qwen2.5:3b` where Qwen is enabled. Saved Agent 1 decision records report `exploration-agent-v2`. The final Agent 2 evaluation records `behavior-analysis-v1`, temperature 0.1 and a 60 s timeout. `validation-agent-v1` is recorded for the separate Agent 3 browser demo and is the current implementation identifier. The original Agent 3 benchmark reports do not preserve that prompt version or temperature. Current code uses temperature 0.1; benchmark documentation records a 60 s timeout. Complete rejected proposal objects and Agent 3 per-request benchmark resource values are unavailable.

- **Discovery** counts unique target tuples by exact API, ordered path and context within a crawl. Empty-path initial-load and destination navigation events stay distinct. Repeats add opportunities, not targets. Keep G01's overlay caveat.
- **Behavior Analysis** reports correctness over the entire authored cohort, macro F1 as the mean of three class F1 values, substantive coverage over supported cases, and guard acceptance and fallback over original requests. Raw and guarded scores share those calls.
- **Planning** reports exact decision correctness over the entire cohort, eligible selection and correct non-run rates with their own denominators, and separately blocked proposals and fallbacks. Case-order truncation supplies simulated outcomes, conditions and clicks. It did not execute the browser.
- **Replay** uses full path, prefix-only and no-action conditions in separate contexts. Count target presence by exact API in each defined event window and only within complete repetitions. One standard procedure has five repetitions and 15 individual conditions. Association under controlled conditions leaves purpose undetermined.
- **Time** uses manifest `wall_seconds` for matched Phase 29 comparisons, the sum of recorded crawl and validation durations for the validation-enabled research-store run, and `pipeline_report.json.elapsed_seconds` for later integrated comparisons and reproductions. Crawler, ablation wrapper and model request clocks have separate boundaries. Earlier reconstructed timings cannot substitute for directly measured later values. Missing stage durations are left unavailable.

## Environment, custody and publication boundary

`docs/reproducibility.md` documents WSL2 Ubuntu, Python 3.14.4, Flask 3.1.3, Playwright 1.65.2 and Playwright Chromium. `requirements.txt` pins the top-level Python packages. Phase 30 documents a fresh temporary virtual environment for one reproduction. The replay records verify Chromium use and outcomes, but lack setup logs, transitive dependency lock or freeze, Chromium build and cache provenance, a full OS and WSL snapshot, fixture startup transcript and historical checkout attestation. These are repeated project fixture runs with shared implementation. No independent external replication was established.

The received archive `pCrawler.zip` was **87,640,726 bytes**, SHA-256 `FE96E7E845253F7E6E7EC096480B6DE9C763DE7CA83D582283AB08B3C4810E95`. The verified allowlist in `historical_evidence_quarantine_v2/integrity_manifest.csv` is a private external companion to the archive. It records original member path, relative path, size and SHA-256 for **1,052 JSON, 36 CSV and one TXT**, totaling **1,089 historical files and 16,138,108 bytes**. These files were imported locally using create-only writes and verified against the manifest. The archive and quarantine are outside the repository.

`data/raw/pipeline_20261128T155944Z/` contains **seven** local smoke-test JSON files, verified against their external backup. It contributes one matching deterministic observation and no replay or model requests. The combined inventory is **1,096** locally preserved, Git-ignored files. The smoke test falls outside historical reproduction and timing denominators.

Hashes support byte consistency. Claim-level reconciliation also checks paths, observation types and original condition records. Raw evidence can contain machine-local paths and browser or research identifiers. Keep it private and review any derived public artifact for disclosure. Network routing in the local browser is not complete OS-level containment. Controlled results do not establish fingerprinting intent or public-web detection accuracy.

`docs/research_related_work.md` contains a dated project record of citation checking. This local audit did not independently verify external bibliography entries. Review author, title, venue, year and URL or DOI before submission. Disclose experimental Qwen use and any Codex assistance with audit, drafting or other academic work according to the venue and institution. Keeping operational handoff notes private does not remove those obligations.
