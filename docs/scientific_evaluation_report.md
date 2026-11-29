# pCrawler scientific evaluation report

## Status

Phase 29 created a frozen controlled benchmark, an experiment runner, a separate scorer, integrity checks and a research protocol. Results in this report are limited to runs actually completed. The local fixtures are constructed, and no result estimates open-web prevalence or real-site fingerprinting purpose.

## Research questions and hypotheses

The protocol in `research_evaluation_protocol.md` fixes RQ1–RQ5 and the primary outcomes: reachable target recall, distinct independently validated action associations, and measured resource/time per validated target. It specifies no-improvement outcomes and treats API events, targets, reproducible associations and purpose labels as different units.

## Benchmark and configurations

Benchmark v1.0 has 10 controlled routes, 3 development and 7 held-out. Ground truth was derived from fixture implementation, not Qwen. The crawler-facing manifest is separate from the evaluation-only label manifest. Compared exploration strategies are BFS, Random, Novelty, FP-Guided, Qwen agent and evidence feedback; complete pipeline and agent ablations are reported only when corresponding runs are available. Budgets are per-route expansion/state limits plus explicit run, total browser-action and elapsed-time limits.

## Results

The development smoke run used BFS on all 3 development routes (3/3 runs completed); corrected pooled target recall was 4/4. It is an integration check, not held-out evidence.

The initial held-out pass used one run per route for 7 routes and 4 deterministic methods (28/28 completed). Pooled target recall was BFS 10/14 (0.714), Random 11/14 (0.786), Novelty 10/14 (0.714), FP-Guided 10/14 (0.714). Per-scenario mean recall was respectively 0.771, 0.800, 0.771, 0.771. Mean elapsed wall time was 9.72, 9.25, 9.33 and 9.19 seconds. Total transitions were 79, 80, 79 and 79. These one-per-route observations are descriptive and the seven scenarios are not independent websites.

A separate five-repetition held-out subset used `held_research_store` with identical 16-expansion limit. Every deterministic method discovered all three specified API/path targets in all five runs (20/20 crawls, 15/15 target opportunities per method). Mean total time was BFS 19.27s, Random 20.07s, Novelty 19.69s, FP-Guided 19.57s; each performed 24 transitions per run. Recall variation was zero on this saturated fixture; this does not establish equivalence generally.

The separate validation-enabled BFS run on the same fixture found all 3/3 action targets and ran the existing 3-condition protocol five times for each target: 15/15 replay repetitions and 45/45 individual conditions completed, with 3/3 assessments `reproducible_action_associated`. Prefix-only and no-action target events were absent for all targets. The recorded crawl and validator durations sum to 90.33 seconds. This is one fixture and one run; it establishes controlled reproducibility for these fixture paths, not purpose.

At a matched four-expansion limit on held-out `feedback-benchmark`, BFS and Qwen Exploration each discovered 1/5 targets. The Qwen run made 4 valid decisions out of 4 calls (no transport/parse failures), used 1,176 prompt and 111 completion tokens, and recorded 41.51 s of summed model-request latency, including endpoint overhead. The manifest recorded 49.64 s of wall time for Qwen and 7.02 s for BFS. The two runs matched different targets. Qwen did not increase discovery yield in this run and required about seven times the elapsed time. This is a single-run result, not an estimate of typical performance.

For feedback, a separate first-round crawl found the `/feedback-benchmark` Catalog API path and a five-repetition deterministic validation produced `reproducible_action_associated`; only that completed prior signal was supplied to the later run. At equal 16-expansion limits, BFS and `evidence_feedback` both discovered 2/5 targets. Feedback changed three candidate priority records and changed the second selected branch from `openCatalog` to `openAccount`, but did not increase target yield. This is a one-pair mechanism/effectiveness test, with no general feedback benefit established.

The Phase 29 orchestrator ablation used the dynamic-panels fixture (6 expansion limit for A–D; same five-repetition full-path/prefix/no-action validator where execution was enabled). A deterministic baseline: 1 finding, 1 reproducible association, 36.17s, 23 total browser actions. Qwen Exploration: 6/6 valid decisions, 1 association, 60.38s, 6 calls, 1,498 prompt and 199 completion tokens. Qwen Behavior Analysis: 0/1 accepted; it proposed `potentially_fingerprinting_related`, but the contract/sufficiency checks rejected it and the deterministic `insufficient_evidence` annotation remained; 27.87 s recorded model-request latency, 62.76 s pipeline elapsed. Qwen Validation Planning: 0/1 accepted due to `Invalid limitations`; deterministic fallback selected `run_standard_validation`, which reproduced the same association; 21.79 s recorded model-request latency, 56.28 s pipeline elapsed. Thus the accepted Agent 2/3 decision counts were zero; the fallback validation result is not an LLM contribution. Feedback no-feedback/feedback each observed one finding, ran no validation, performed 8 browser actions, and took 11.27/11.85s; no selection position changed and no distinct feedback observation appeared. These are single-fixture ablations, not general comparisons.

