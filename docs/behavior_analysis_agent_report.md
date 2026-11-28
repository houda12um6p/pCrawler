# Behavior Analysis Agent report

## Objective and boundaries

Agent 2 adds a separate interpretation annotation to unified research evidence v1.0. It analyzes supplied evidence only. It does not run a browser, alter exploration or authorization, rewrite observations or validator outcomes, or make a confirmed tracking claim. Observation, reproducible action association, and behavior purpose remain separate questions.

## Implementation

`agents/behavior_analysis_agent.py` reads one evidence report, minimizes each finding, sends one OpenAI-compatible Chat Completions request per finding, parses JSON, validates it with `agents/behavior_analysis_contract.py`, applies an evidence-sufficiency guard, and uses the deterministic abstaining baseline if a proposal is rejected. The CLI is:

```bash
./.venv/bin/python agents/behavior_analysis_agent.py --input <evidence.json> --output <annotation.json> --max-findings 3
```

It does not overwrite an existing output. The model receives the finding ID, API method and count, observation kind, bounded interaction path, attribution and navigation indicators, validation status and assessment, available typed context, missing context, and allowed evidence references. Raw HTML, JavaScript, cookies, credentials, request bodies, browser profiles, raw API values, event timestamps, and complete crawler reports are excluded. Website-derived text is treated as untrusted data and bounded/redacted. This is data minimization, not a general PII detector.

The output follows analysis contract v1.0 and permits only `likely_benign`, `potentially_fingerprinting_related`, and `insufficient_evidence`. It stores proposal metadata separately from the accepted annotation. Contract validation checks shape, category, finding identity, referenced source fields, source references, and bounds. The sufficiency guard additionally requires cited `analysis_context.functional_context` for a benign classification, or cited related API sequence, script purpose, or data-transmission context for a fingerprinting-related classification. This checks field presence, not semantic truth. A rejected proposal falls back explicitly to the deterministic baseline and is not counted as an accepted LLM classification.

The client reuses the Exploration Agent's environment configuration and standard-library HTTP pattern. The experiment used local Ollama's OpenAI-compatible endpoint `http://127.0.0.1:11434/v1`, model `qwen2.5:3b`, temperature 0.1, and 60-second timeout. No credential is stored. Calls are bounded by the selected finding count and are not retried indefinitely.

## Benchmark design and integrity

The final benchmark is v1.3 at `data/benchmarks/behavior_analysis/benchmark_v1_3.json`, SHA-256 `afc5f9a747d929474e9c463096917f95e4f4de6a16ec01edb3a4d1af8b6f2e08`. It has 30 constructed cases: 10 per label, with 6 development cases (2 per label) and 24 held-out cases (8 per label). All labels and rationales were specified from scenario descriptions before the v1.3 held-out model run; they are not independent expert annotations or measurements of external websites.

Development cases were reused from v1.1 because their minimized input findings matched exactly. Held-out inputs use fresh scenario descriptions, opaque finding identifiers, and unrelated action names. An exact minimized-input overlap check against prior versions found no held-out overlap. Version 1.0 is excluded because of label-correlated IDs; v1.1 held-out results are exploratory because those cases had already been submitted during v1.0 experimentation; a v1.2 draft was stopped and excluded after detecting generic action-label reuse. The final v1.3 held-out labels were frozen before their one evaluation pass. Further prompt or guard tuning against those results requires a new untouched split for subsequent claims.

The dataset includes positive functional-context examples, constructed fingerprinting-related scenarios, ambiguous cases, and misleading/adversarial text. Its typed benchmark context is explicitly constructed analysis input, not pCrawler telemetry. The expected label, rationale, split, and category are not sent to the model. Details and integrity checks are in [behavior_analysis_benchmark.md](behavior_analysis_benchmark.md).

## Evaluation method and final held-out results

The evaluator reports three views: the always-abstaining baseline; parseable raw Qwen proposals before contract and sufficiency rejection; and guarded Qwen, which includes explicit baseline fallback. Failed or unavailable predictions remain an `unavailable` confusion-matrix column, not abstentions. Abstention, evidence grounding, reliability, latency, and token usage are also reported separately. Raw and guarded Qwen use the same model calls.

The official v1.3 held-out artifacts are `held_out_v1_3_20261128.json`, `held_out_proposals_v1_3_20261128.json`, `held_out_annotations_v1_3_20261128.json`, and `held_out_metrics_v1_3_20261128.json` under `data/raw/behavior_analysis/evaluation/`.

| Metric | Baseline | Raw Qwen | Guarded Qwen |
|---|---:|---:|---:|
| Accuracy | 0.333 | 0.333 | 0.583 |
| Macro F1 | 0.167 | 0.190 | 0.491 |
| Correct abstentions on insufficient cases | 8/8 (100%) | 0/8 (0%) | 8/8 (100%) |
| Incorrect abstentions on supported cases | 16/16 (100%) | 4/16 (25%) | 10/16 (62.5%) |
| Substantive coverage on supported cases | 0/16 (0%) | 12/16 (75%) | 6/16 (37.5%) |
| Unsupported substantive predictions on insufficient cases | 0/8 (0%) | 8/8 (100%) | 0/8 (0%) |
| Accuracy among substantive predictions | N/A | 8/20 (40%) | 6/6 (100%, all fingerprinting-related) |
| Valid output rate | N/A | 17/24 contract-valid (70.8%) | 24/24 final annotations including fallback; 6/24 model-and-guard accepted |
| Mean model request latency | N/A | 21.59 s | 21.59 s shared |

