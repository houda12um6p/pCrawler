# pCrawler research evaluation protocol

## Questions and hypotheses

RQ1 asks whether AI-guided or prior-evidence feedback exploration finds more distinct reachable benchmark targets than conventional crawling under equal expansion budgets. The no-improvement outcome is equal or lower target recall after accounting for model time and browser work.

RQ2 asks whether the integrated system separates action-attributed, initial-load, navigation-load, background and inconclusive evidence correctly. The no-improvement outcome is no reduction in false action attribution or incomplete-result misinterpretation relative to the deterministic validator.

RQ3 asks whether Behavior Analysis or AI Validation Planning improves on existing deterministic baselines. The no-improvement outcome is equal or fewer accepted useful decisions, or full fallback.

RQ4 asks what browser, validation, inference and elapsed costs are required per distinct validated target. The no-improvement outcome is equal or higher cost for the same yield.

RQ5 asks how outcomes change with fixture structure, path depth, candidate ordering and seed. The null outcome is material run-to-run or fixture sensitivity that prevents generalization.

The hypotheses are fixed before the held-out run: (H1) AI exploration increases reachable-target recall under equal expansion limits; (H2) evidence feedback increases subsequent distinct target yield; (H3) deterministic guards reduce unsupported interpretations; (H4) AI validation planning selects more useful targets than the deterministic planner; (H5) any yield gain justifies total inference and browser cost. No positive outcome is assumed.

## Terms and metrics

An API event is one monitored call. A distinct observed API is a unique API method in one run. A distinct interaction path is a unique serialized path with a monitored event. A benchmark target is an independently specified API/path/context tuple. A reproducible action association is an outcome of the existing full-path, prefix-only and no-action protocol. A purpose classification is a separate hypothesis and is scored only where fixture code independently specifies constructed purpose. Fingerprinting-related controlled ground truth describes the fixture's constructed behavior, not a real-site label. Inconclusive means evidence cannot support a positive or negative protocol result. Failed/incomplete means execution did not complete the protocol.

Primary metrics are: (1) recall of reachable target tuples, (2) distinct correctly validated action-associated targets, and (3) total elapsed time and measured work per validated target. Secondary metrics are state/path coverage, discovery depth, browser transitions, expansions, validation trials, model calls/latency, accepted decisions, fallbacks, false attribution, and incomplete trials. Repeated calls do not create additional target discoveries.

Each comparison reports equal expansion budgets and, where measurements permit, practical total cost (browser actions, validation trials, inference calls and elapsed time). Model time is included. No monetary cost is assigned to local inference. Runs that fail remain in denominators and are reported explicitly.

## Protocol and data separation

The crawl-facing manifest contains route and resource limits only. The separate `ground_truth.json` contains expected API/path/context tuples and fixture-defined purpose. It is read only by integrity/scoring tools and is never passed to the crawler or agent. Fixture implementation is the label source; these are constructed labels, not independent expert labels. Development routes are disjoint from held-out routes. Any use of held-out results to alter code makes those results developmental and requires a new untouched set for a generalization claim.

The initial run budget is bounded by explicit scenario, strategy, repetition and maximum-run flags. Any resource-limited run count is reported as exploratory, without significance claims. Reproducible runs retain per-run seed, route, limits, strategy, model identifier, safety scope, code revision if available, status, runtime and source artifact path.

Historical Phase 28 timing reconstructed from files is not used as precise Phase 29 runtime. Historical benchmark values may be reported as context only. New timed runs use wall-clock measurement around the actual process invocation.

## Reproduction

Start the controlled fixture with `./.venv/bin/python fixtures/app.py` if it is not running. Run integrity checks with `./.venv/bin/python scripts/check_research_benchmark.py` and scorer checks with `./.venv/bin/python scripts/check_research_evaluation.py`. The runner accepts `--split development|held_out|all`, `--scenario-ids`, `--strategies`, `--repetitions`, `--max-runs`, `--max-total-browser-actions`, `--max-runtime-seconds`, `--expansion-budget`, `--seed`, `--output-root`, and optional `--qwen` with `--max-llm-calls`. Optional `--validate-discoveries` requires `--max-validation-experiments` and replays only paths recorded in raw crawl evidence through the existing validator with 1–5 repetitions. `evidence_feedback` requires an explicit previously acquired feedback artifact. Qwen requires the existing local Ollama endpoint and environment settings `PCRAWLER_LLM_BASE_URL`, `PCRAWLER_LLM_MODEL`, and `PCRAWLER_LLM_TIMEOUT`. Scoring is a separate command: `./.venv/bin/python scripts/score_research_evaluation.py RUN_DIRECTORY`.

No experiment in this protocol is a public-site scan. Browser network scope remains limited by existing project enforcement to the local controlled fixture.
