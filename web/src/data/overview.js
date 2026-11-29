export const activeStatuses = new Set(["queued", "starting", "running"]);

export const outcomes = {
  completed: ["Completed", "#14702c"],
  partial_failure: ["Partial failure", "#dca63a"],
  failed: ["Failed", "#9b4545"],
  running: ["Running", "#0b587b"],
  starting: ["Starting", "#477f98"],
  queued: ["Queued", "#8597a4"],
  canceled: ["Canceled", "#68727b"],
  interrupted: ["Interrupted", "#775e71"],
  incomplete: ["Incomplete", "#957445"],
  unknown: ["Unknown", "#b2b7bb"]
};

export const isCount = (value) => Number.isInteger(value) && value >= 0;

export function outcomePercentages(counts, total) {
  if (!total) return Object.fromEntries(Object.keys(counts).map((key) => [key, 0]));
  const rows = Object.entries(counts).map(([key, count]) => ({
    key, whole: Math.floor(count * 100 / total), remainder: (count * 100) % total
  }));
  const remaining = 100 - rows.reduce((sum, row) => sum + row.whole, 0);
  rows.sort((a, b) => b.remainder - a.remainder);
  return Object.fromEntries(rows.map(({ key, whole }, index) => [key, whole + Number(index < remaining)]));
}

export function fixtureLabel(value) {
  if (!value) return "Not recorded";
  return value.replace(/^\//, "").split(/[-_]/).map((word, index) =>
    index ? word : word.charAt(0).toUpperCase() + word.slice(1)).join(" ");
}

export function experimentTitle(experiment) {
  if (experiment.kind === "live") return experiment.targetFixture === "Not recorded"
    ? "Live experiment" : `${fixtureLabel(experiment.targetFixture)} experiment`;
  const group = experiment.runGroup;
  if (/^Phase 30 .* reproduction$/i.test(group || "")) {
    const title = group.replace(/^Phase 30 /, "");
    return title.charAt(0).toUpperCase() + title.slice(1);
  }
  const identifier = experiment.runIdentifier || "";
  if (/^ablation_/.test(group || "")) {
    const arm = identifier.replace(/^[A-Z]_/, "");
    if (arm === "deterministic") return "Deterministic ablation";
    if (/^ai_/.test(arm)) return `AI ${arm.slice(3).replaceAll("_", " ")} ablation`;
  }
  if (group && /^full_optional_qwen_/.test(identifier)) return "Qwen exploration attempt";
  return group || identifier || "Experiment";
}

export function readablePath(path) {
  return Array.isArray(path) && path.length
    ? path.map((action) => action.replace(/^(tab|details|button-name):/, "")).join(" → ")
    : "No recorded interaction path";
}

function dateOf(record) {
  const value = record.createdAt || record.date;
  return value ? Date.parse(value) : NaN;
}

export function completedAssociation(finding) {
  const replay = finding.validation;
  return replay?.assessment === "reproducible_action_associated" &&
    isCount(replay.completedTrials) && replay.completedTrials > 0 &&
    replay.completedTrials === replay.requestedRepetitions && replay.incompleteTrials === 0;
}

export function summarizeOverview(experiments, findings) {
  const ordered = [...experiments].sort((a, b) =>
    (dateOf(b) || 0) - (dateOf(a) || 0));
  const positions = new Map(ordered.map((record, index) => [record.id, index]));
  const associated = findings.filter(completedAssociation).sort((a, b) =>
    (positions.get(a.experimentId) ?? Infinity) - (positions.get(b.experimentId) ?? Infinity) ||
    a.findingId.localeCompare(b.findingId));
  const counts = Object.fromEntries(Object.keys(outcomes).map((key) => [key, 0]));
  for (const experiment of ordered) {
    counts[Object.hasOwn(counts, experiment.status) ? experiment.status : "unknown"]++;
  }
  const associations = new Set(associated.map((finding) => {
    const fixture = finding.targetFixture || ordered[positions.get(finding.experimentId)]?.targetFixture;
    return JSON.stringify([fixture?.replace(/^\//, "").replaceAll("_", "-") || finding.experimentId,
      finding.apiMethod, finding.observationCategory, finding.interactionPath]);
  }));

  const dates = ordered.map(dateOf).filter(Number.isFinite);
  const day = 86400000;
  const end = dates.length ? Math.floor(Math.max(...dates) / day) * day : null;
  const activity = end === null ? null : Array.from({ length: 14 }, (_, index) => {
    const date = end - (13 - index) * day;
    return { date, count: dates.filter((time) => time >= date && time < date + day).length };
  });
  return {
    ordered, counts, activity, verified: associated[0],
    active: ordered.filter((item) => item.kind === "live" && activeStatuses.has(item.status)).length,
    historical: ordered.filter((item) => item.kind === "historical").length,
    associations: associations.size
  };
}
