# Behavior Analysis Benchmark v1.3

## Purpose

This small offline benchmark checks whether Agent 2 can use supplied behavior context, abstain when purpose is unknown, and avoid turning API names or reproducible action associations into purpose claims. It is an implementation and error-analysis dataset, not an estimate of real-world fingerprinting-detection accuracy. The final fresh held-out evaluation uses v1.3.

## Dataset and labels

The final dataset is `data/benchmarks/behavior_analysis/benchmark_v1_3.json` (SHA-256 `afc5f9a747d929474e9c463096917f95e4f4de6a16ec01edb3a4d1af8b6f2e08`). Each case contains a case ID, split, model-facing `input_finding`, and separate ground truth with label, rationale, evidence source, and case category. Context used only by test scenarios is in the typed `analysis_context` layer and points to `benchmark_context.json`. It is explicitly constructed scenario text; it is not pCrawler telemetry.

There are 30 cases, balanced as 10 `likely_benign`, 10 `potentially_fingerprinting_related`, and 10 `insufficient_evidence`. The six-case development split contains two cases per label. The 24-case held-out split contains the remaining eight cases per label. Construction seed `2710` assigns fresh held-out scenarios, opaque finding IDs, and unrelated action labels. An exact model-input comparison against prior benchmark versions found zero held-out overlap. The integrity test checks balanced labels and mixed-label identifier blocks. Development IDs are `behavior-case-16`, `behavior-case-17`, `behavior-case-21`, `behavior-case-27`, `behavior-case-28`, and `behavior-case-29`; held-out IDs use the separate `behavior-heldout-v1_3-*` namespace.

All examples are constructed. No case is presented as a measured external website finding or an independently human-annotated example. The label and rationale were written from the scenario description before any model run. For benign cases, the supplied functional context explicitly states a user-facing use. For fingerprinting-related cases, the supplied context describes composite signals, identifier purpose, persistence, or transmission. Ambiguous cases omit that purpose context, including page-load-only, navigation-load, failed-validation, suspicious-label, and adversarial-text cases. The intended classification remains a hypothesis about supplied context, not proof of malicious intent.

Dataset v1.0 is retained for audit but excluded because its labels and model-facing identifiers were grouped in the same order. Dataset v1.1 fixed that grouping, but its held-out scenarios had already been sent to Qwen during v1.0 runs, so its scores are exploratory only. A v1.2 draft was stopped after detecting reused generic action labels; it is also excluded. Version 1.3 retains the same six development inputs and introduces 24 new held-out scenario descriptions, finding IDs, and action labels. The held-out labels were specified before the final v1.3 inference run.

## Splits and leakage precautions

Development and held-out cases use distinct scenario descriptions. The model receives only each input finding, not `ground_truth`, rationale, split, or category. The evaluator reads expected labels only after the model output has been recorded. The held-out labels are frozen in the dataset before the final held-out pass. Prompt or guard changes made after viewing held-out results would require a new untouched evaluation split for further claims.

Some labels are necessarily expressed semantically in the contextual evidence itself; that is the evidence the model must interpret, not a leaked answer field. The dataset checker verifies unique IDs, allowed labels, label-field separation, provenance, source references, sensitive-string exclusions, deterministic ordering, and cross-split scenario distinction.

## Metrics

The evaluator reports accuracy, per-class precision/recall/F1, macro F1, and a confusion matrix with `unavailable` as a separate prediction column. Failed model calls are not converted to abstentions. It separately reports correct abstention on insufficient cases, over-abstention on supported cases, unsupported substantive claims on insufficient cases, substantive coverage, and accuracy among accepted substantive outputs. Request success, contract validity, guard acceptance, fallback, latency, and provider token usage are reported separately from classification quality.

The deterministic baseline abstains on every case. Raw Qwen scoring uses parseable proposed labels, including proposals later rejected by the contract or sufficiency guard. Guarded Qwen scoring uses the accepted annotation, including explicit baseline fallback. These views answer different questions and share the same underlying model request.

## Limitations

The set is small, authored, and constructed. Its evidence patterns are cleaner than real application evidence. It does not provide independent annotator agreement, realistic script provenance traces, measured API arguments, cross-session identity evidence, or independently captured data-transmission traces. Results can expose prompt, schema, grounding, and abstention failures, but cannot establish operational accuracy on real websites or superiority over other analysis systems.
