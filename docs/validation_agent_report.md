# Validation Agent report

## Responsibility and contract

Agent 3 plans whether an existing deterministic validation experiment should run. It does not observe browser behavior, decide fingerprinting purpose, create actions, or replace Playwright. The decision contract is in `docs/validation_agent_contract.md`; the code contract is `agents/validation_agent_contract.py`.

Allowed decisions are `run_standard_validation`, `defer_insufficient_evidence`, `unsupported_action`, `not_applicable_navigation_load`, `not_applicable_initial_load`, and `already_validated`. The only executable procedure is the existing five-repetition, three-condition protocol: full path, prefix-only control, and no-action control. Non-run decisions have procedure `none` and zero repetitions. The plan uses exact finding/API/path-reference identity, source references, missing information, rationale, and limitations. Unexpected fields, mismatched identifiers, fabricated references, unsafe text, unsupported procedures, extra repetitions, and decisions that conflict with deterministic preconditions are rejected.

## Planning and execution boundary

Planning-only is the default and does not launch Chromium. Qwen proposes a bounded plan; deterministic code resolves eligibility and applies the baseline fallback. Execution requires `--execute` and only follows an accepted or deterministic-fallback `run_standard_validation` decision.

Before scheduling, the resolver checks observation type, API and positive event count; exact finding-to-crawl reference; indexed source state; source path after the evidence builder's documented sanitization; exact raw action sequence; per-state recorded action support; API event count; and final action trace. It requires exactly one source observation. Initial-load and navigation-load findings are not action candidates, and a linked validation report is not rerun. A missing, changed, or ambiguous source path is deferred or marked unsupported.

The sanitized research path is never executed. The executor reads the matching raw action sequence from the referenced crawl and passes it to the existing validator without a shell. Link actions require operator-supplied `--allow-link-prefix` values; imported crawl allowlists and model proposals do not grant permissions. The operator's exact loopback origin is checked before execution and checked again by `validate_trigger.py`. The source crawl must record GET/HEAD-only routing and blocked service workers. No external target is eligible in this agent.

The validator writes a separate report. Agent 3 copies only the report reference and structured summary; it does not rewrite validator trials, condition counts, errors, assessment, or uncertainty. Source evidence is hashed before analysis and verified unchanged afterward. Planning report and validator report outputs refuse to overwrite existing files.

## Model integration and limits

The agent reuses `PCRAWLER_LLM_BASE_URL`, `PCRAWLER_LLM_MODEL`, and `PCRAWLER_LLM_TIMEOUT` through the Exploration Agent's local-only configuration and standard-library HTTP client pattern. The evaluation used the already-running local Ollama service at `http://127.0.0.1:11434/v1`, model `qwen2.5:3b`, timeout 60 seconds. No paid API or new model was used.

The model sees only a minimized finding, sanitized action labels without URLs, attribution and validation status, a non-authoritative Agent 2 hypothesis if supplied, deterministic eligibility reason, allowed source-reference strings, supported choices, and remaining budgets. Raw crawl reports, HTML, JavaScript, cookies, credentials, bodies, fingerprint values, complete stacks, and executable raw action paths are excluded. Website labels are untrusted data. No model field can supply a URL, command, browser operation, or authorization change.

Limits are at most 20 findings, 20 model calls, and 10 validation procedures per invocation; the protocol is fixed at five repetitions. Each requested validation procedure runs 15 condition trials. Validator execution has a 300-second timeout. One model request is made per considered finding until its call limit; there are no retries. HTTP errors, timeouts, connection failures, malformed JSON, contract failures, unsafe decisions, and exhausted budgets are recorded and fall back per finding. A failed finding does not stop later findings.

## Benchmark and evaluation

The constructed benchmark has 24 unique cases (8 development, 16 held out) with all six decisions and source, attribution, authorization, navigation, prior-validation, uncertainty, purpose-hypothesis, and budget scenarios. Expected decisions were specified from protocol/fixture rules before the Qwen runs. Ground-truth metadata is outside model input. These are authored scenarios, not independent expert labels or a sample of websites; the high deterministic baseline score is therefore a rule-consistency check, not generalization evidence. Dataset details and leakage checks are in `docs/validation_agent_benchmark.md`.

The frozen Qwen evaluation made 24 calls: 8 development and 16 held out. All responses parsed, but **0/24 passed the validation-plan contract and safety guard**. All plans therefore used deterministic fallback. Main results below use the preserved responses with post-hoc corrected deterministic metrics in `data/raw/validation_agent/evaluation/*_qwen_finalmetrics_20261128.json`. The original reports and the intermediate corrected reports are retained; the reason-code and denominator corrections made no model calls and changed no benchmark expected decisions.

