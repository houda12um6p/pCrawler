# Validation Agent decision contract

Version `1.0` describes validation planning as a separate decision from browser observation and behavior purpose. The agent may choose only:

- `run_standard_validation`: request the existing full-path, prefix-only and no-action protocol.
- `defer_insufficient_evidence`: do not schedule an experiment because source, scope, attribution, or planning context is missing or because the planner elects to defer.
- `unsupported_action`: the raw source path contains an action that the crawler or validator does not support safely.
- `not_applicable_navigation_load`: the finding is from the destination document load rather than a final action observation.
- `not_applicable_initial_load`: the finding is an initial-load observation with no action path.
- `already_validated`: a validation report is already linked to the finding.

The only procedure is `three_condition_replay`. It runs the existing full path, prefix-only control, and no-action control; the accepted repetition count is five, matching the validator's reproducible-action assessment rule. Non-execution decisions require procedure `none` and zero repetitions. The planner cannot request browser commands, new actions, an alternate URL, different network scope, or omitted controls.

## Plan object

Each plan uses exactly these fields:

```json
{
  "validation_plan_schema_version": "1.0",
  "finding_id": "finding-existing-id",
  "decision": "run_standard_validation",
  "target_api": "HTMLCanvasElement.prototype.toDataURL",
  "interaction_path_reference": "data/raw/source_crawl.json#state-1",
  "validation_procedure": "three_condition_replay",
  "requested_repetitions": 5,
  "evidence_references": ["data/raw/source_crawl.json", "state-1"],
  "missing_information": [],
  "rationale": "The final action observation has a resolvable source path.",
  "limitations": ["Action association does not establish behavior purpose."]
}
```

The path reference is an identity pointer, not an executable path. A deterministic source resolver verifies the source crawl reference, indexed state, API, exact raw path after the evidence builder's documented URL sanitization, final action trace, and supported action sequence. It requires exactly one matching raw observation. It does not reconstruct a raw link URL from the sanitized finding.

## Deterministic eligibility and execution

Only `newly_attributed_action` findings can be eligible. The finding must have an API event, complete final-action attribution, a nonempty path, a matching source crawl/state/observation, a final action trace with the same API, and action identities recorded in each source state's supported-action list. Initial-load and navigation-load findings are not action-validation candidates. Already linked validator reports are not rerun by default.

The source crawl must use the validator's exact loopback origin and `GET`/`HEAD` policy. The operator must explicitly configure allowed link prefixes on the Validation Agent CLI for a replay path that contains links. Imported crawl allowlists and model output do not grant permission. The existing validator independently checks its loopback origin, link prefixes, safe locators, service-worker blocking, popup blocking, method policy, and redirect policy.

Planning-only is the default and does not start Chromium or navigate to a target. Execution requires `--execute`; the deterministic executor re-resolves the raw path and invokes only `scripts/validate_trigger.py` with the fixed three-condition protocol. It passes arguments without a shell. Validator reports and agent plans are separate files; the model cannot rewrite validator conditions, trial outcomes, errors, or assessment labels.

## Model and fallback

The model receives a minimized finding, an explicit deterministic eligibility summary, available source reference strings, optional Agent 2 category as a non-authoritative hypothesis, supported decision/procedure options, and the remaining plan/validation budgets. It receives no raw crawler report, HTML, JavaScript, cookies, credentials, request bodies, browser values, full stack, executable raw action path, or sensitive URL.

The contract rejects extra fields, unknown decisions, mismatched finding/API/path references, unlisted evidence references, unsafe text, unsupported procedure, wrong repetition count, and decisions inconsistent with deterministic preconditions. Scope failures and ineligible findings cannot be overridden by a model. A rejected or failed model call falls back to the deterministic planner and is recorded as a fallback, not a successful LLM plan. LLM classifications from Agent 2 are advisory and never establish purpose or exclusive validation eligibility.
