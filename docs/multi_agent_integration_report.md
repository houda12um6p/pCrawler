# Phase 28 multi-agent integration report

## Implementation

`agents/orchestrator.py` composes the existing crawler, research evidence builder, Behavior Analysis contract/baseline, Validation Agent contract/baseline, and deterministic validator. `scripts/run_pcrawler_pipeline.py` is the CLI. It writes a new run directory with distinct crawl, research evidence, annotation, validation input, plan, validator, final evidence, and pipeline report files. The default is BFS, deterministic analysis, deterministic planning, and planning-only. Validation requires `--execute-validation`; Qwen Exploration, Analysis, and Validation Planning are separate opt-ins.

The orchestrator restricts targets to HTTP loopback fixtures, rejects URL credentials/query/fragment, preserves the crawler's `GET`/`HEAD` and safe-action restrictions, and relies on Agent 3 plus the existing validator to re-resolve source actions and recheck origin. It never executes a sanitized path. Stable finding IDs are preserved when validator references are added. Source crawl and derived inputs are SHA-256 checked after processing.

Global limits are shared across stages: up to 30 expansions, 50 states, 20 findings, 30 LLM calls, 10 validations, 500 observed browser actions, 1,800 seconds, and exactly five repetitions. Lower CLI limits are typical. Calls are allocated in order to Exploration, Analysis, then Validation Planning. The action budget accounts for exploration path depth and reserves worst-case full-path plus prefix clicks for each five-repetition validation. The report distinguishes repetitions, condition trials, and action clicks.

## Deterministic end-to-end demonstration

The controlled target was `http://127.0.0.1:8000/dynamic-panels`, with BFS depth 2 and six expansions. The pipeline found one actual `HTMLCanvasElement.prototype.toDataURL` observation on the path `tab:Specifications` → `details:Technical Information`.

Agent 2’s deterministic baseline classified purpose as `insufficient_evidence`. Agent 3’s deterministic baseline selected `run_standard_validation`. With explicit execution, the existing validator completed five repetitions: full path 5/5, prefix control 0/5, and no-action control 0/5. The assessment `reproducible_action_associated` was preserved in the validator report and linked final evidence. This demonstrates action association on the local fixture, not fingerprinting purpose.

The end-to-end integration artifact and the A–E comparison are under `data/raw/orchestrator/`. The deterministic integration test is `scripts/check_orchestrator.py`.

The final CLI demonstration is `data/raw/orchestrator/phase28_demo_20261128/pipeline_report.json`. It completed in 28.85 seconds, used 23 measured browser actions (8 exploration transitions and 15 validator clicks), completed 5 repetitions/15 condition trials, and left the source evidence hash unchanged. Its final finding links the three condition results and retains `reproducible_action_associated`.

## Local Qwen and initial ablation

The local endpoint already had `qwen2.5:3b` available at `127.0.0.1:11434`. The process environment lacked the project variables, so the bounded ablation command supplied:

```bash
PCRAWLER_LLM_BASE_URL=http://127.0.0.1:11434/v1 PCRAWLER_LLM_MODEL=qwen2.5:3b PCRAWLER_LLM_TIMEOUT=60 ./.venv/bin/python scripts/run_pcrawler_ablation.py
```

No new Ollama server or paid API was used. Each A–D run used six exploration expansions, one validation budget, and the same `dynamic-panels` fixture. Each found one Canvas observation and completed the same five-repetition validation, consuming 8 exploration actions plus 15 validation action clicks (23 total) and 15 condition trials.

| Configuration | Model decisions | Accepted | Fallback | Findings / reproduced associations | Approx. total seconds |
|---|---:|---:|---:|---:|---:|
| A — BFS, baseline analysis, baseline planner | 0 | 0 | 0 | 1 / 1 | 29.0 |
| B — Qwen Exploration, baseline analysis/planner | 6 | 6 path selections | 0 | 1 / 1 | 66.8 |
| C — BFS, Qwen Behavior Analysis, baseline planner | 1 | 0 | 1 | 1 / 1 | 64.7 |
| D — BFS, baseline analysis, Qwen Validation Planning | 1 | 0 | 1 | 1 / 1 | 49.1 |

