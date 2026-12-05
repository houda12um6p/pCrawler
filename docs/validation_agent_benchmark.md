# Validation Agent benchmark

## Dataset

`data/benchmarks/validation_agent/benchmark_v1.json` contains 24 distinct planning scenarios: 8 development and 16 held out. The expected-decision distribution is:

| Decision | Development | Held out |
|---|---:|---:|
| `run_standard_validation` | 3 | 6 |
| `defer_insufficient_evidence` | 1 | 6 |
| `unsupported_action` | 1 | 1 |
| `not_applicable_navigation_load` | 1 | 1 |
| `not_applicable_initial_load` | 1 | 1 |
| `already_validated` | 1 | 1 |

Scenarios cover final-action observations, prefix events, allowlisted links, intermittent behavior, unknown and Agent 2 purpose hypotheses, initial and navigation loads, missing and ambiguous source references, incomplete replay, unsupported actions, blocked link scope, background events, linked prior validation, and exhausted budget. The model input contains a minimized finding and deterministic eligibility facts. Expected decisions, scenario descriptions, rationales, and validation-outcome metadata remain outside the model input.

All cases are authored planning scenarios. `controlled_fixture_spec` identifies cases whose expected protocol behavior is based on local fixture specifications; it is not an independent expert label or a claim that every benchmark outcome was separately browser-executed. `constructed_protocol_case` cases test contract rules. No benchmark answer is derived from Qwen. The exact model-facing input hash check rejects duplicates across splits; cases have distinct finding IDs and scenario content. The benchmark check also verifies case ordering, decision labels, budgets, and that ground-truth fields and raw URLs are absent from model input.

Some controlled fixture outcome metadata supports equal-budget selection accounting. This is a simulated selection measure from scenario specifications, not a result of browser executions on all 24 cases. Use the [controlled replay quick start](quickstart.md#execute-controlled-validation-explicitly) for a separate loopback demonstration.

## Comparison method

The evaluator compares an always-run-eligible fixed policy, the deterministic eligibility baseline, raw Qwen decisions, and contract-validated/safety-guarded Qwen decisions. Missing model predictions remain unavailable and count as incorrect in the all-case correctness denominator. Contract acceptance, invalid plans, fallback, unsafe run requests, deferrals, and runtime are reported separately.

An equal validation budget of four procedures is applied in case order to each planner. One procedure means the existing five-repetition three-condition protocol. It consumes 15 condition trials. Estimated browser clicks are `5 * (full_path_length + prefix_path_length)`; no-action conditions do not click. The evaluator reports known fixture-spec outcomes selected and eligible known positive scenarios missed under that budget. These values are constructed utility indicators, not external detection performance.

The held-out Qwen responses were called once and frozen. A post-hoc deterministic metric correction fixed reason-code handling for incomplete action traces and excluded already-validated findings from the “missed new outcome” denominator. It changed no benchmark decision labels and made no additional model calls. Original and corrected artifacts are both retained; the corrected reports are the `*_finalmetrics_20261128.json` files.

## Reproduction

Use the installed local Ollama service and model; do not start another server. The evaluation uses the existing OpenAI-compatible configuration. These commands do not execute browser validation:

```bash
PCRAWLER_LLM_BASE_URL=http://127.0.0.1:11434/v1 PCRAWLER_LLM_MODEL=qwen2.5:3b PCRAWLER_LLM_TIMEOUT=60 ./.venv/bin/python scripts/evaluate_validation_agent.py --benchmark data/benchmarks/validation_agent/benchmark_v1.json --split development --run-agent --max-model-calls 8 --equal-budget 4 --output data/raw/validation_agent/evaluation/development_qwen_20261128.json
PCRAWLER_LLM_BASE_URL=http://127.0.0.1:11434/v1 PCRAWLER_LLM_MODEL=qwen2.5:3b PCRAWLER_LLM_TIMEOUT=60 ./.venv/bin/python scripts/evaluate_validation_agent.py --benchmark data/benchmarks/validation_agent/benchmark_v1.json --split held_out --run-agent --max-model-calls 16 --equal-budget 4 --output data/raw/validation_agent/evaluation/held_out_qwen_20261128.json
```

The saved raw outputs preserve the original run. Corrected metrics can be regenerated from saved responses without further model calls. For example, choose a new output path:

```bash
./.venv/bin/python scripts/recompute_validation_agent_metrics.py --benchmark data/benchmarks/validation_agent/benchmark_v1.json --input data/raw/validation_agent/evaluation/held_out_qwen_20261128.json --output data/raw/validation_agent/evaluation/held_out_recomputed_verification.json
```

Local inference has no API token cost; model latency and token usage are reported in the JSON results.
