export const activeStatuses = new Set(["queued", "starting", "running"]);

export function fixtureLabel(value) {
  if (!value) return "Not recorded";
  return value.replace(/^\//, "").split(/[-_]/).map((word, index) =>
    index ? word : word.charAt(0).toUpperCase() + word.slice(1)).join(" ");
}

export function experimentTitle(experiment) {
  if (experiment.kind === "live") return experiment.targetFixture === "Not recorded"
    ? "Live experiment" : `${fixtureLabel(experiment.targetFixture)} experiment`;
  const group = experiment.runGroup;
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