The optional all-agent orchestrator configuration (Qwen exploration, Qwen-enabled analysis, Qwen-enabled planning, validation execution explicitly enabled) completed its exploration stage but found 0 observations after 6 expansions and 8 actions. It made 6/6 valid Qwen exploration choices (mean 2.49s/call); Behavior Analysis and Validation Planning were correctly skipped with zero calls because there were no findings. A first attempt before the fixture server was running failed at exploration with no model calls; both reports were retained. This shows the integrated path and its zero-finding handling, but not downstream contribution from the all-agent run.

A complementary matched orchestrator run used BFS plus Qwen-enabled Behavior Analysis and Validation Planning on the same dynamic-panels fixture. It generated 1 finding, used 2/2 LLM calls, and completed the five-repetition deterministic validation in 85.30s. Agent 2 proposed `potentially_fingerprinting_related` but was rejected (`evidence_reference_invalid`); deterministic `insufficient_evidence` remained. Agent 3 proposed the existing standard validation decision but was rejected (`Invalid limitations`); the deterministic planner fallback ran the existing protocol. Full-path target was present in 5/5, prefix/no-action controls in 0/5, with assessment `reproducible_action_associated`. Both AI agents had zero accepted decisions. Source evidence integrity remained true. This demonstrates safe integration and fallback, not AI contribution.

The initial development scoring run exposed a scorer omission of initial-load records. Its preliminary score and CSV were retained with `_pre_correction` filenames; the corrected output is the canonical `scored_results.json`. The corrected scorer classifies empty-path observations as initial-load, separate from action and navigation-load contexts. No held-out labels or strategy choices were changed.

| Strategy | Runs | Reachable target hits/opportunities | Recall | Mean wall time | Browser transitions | Model calls |
|---|---:|---:|---:|---:|---:|---:|
| BFS | 12 | 25/29 across two held-out run groups | 0.862 pooled | 13.70s | 199 | 0 |
| Random | 12 | 26/29 across two held-out run groups | 0.897 pooled | 13.76s | 200 | 0 |
| Novelty | 12 | 25/29 across two held-out run groups | 0.862 pooled | 13.65s | 199 | 0 |
| FP-Guided | 12 | 25/29 across two held-out run groups | 0.862 pooled | 13.52s | 199 | 0 |

The table combines different held-out route sets and expansion budgets; it is descriptive, not a fair pooled method ranking. Use the per-run-group JSON for the separate seven-route and five-repeat results. One-run-per-route discovery comparison did not run deterministic validation on every discovered finding. The separate validation-enabled run above reports its condition results independently.

## Multi-agent contribution and feedback

In the Phase 29 orchestrator ablation, Behavior Analysis and Validation Planning each accepted zero Qwen proposals and used deterministic fallbacks. The Qwen exploration run made valid choices but did not exceed BFS target yield in the matched single-run comparison. The separate feedback pair exercised a changed candidate order after measured prior validation evidence, but produced the same target yield. These observations do not show a measurable advantage for optional agents or feedback.

## Efficiency, failures and limitations

Report the elapsed time with its measurement boundary, recorded model-request latency where available, browser transitions, expansions, validation repetitions and conditions, and failure state per run. Local inference has no assigned monetary cost. A small constructed benchmark, repeated paths through a few templates, model and order sensitivity, selected API coverage, and loopback-only scope limit external validity. Unknown real-world purpose is not negative evidence. Validation establishes only the protocol's controlled reproducibility result.

## RQ conclusions

RQ1: The one-pass held-out strategies were close (10–11/14 target hits); five repeated runs on one route saturated at 3/3 each. Qwen matched BFS at four expansions on one route and did not increase yield. No strategy advantage is established. RQ2: The deterministic validator separated controlled target paths from prefix/no-action controls over 15 repetitions comprising 45 individual conditions on research-store and reproduced the dynamic-panels finding in the A–D pipeline ablation. RQ3: Agent 2 and Agent 3 each had zero accepted proposals in the Phase 29 ablation; their guards correctly fell back, and validation planning added no measured value over its deterministic planner. Qwen Exploration made valid choices but had no gain in the matched one-run target yield comparison and increased runtime. RQ4: Deterministic strategies took about 9–20 seconds per crawl, while the recorded crawl and validator durations for the validation-enabled run sum to 90.33 seconds across one crawl and three replay procedures (15 repetitions, 45 individual conditions). Qwen Exploration recorded 41.51 s of summed model-request latency for four requests in the matched comparison. On dynamic-panels, the six-call ablation recorded 60.38 s of pipeline elapsed time. RQ5: The Qwen candidate-order sensitivity artifact reports 24/24 valid responses, with selected original paths changing across order permutations in all three snapshots; repeated outputs for individual orders were often consistent. This is direct evidence of order sensitivity on the tested candidates, not across sites. Broader structural robustness remains unmeasured. No agent proposal, plausible explanation, or raw API event receives credit as a validated finding.

## Reproduction

See `research_evaluation_protocol.md`. Integrity and metric checks: `./.venv/bin/python scripts/check_research_benchmark.py` and `./.venv/bin/python scripts/check_research_evaluation.py`. New run artifacts are stored below `data/raw/research_evaluation/`; historical files are left untouched.
