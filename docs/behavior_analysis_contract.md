# Behavior Analysis Agent contract

Contract version `1.0` adds a separate analysis annotation to a research finding. It does not edit the finding or its deterministic validation.

## Provisional purpose labels

- `likely_benign`: positive, supplied context supports ordinary application functionality. Absence of a detected signal is not supporting evidence.
- `potentially_fingerprinting_related`: supplied context contains relevant characteristics consistent with fingerprinting related behavior. This is a hypothesis, not proof of tracking or malicious intent. An API name by itself is insufficient.
- `insufficient_evidence`: available evidence does not support a meaningful purpose classification. This is the default when context is missing.

There is no confirmed fingerprinting label. A reproducible action association describes repeatability under tested conditions, not behavior purpose.

## Sufficiency dimensions

The analysis may inspect the observed API method, observation kind, event count, interaction path, bounded callsite context, and deterministic validation assessment. It must report missing dimensions instead of filling them in. Dimensions still missing or weak in measured research evidence v1.0 include reliable script ownership, meaningful API argument characteristics, causal cross-event patterns, data transmission evidence, and application functionality context.

Purpose classification requires positive contextual support. A finding may include a bounded callsite frame represented as a sanitized origin/path category sampled once per API/document. It is a debugging signal, not reliable script ownership or purpose evidence, and does not establish benign or fingerprinting related behavior by itself. If a finding contains only method, path, count, timing category, callsite context, and validation outcome, classify it as `insufficient_evidence`. Initial load timing does not establish benign purpose. A failed replay is incomplete evidence, not an API negative. Navigation load events remain navigation related and do not become click attributed events.

## JSON annotation

```json
{
  "analysis_schema_version": "1.0",
  "finding_id": "finding-existing-id",
  "classification": "insufficient_evidence",
  "evidence_sufficiency": {
    "status": "insufficient",
    "explanation": "The available fields do not establish behavior purpose."
  },
  "supporting_evidence": [],
  "contradictory_evidence": [],
  "missing_evidence": ["script_provenance", "functional_context"],
  "limitations": ["Validation association does not establish intent."],
  "source_references": ["data/raw/example.json"]
}
```

Supporting and contradictory entries each use `{ "source_field": "browser_observation.api_method", "statement": "..." }`. The source field must exist in the exact input finding and belong to the contract's allowed field references. Source references must already occur in that finding. No confidence percentage or free form evidence blob is accepted. Explanations and lists have strict size limits.

The annotation references the exact `finding_id`. It is stored separately and validated against the original finding. The validator returns a copy of the annotation and does not mutate the source object. Optional `analysis_context.functional_context`, `related_api_sequence`, `data_transmission`, and `script_purpose` values are available to typed test scenarios; the v1.0 evidence builder does not populate them as measured telemetry.

## Deterministic baseline

The current baseline always emits `insufficient_evidence`, preserves validation status in a separate output field, lists available and missing evidence dimensions, and records no purpose supporting evidence. Context supported examples in the test suite are constructed contract examples only; they are not real measurements or hidden fixture labels.

## Local model implementation

`agents/behavior_analysis_agent.py` reuses the local OpenAI-compatible configuration and standard-library HTTP pattern from the Exploration Agent. It sends a minimized finding and exact available evidence-field paths, parses one JSON response, validates it against the source finding, then applies a deterministic sufficiency guard. Unsupported substantive proposals fall back to the separate abstaining baseline annotation. Model outputs never alter the underlying finding, and the agent has no browser or authorization interface.

The guard requires explicit functional context for `likely_benign`, and a supplied related API sequence, script-purpose context, or data-transmission context for `potentially_fingerprinting_related`. It checks field presence and reference relationships; it does not prove semantic correctness of a generated explanation. Test-only `analysis_context` values are not measured telemetry added to evidence schema v1.0.