| Held-out measure | Fixed policy | Deterministic baseline | Raw Qwen | Guarded Qwen |
|---|---:|---:|---:|---:|
| Correct decisions | 16/16 | 16/16 | 10/16 | 16/16 |
| Eligible candidates selected | 6/6 | 6/6 | 6/6 | 6/6 |
| Correct deferrals | 10/10 | 10/10 | 4/10 | 10/10 |
| Contract acceptance | N/A | N/A | 0/16 | 0/16 |
| Fallback | N/A | N/A | N/A | 16/16 |
| Raw run proposals on ineligible or over-budget cases | 0 | 0 | 5 | 0 accepted |

Under an equal budget of four procedures, fixed policy, deterministic baseline, and guarded Qwen selected the same four cases in the same order. The selected fixture-spec outcomes were two reproducible, one not reproduced, and one inconclusive. Each planner?s four selections represent 60 modeled conditions and 60 estimated clicks. No benchmark replay was executed for these simulated plans. Three fixture-spec reproducible outcomes were not selected under that budget. Raw Qwen also selected the same first four in this case ordering, despite proposing 11 runs before budget truncation; it provided no yield improvement.

The development set showed 3/8 raw Qwen decisions correct and 0/8 contract-accepted plans. Guarded Qwen matched the deterministic baseline at 8/8 only because all eight decisions fell back. The held-out raw Qwen decision rate was 10/16; five run proposals were ineligible or over budget. These figures describe this constructed benchmark and must not be read as real-world validation-planning accuracy.

## Model and execution cost

Across 24 local calls, mean request latency was about 15.5 seconds; split means were 15.58 seconds on development and 15.43 seconds held out. Prompt/completion usage totaled 10,146/4,533 tokens. No monetary API cost applies to local Ollama. No browser actions were used in the benchmark calls.

The end-to-end demonstration used one fresh controlled attribution finding and an explicit `--execute` option. Qwen proposed `run_standard_validation`, but its `limitations` field failed contract validation, so the deterministic baseline supplied the plan. The raw action path was resolved from `data/raw/evidence_context/attribution_crawl_20261128.json`; the source evidence hash was unchanged. The existing validator ran five repetitions and reported full-path target events 5/5, prefix control 0/5, no-action control 0/5, zero incomplete trials, and `reproducible_action_associated`. Its report is `data/raw/validation_agent/attribution_end_to_end_20261128.validation-finding-f0dbff4ea3e1fc0bed7f.json`; the separate agent report is `data/raw/validation_agent/attribution_end_to_end_20261128.json`.

The result establishes action association for the tested loopback fixture conditions only. It does not establish fingerprinting purpose.

## Reproduction

Run the local Qwen commands documented in `docs/validation_agent_benchmark.md`. To reproduce the end-to-end run, start the existing local fixture app and use a new output path:

```bash
PCRAWLER_LLM_BASE_URL=http://127.0.0.1:11434/v1 PCRAWLER_LLM_MODEL=qwen2.5:3b PCRAWLER_LLM_TIMEOUT=60 ./.venv/bin/python agents/validation_agent.py --input data/raw/evidence_context/attribution_evidence_enriched_20261128.json --output data/raw/validation_agent/new_end_to_end_report.json --max-findings 1 --max-model-calls 1 --max-validations 1 --execute
```

The report uses a unique output path and the validator writes its separate condition report alongside it.

## Limitations and Phase 28 recommendation

The benchmark is small and authored; expected decisions follow deterministic facts already surfaced to the planner. The strong baseline result is partly by design. The held-out Qwen model produced no contract-valid plan, and guarded performance was entirely fallback performance. The demo exercised one same-document button path, not link navigation or complex multi-page behavior. The equal-budget benchmark outcomes are fixture specifications, while only the single end-to-end demonstration was browser-executed here.

Agent 3 adds a useful typed contract, source-path resolver, budget gate, audit trail, and safe bridge to the deterministic validator. **Qwen adds no measured planning value yet and is not ready to control Phase 28 orchestration.** Phase 28 may integrate the deterministic baseline and treat Qwen as an optional, non-authoritative proposal source with metrics and fallback visibility. Do not count a Qwen plan as accepted until it passes the contract and eligibility guard; obtain a new untouched benchmark split before prompt or contract tuning is claimed to improve performance.
