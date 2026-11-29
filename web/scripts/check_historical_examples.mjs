import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";


const WEB_ROOT = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const PROJECT_ROOT = resolve(WEB_ROOT, "..");
const sample = JSON.parse(await readFile(resolve(PROJECT_ROOT, "web_backend/historical_examples.json"), "utf8"));
const sourceDirectories = {
  "phase30-clean-reproduction": "data/raw/phase30_clean_reproduction_20261128T134956Z",
  "phase30-reproduction": "data/raw/phase30_reproduction_20261128T134735Z",
  "ablation-behavior-fallback": "data/raw/orchestrator/ablation_20261128T123832Z/C_ai_analysis",
  "ablation-deterministic": "data/raw/orchestrator/ablation_20261128T123832Z/A_deterministic",
  "ablation-ai-exploration": "data/raw/orchestrator/ablation_20261128T123832Z/B_ai_exploration",
  "qwen-exploration-failed": "data/raw/research_evaluation/full_optional_qwen_20261128T1240"
};


async function readSource(directory, filename) {
  const path = resolve(PROJECT_ROOT, directory, filename);
  return JSON.parse(await readFile(path, "utf8"));
}


function nearlyEqual(left, right) {
  return Number.isFinite(left) && Number.isFinite(right) && Math.abs(left - right) < 0.002;
}


const fullPrecisionRuns = new Set(["phase30-reproduction", "qwen-exploration-failed"]);
assert.equal(sample.experiments.length, 6);
assert.equal(sample.experiments.flatMap((item) => item.findings).length, 5);
assert.equal(sample.experiments.find((item) => item.id === "ablation-ai-exploration").reportPath, null);
assert.equal(sample.experiments.find((item) => item.id === "ablation-deterministic").reportPath, "/reports/complete_controlled.html");

for (const example of sample.experiments) {
  const directory = sourceDirectories[example.id];
  assert.ok(directory, `No source mapping for ${example.id}`);
  const report = await readSource(directory, "pipeline_report.json");
  assert.equal(example.runIdentifier, report.run_id, `${example.id} run identifier`);
  assert.equal(example.status, report.status, `${example.id} status`);
  assert.equal(example.strategy, report.configuration?.strategy_used, `${example.id} strategy`);
  if (fullPrecisionRuns.has(example.id)) {
    assert.equal(example.elapsedSeconds, report.elapsed_seconds, `${example.id} exact pipeline elapsed seconds`);
  } else {
    assert.ok(nearlyEqual(example.elapsedSeconds, report.elapsed_seconds), `${example.id} elapsed seconds`);
  }
  if (example.reportPath) {
    const html = await readFile(resolve(PROJECT_ROOT, "web_backend", example.reportPath.slice(1)), "utf8");
    assert.ok(html.includes(`Run <code>${report.run_id}</code>`), `${example.id} HTML report identifies a different run`);
  }
  assert.equal(example.browserActions, report.global_usage?.browser_actions, `${example.id} browser actions`);
  assert.equal(example.errors.length, report.errors?.length || 0, `${example.id} error count`);

  const summary = report.exploration_summary;
  if (summary) {
    assert.equal(example.statesVisited, summary.states, `${example.id} states`);
    assert.equal(example.explorationActions, summary.browser_actions, `${example.id} exploration actions`);
    assert.equal(example.apiObservationEvents, summary.api_events, `${example.id} observation count`);
  } else {
    assert.equal(example.statesVisited, null, `${example.id} unavailable state count`);
    assert.equal(example.apiObservationEvents, null, `${example.id} unavailable observation count`);
  }

  if (example.targetFixture) {
    const evidence = await readSource(directory, "research_evidence_final.json");
    const sourcePath = new URL(evidence.findings[0].observation_context.state_url).pathname;
    assert.equal(example.targetFixture, sourcePath, `${example.id} fixture route`);
    assert.equal(example.findings.length, report.findings.length, `${example.id} finding count`);
    for (const finding of example.findings) {
      const reportFinding = report.findings.find((item) => item.finding_id === finding.findingId);
      const evidenceFinding = evidence.findings.find((item) => item.finding_id === finding.findingId);
      assert.ok(reportFinding && evidenceFinding, `${example.id} finding reference`);
      assert.equal(finding.apiMethod, reportFinding.browser_observation.api_method);
      assert.equal(finding.eventCount, reportFinding.browser_observation.event_count);
      assert.equal(finding.observationCategory, reportFinding.browser_observation.observation_kind);
      assert.deepEqual(finding.interactionPath, evidenceFinding.interaction_path);
      assert.equal(finding.analysis.classification, reportFinding.behavior_analysis.analysis.classification);
      assert.equal(finding.analysis.source, reportFinding.behavior_analysis.producer);
      assert.equal(finding.analysis.proposedClassification || null, reportFinding.behavior_analysis.proposed_classification || null);
      assert.deepEqual(finding.analysis.missingEvidence, reportFinding.behavior_analysis.analysis.missing_evidence);
      const provenance = evidenceFinding.observation_context.callsite_provenance;
      if (finding.provenance) {
        assert.equal(finding.provenance.status, provenance.status);
        assert.equal(finding.provenance.kind, provenance.kind);
        assert.equal(finding.provenance.originRelationship, provenance.origin_relationship);
      }
      const validation = reportFinding.deterministic_validation?.result;
      assert.equal(finding.validation?.assessment || null, validation?.assessment || null);
      if (validation) {
        assert.equal(finding.validation.requestedRepetitions, validation.requested_runs);
        assert.equal(finding.validation.completedTrials, validation.completed_trials);
        assert.equal(finding.validation.incompleteTrials, validation.incomplete_trials);
        for (const name of ["full_path", "prefix_control", "no_action_control"]) {
          assert.deepEqual(finding.validation.conditions[name], {
            completed: validation.conditions[name].completed_trials,
            targetEventTrials: validation.conditions[name].target_event_trials
          });
        }
      }
    }
  } else {
    assert.equal(example.findings.length, 0, `${example.id} no-finding record`);
  }
  const usageKeys = { "Exploration": "exploration", "Behavior Analysis": "behavior_analysis", "Validation Planning": "validation_planning" };
  for (const usage of example.modelUsage) {
    const actual = report.model_usage?.[usageKeys[usage.component]];
    assert.ok(actual, `${example.id} component usage ${usage.component}`);
    assert.equal(usage.calls, actual.calls, `${example.id} ${usage.component} call count`);
    assert.equal(usage.accepted, actual.accepted, `${example.id} ${usage.component} accepted count`);
    assert.equal(usage.fallbacks, actual.fallbacks, `${example.id} ${usage.component} fallback count`);
  }
}

assert.equal(new Set(sample.experiments.map((item) => item.id)).size, sample.experiments.length);
const serialized = JSON.stringify(sample);
assert.ok(!serialized.includes("/mnt/c/Users/"));
assert.ok(!serialized.includes("PCRAWLER_LLM_API_KEY"));
assert.ok(!serialized.includes("Bearer "));
console.log(`verified ${sample.experiments.length} frontend examples against historical pipeline evidence`);
