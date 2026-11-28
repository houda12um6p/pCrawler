# Research evidence schema

Schema version `1.0` is a compact, derived JSON format. It references crawler and validator reports without replacing them.

```json
{
  "schema_version": "1.0",
  "source_experiment": {
    "crawl_report": "data/raw/example_crawl.json",
    "authorized_target_origin": "http://127.0.0.1:8000",
    "starting_url": "http://127.0.0.1:8000/example",
    "strategy": "bfs",
    "limits": {},
    "stop_reason": "frontier_empty",
    "network_configuration": {}
  },
  "findings": [
    {
      "finding_id": "finding-...",
      "interaction_path": ["action"],
      "browser_observation": {
        "api_method": "HTMLCanvasElement.prototype.toDataURL",
        "event_count": 1,
        "observation_kind": "newly_attributed_action",
        "timestamps_ms": [123.4]
      },
      "observation_context": {},
      "deterministic_validation": {
        "status": "linked",
        "result": {},
        "references": ["data/raw/example_validation.json"]
      },
      "behavior_purpose": {
        "classification": "unknown",
        "evaluation_status": "not_evaluated"
      },
      "uncertainty": {},
      "source_references": {}
    }
  ],
  "source_references": {},
  "limitations": []
}
```

`browser_observation.observation_kind` is one of `initial_load`, `newly_attributed_action`, or `navigation_load`. Initial-load and navigation-load records remain separate from same-document action observations. Raw replay diagnostics are summarized in `observation_context`; raw source reports remain the detailed record.

`deterministic_validation.status` is `linked`, `missing`, `ambiguous_match`, or `not_applicable_navigation_load`. A linked result preserves the validator assessment, requested and completed trials, condition-level target-event counts, and incomplete reasons. An incomplete or inconclusive validator result is preserved without turning it into a negative finding.

`finding_id` is a SHA-256-derived identifier over the authorized origin, interaction path, API method, observation kind, and stable source reference. It excludes timestamps, browser document identifiers, query strings, and credentials. Different paths and contexts remain separate findings even when they use the same API method.

`observation_context.callsite_provenance` is optional for compatibility with older raw evidence. The builder emits a bounded object with `status` (`measured`, `ambiguous`, `unknown`, or `unavailable`), `measured`, `kind` (`inline`, `same_origin`, `cross_origin`, or `unknown`), `origin_relationship`, and a sanitized `script_url` when available. Legacy events without provenance produce `unknown` with `measured: false`. The monitor samples at most the first callsite for each monitored API in a document and does not alter the event count. The stack is parsed in memory and is never exported; source code, line numbers, query strings, fragments, and credentials are omitted. A frame location is a debugging context signal and does not establish script ownership or purpose.

`behavior_purpose` is always `unknown` and `not_evaluated` in this version. A reproduced action-associated Canvas or WebGL observation is not confirmed fingerprinting, tracking, or intent.

The builder sanitizes URLs in experiment metadata, observation context, serialized link actions, and callsite context by removing query strings, fragments, and credentials. It does not export cookies, tokens, request bodies, page HTML, JavaScript source, browser profiles, raw fingerprint values, or WebGL argument values. The raw crawler report may retain the existing WebGL parameter enum for compatibility; the unified evidence finding does not include it.

The observation remains separate from purpose analysis. Callsite provenance is unavailable when no usable stack frame is present, is limited to one sample per API and document, and may identify only the immediate frame visible to the browser. The evidence still lacks API argument characteristics in the unified finding, reliable cross-event correlation beyond timestamps and replay grouping, outbound data-transmission evidence, application purpose, and independent behavior-purpose analysis. A Behavior Analysis Agent can consume the sanitized provenance as context but must not infer intent from it or from API use alone.