Per-class results for guarded Qwen: `likely_benign` precision/recall/F1 were 0/0/0; `potentially_fingerprinting_related` were 1.0/0.75/0.857; and `insufficient_evidence` were 0.444/1.0/0.615. The confusion counts (rows actual, columns prediction) were:

| Actual \ Predicted | likely_benign | potentially_fingerprinting_related | insufficient_evidence | unavailable |
|---|---:|---:|---:|---:|
| likely_benign | 0 | 0 | 8 | 0 |
| potentially_fingerprinting_related | 0 | 6 | 2 | 0 |
| insufficient_evidence | 0 | 0 | 8 | 0 |

The deterministic baseline abstained on all 24: it correctly abstained on all eight insufficient cases and incorrectly abstained on all 16 supported cases. Raw Qwen proposed a fingerprinting-related class for every insufficient case, giving an 8/8 unsupported substantive rate there. The guard reduced that rate to 0/8, but also abstained on 10/16 supported cases, including all eight benign cases. Raw Qwen's all-class confusion matrix and class metrics are retained in the machine-readable evaluation report.

## Model reliability, grounding, and runtime

The held-out run made 24 genuine local model calls. All 24 returned successful HTTP responses and parseable JSON. Seventeen passed contract validation; six passed the sufficiency guard; 18 outputs used the baseline fallback. There were 11 sufficiency rejections (`fingerprinting_context_missing`) and seven contract rejections (two `contract_fields_invalid`, five `contract_or_response_rejected`). No transport, HTTP, timeout, or JSON-parse failures occurred. Exact schema defects for those seven contract rejections were not retained in the compact held-out report, so they are not inferred here.

Total request latency was 518.27 seconds; mean 21.59 seconds and median 22.65 seconds. Returned provider usage totaled 11,073 prompt, 6,903 completion, and 17,976 total tokens. The six accepted interpretations account for 144.60 seconds of request latency together, or 24.10 seconds each on average; the batch used four calls per accepted substantive interpretation. This is local inference; no monetary cost is claimed. The six accepted outputs had allowed evidence-field references and source references according to the recorded checks, but these structural checks cannot prove that a statement is semantically entailed by a cited field.

The development split was not rerun for v1.3 because its six input findings were identical to the already-run v1.1 development findings. Its recorded output is `development_v1_3_20261128.json`, marked as reused: six prior calls, five contract-valid responses, one guard-accepted response, and five fallbacks. Its metrics are development diagnostics, not additional v1.3 inference calls.

A separate live CLI check on measured finding `finding-87409e8bfd1f64e3ea5a` proposed a fingerprinting-related label but cited an absent evidence reference. It was rejected and fell back to insufficient evidence. The source evidence hash remained unchanged. This is consistent with the need to treat model proposals as untrusted annotations.

## Interpretation and limitations

On this small constructed held-out set, guarded Qwen improved accuracy by 0.25 and macro F1 by about 0.324 over the always-abstaining baseline. It recovered six of eight constructed fingerprinting-related scenarios with no false substantive classifications on the eight insufficient cases. That is a limited usefulness signal, not evidence of real-world detection accuracy or statistical superiority. It did not classify any benign case, and it incorrectly abstained on 62.5% of supported examples. Raw Qwen was unsafe on the insufficient-evidence class in this run: all eight cases received unsupported substantive proposals. The guard prevented those accepted claims.

The guard also rejected two fingerprinting-related held-out cases that raw Qwen classified correctly: one due to a structural rejection and one due to a missing required contextual citation. This shows a safety/usefulness tradeoff, as well as the limits of a field-presence guard. The current contract cannot prove semantic grounding or detect all fabricated explanations. The model's generated explanations are not treated as ground truth.

Measured research evidence now includes a bounded, sanitized callsite frame when available, but it is not reliable script ownership or purpose evidence. The findings still lack API argument characteristics, causal event-sequence relationships, cross-session identity evidence, request-to-event transmission linkage, and application-purpose context. Outside the constructed benchmark, most findings therefore appropriately remain `insufficient_evidence`. Reproducibility supports action association under tested conditions; it does not establish purpose. A Canvas or WebGL call is not itself evidence of tracking intent.

The benchmark is small, authored, and constructed, with no independent human annotation. Its clear contexts are easier than real application evidence. The results are descriptive pilot measurements only. Agent 2 should not yet be treated as a dependable autonomous classifier or used to label real findings without review.

## Reproduction

The held-out evaluation was run once with the frozen v1.3 benchmark and current agent configuration:

```bash
PCRAWLER_LLM_BASE_URL=http://127.0.0.1:11434/v1 PCRAWLER_LLM_MODEL=qwen2.5:3b PCRAWLER_LLM_TIMEOUT=60 ./.venv/bin/python scripts/evaluate_behavior_analysis.py --benchmark data/benchmarks/behavior_analysis/benchmark_v1_3.json --run-agent --split held_out --output data/raw/behavior_analysis/evaluation/held_out_v1_3_20261128.json
```

Development metrics were generated from the equivalent v1.3 development inputs and the explicitly reused v1.1 development responses. Offline evaluator and contract checks use deterministic fixtures. Secrets are not stored in commands or reports.

## Recommendation

Before Agent 2 is orchestrated with other agents, test its use of optional callsite context on a new independently frozen evaluation set and improve purpose-grounded event context where it can be measured safely. Keep deterministic validation authoritative for action association and preserve abstention as the default when evidence is sparse. Agent 2 is suitable for bounded, reviewed research annotations, but the measured benign-class failure and high supported-case abstention make autonomous interpretation premature.
