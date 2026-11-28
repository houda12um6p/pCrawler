# Multi-agent pCrawler architecture

## Agent responsibilities

- Exploration Agent 1 chooses among crawler-discovered paths when explicitly enabled. The browser, action resolver, instrumentation, and network route remain in `scripts/crawl_journey.py`.
- Behavior Analysis Agent 2 proposes one taxonomy classification. Its existing contract and sufficiency guard validate the annotation. The default is the deterministic abstaining baseline.
- Validation Agent 3 proposes a decision from its six-decision contract. The default is its deterministic eligibility planner. Its only experiment is the existing five-repetition full-path, prefix-only, and no-action protocol.
- The deterministic validator owns browser execution and assessment labels. No agent can replace its measurements or infer purpose from the assessment.

## Orchestrator and evidence flow

`agents/orchestrator.py` is the coordinator. `scripts/run_pcrawler_pipeline.py` provides a CLI over one bounded configuration object. The normal flow is:

1. Run the existing crawler against an HTTP loopback fixture.
2. Build schema 1.0 findings with `scripts/build_research_evidence.py` logic.
3. Produce baseline annotations or optionally request guarded Agent 2 annotations.
4. Produce baseline validation plans or optionally request guarded Agent 3 proposals.
5. Execute only eligible plans when `--execute-validation` is present.
6. Rebuild a derived evidence file that links completed or partial validator reports to the original stable finding IDs.
7. Write `pipeline_report.json` with compact finding links, stage outcomes, source hashes, budgets, model usage, errors, and limitations.

Crawler, initial research evidence, validation input, plans, validator output, final linked evidence, and pipeline report use distinct files in a new output directory. The orchestrator refuses an existing directory. The source crawl/evidence inputs are hashed and checked after processing.

## Decision provenance

Every annotation records `producer`, `decision_type`, `proposed_classification`, `accepted_classification`, and `fallback_used`. Every validation plan records `plan_origin`, `model_execution`, and `decision_source`. A disabled model is reported as deterministic baseline work. A rejected or failed proposal is reported as deterministic fallback. Exploration records selected model decisions and failures from the crawler report. Calls and accepted proposals are counted separately.

Agent 2 purpose hypotheses are not used as validation eligibility or exploration feedback ground truth. Browser observation, reproducible action association, and purpose interpretation remain separate fields.

## Safe execution boundaries

The orchestrator accepts only HTTP loopback fixture URLs without credentials, query strings, or fragments. The crawler applies its existing exact-origin authorization, `GET`/`HEAD`-only routing, safe locator resolution, service-worker blocking, popup handling, and readiness rules. The orchestrator does not create link permissions.

Agent 3 resolves the sanitized finding reference against the matching raw crawl record. It checks API, event count, final-action attribution, exact action identity, source state, and action support. Sanitized paths are not executed. The existing validator rechecks origin and link permissions and performs its fresh-context three-condition replay. Each validator report is separate and its assessment is copied without model modification. An incomplete or mismatched replay remains incomplete or inconclusive.

Validation is disabled by default. `--execute-validation` only permits the existing deterministic validator to run; it does not relax eligibility or authorization.

## Bounded resources and failure handling

Global limits are capped by the coordinator at 30 exploration expansions, 50 states, 20 findings, 30 LLM calls, 10 validation procedures, 500 observed browser actions, and 1,800 seconds. CLI defaults are smaller. Exploration expansions are bounded using maximum path depth and the browser-action budget. Before validation, the coordinator reserves worst-case clicks per five-repetition protocol (`5 × (2 × max_depth − 1)`) and only schedules procedures that fit both action and validation budgets. Model calls are allocated in stage order: exploration, analysis, validation planning. Each later stage receives only the remaining call allowance.

External stage timeouts use the remaining wall-clock allowance. Model request timeouts use `PCRAWLER_LLM_TIMEOUT`; exploration has a subprocess wall bound. Local Qwen is never initialized unless its corresponding option is enabled. If Qwen exploration fails, a separate BFS run may supply the crawl and the failed attempt is retained. Agent 2 and Agent 3 use their existing guarded deterministic fallbacks. A failed upstream stage produces a partial-failure report with downstream stages marked skipped. The coordinator does not retry LLM requests indefinitely.

Browser-action usage reports measured crawler transitions plus validator action traces. Validator repetition and condition-trial counts are separate (`one repetition = three condition trials`).

## Between-round evidence feedback

The opt-in `evidence_feedback` crawler strategy is a separate policy; existing BFS, Random, Novelty, FP-Guided, and Agent strategies retain their behavior. A feedback file is produced only from an earlier run and includes prior explored paths plus findings whose deterministic validation completed with `reproducible_action_associated`. Inconclusive, unsupported, missing, and purpose-classification outcomes do not create a priority bonus.

The policy only adjusts ordering among crawler-discovered same-document sibling actions around a previously validated path. It does not create paths, supply selectors, modify scope, or reward another observation of the same API. Each decision records which earlier finding produced the score and what was available at decision time. The comparison in `scripts/run_pcrawler_ablation.py` is explicitly a between-round experiment, not online feedback.

## Commands

Deterministic planning-only run:

```bash
./.venv/bin/python scripts/run_pcrawler_pipeline.py --output-dir data/raw/orchestrator/run_001 --strategy bfs --max-depth 2 --max-expansions 10 --max-states 20 --max-findings 10
```

Explicit deterministic validation:

```bash
./.venv/bin/python scripts/run_pcrawler_pipeline.py --output-dir data/raw/orchestrator/run_002 --strategy bfs --max-depth 2 --max-expansions 10 --max-validations 1 --max-browser-actions 120 --execute-validation
```

Optional local model components use the existing OpenAI-compatible environment configuration. Enable Exploration with `--strategy agent`, Behavior Analysis with `--behavior-analysis-qwen`, and Validation Planning separately with `--validation-planning-qwen`. `--max-llm-calls` is a shared pipeline budget. Model configuration or inference failures remain visible and do not count deterministic fallback decisions as accepted model outputs.

Run the controlled A–E ablation with an already-running local fixture server (the script starts the fixture only when needed):

```bash
PCRAWLER_LLM_BASE_URL=http://127.0.0.1:11434/v1 PCRAWLER_LLM_MODEL=qwen2.5:3b PCRAWLER_LLM_TIMEOUT=60 ./.venv/bin/python scripts/run_pcrawler_ablation.py
```