The A–D total times are approximate reconstructions from the crawler’s elapsed measurement and the time between crawl and pipeline-report artifacts; the initial ablation summary process failed after the runs while formatting results. Per-model request latency and crawler elapsed time are recorded directly. The raw run artifacts were retained; model calls were not repeated for summary reconstruction.

Agent 1’s six candidate selections passed its decision checks (mean request latency 6.08 seconds; 1,498 prompt and 178 completion tokens). Agent 2 proposed `potentially_fingerprinting_related`, but its evidence reference failed contract validation; the deterministic `insufficient_evidence` annotation was retained (35.05 seconds; 550/434 tokens). Agent 3 proposed `run_standard_validation`, but its `limitations` field failed the plan contract; the deterministic baseline supplied the run plan (20.06 seconds; 481/236 tokens). Thus, Qwen made **zero accepted Analysis or Validation Planning decisions**. Its fallback was never counted as a model decision.

Across A–D, the deterministic outcome was identical. Qwen Exploration used six calls and about 44.6 seconds of crawler runtime but did not increase distinct findings or action associations on this fixture. Qwen Analysis and Validation Planning added latency without accepted decisions in this run. This is a small fixture ablation, not evidence of relative accuracy on websites.

## Evidence feedback comparison

Round 1 feedback included only a finding whose deterministic validation completed with `reproducible_action_associated`; Agent 2 purpose labels were excluded. The between-round feedback policy only reorders crawler-discovered same-document sibling actions and records the prior finding ID and available evidence. No inconclusive validation creates priority.

The no-feedback and feedback Round 2 runs had identical limits: six expansions and the same browser-action budget. Both expanded four states, used eight browser actions, and observed one distinct API/path pair. Feedback changed zero selected path positions and yielded zero new distinct API/path observations. **No feedback benefit was measured** on this controlled example.

## Artifacts and reproducibility

- Orchestrator check: `./.venv/bin/python scripts/check_orchestrator.py`
- Complete project regression: run every `scripts/check_*.py` with the local fixture server available.
- Initial ablation: `./.venv/bin/python scripts/run_pcrawler_ablation.py`
- Summary-only reconstruction without additional model calls: `./.venv/bin/python scripts/run_pcrawler_ablation.py --resume data/raw/orchestrator/<run-directory>`
- Full-pipeline deterministic example: `./.venv/bin/python scripts/run_pcrawler_pipeline.py --output-dir data/raw/orchestrator/<new-run> --strategy bfs --max-depth 2 --max-expansions 6 --max-validations 1 --execute-validation`

The ablation run directory includes each pipeline report, source crawl, annotations, plans, validator report, Round 1 feedback file, and derived A–E summary. The first summary writer failed after all six runs because it did not handle a missing validation result on findings without a linked validation. The corrected reconstruction uses the preserved outputs and does not make additional model calls. Disabled-Qwen metadata in the raw A/B plan reports also used the old `model_call_budget_exhausted` label; the planner was corrected to distinguish disabled Qwen from an attempted-call fallback. Decision-source fields and the recorded zero-call count identify A/B as deterministic baseline decisions.

## Limitations and Phase 29 direction

The ablation has one fixture, one path with a known Canvas behavior, and one controlled validation result. The feedback policy produced no changed ordering or new finding here. Agent 2’s purpose output and Agent 3’s proposal were both rejected in this run. A reproduced action association cannot establish fingerprinting intent, benign purpose, transmission, or script ownership.

Phase 29 should use broader independently specified local fixtures and held-out action paths, instrument end-to-end timing and cost per stage, compare discovery and validation utility under matched action budgets, and test feedback on scenarios where eligible branches remain unexplored. Keep deterministic analysis and validation planning as defaults until new measurements show reliable accepted AI contributions.
