import assert from "node:assert/strict";
import { outcomePercentages, summarizeOverview } from "../src/data/overview.js";

const history = { id: "history-one", kind: "historical", status: "completed", date: "2026-01-15T12:00:00Z", targetFixture: "/dynamic-panels" };
const active = { id: "job-one", kind: "live", status: "running", createdAt: "2026-01-15T11:00:00Z", targetFixture: "dynamic_panels" };
const unknown = { id: "job-two", kind: "live", status: "unexpected", createdAt: null };
const validated = {
  findingId: "history-finding", experimentId: history.id, apiMethod: "Canvas API",
  observationCategory: "newly_attributed_action", interactionPath: ["tab:Example"],
  validation: { assessment: "reproducible_action_associated", requestedRepetitions: 5, completedTrials: 5, incompleteTrials: 0 }
};
const stats = summarizeOverview([unknown, active, history], [
  validated,
  { ...validated, findingId: "duplicate", experimentId: active.id },
  { ...validated, findingId: "partial", interactionPath: ["different"], validation: { ...validated.validation, incompleteTrials: 1 } }
]);
assert.equal(stats.active, 1);
assert.equal(stats.historical, 1);
assert.equal(stats.associations, 1);
assert.equal(stats.verified, validated);
assert.equal(stats.counts.unknown, 1);
assert.equal(Object.values(stats.counts).reduce((a, b) => a + b, 0), 3);
assert.deepEqual(outcomePercentages(stats.counts, 3), {
  completed: 34, running: 33, unknown: 33, partial_failure: 0, failed: 0, starting: 0,
  queued: 0, canceled: 0, interrupted: 0, incomplete: 0
});
assert.equal(stats.activity.length, 14);
assert.equal(stats.activity.at(-1).count, 2);
assert.equal(summarizeOverview([unknown], []).activity, null);
assert.equal(summarizeOverview([], []).verified, undefined);
assert.deepEqual(outcomePercentages({ completed: 0 }, 0), { completed: 0 });
console.log("Overview check: record scope, deduplicated validations, outcome percentages and empty activity passed");
