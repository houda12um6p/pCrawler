import React from "react";
import { readablePath } from "./data/overview";

const labels = {
  initial_load: "Initial load",
  newly_attributed_action: "Action-associated",
  navigation_load: "Destination navigation load",
  reproducible_action_associated: "Reproducible action association",
  not_reproduced: "Action association not reproduced",
  inconclusive: "Inconclusive",
  incomplete: "Incomplete",
  likely_benign: "Likely benign",
  potentially_fingerprinting_related: "Potentially fingerprinting-related",
  insufficient_evidence: "Insufficient evidence",
  deterministic_behavior_baseline: "Deterministic behavior baseline",
  unknown: "Unknown context"
};

export function evidenceLabel(value, fallback = "Not recorded") {
  if (!value) return fallback;
  if (Object.hasOwn(labels, value)) return labels[value];
  if (!/^[a-z][a-z0-9_]*$/.test(value)) return value;
  return value[0].toUpperCase() + value.slice(1).replaceAll("_", " ");
}

export function ApiMethod({ method }) {
  if (!method) return "Not recorded";
  const parts = method.split(".");
  return <code className="method-name api-method" aria-label={method}>
    {parts.slice(0, -1).map((part, index) => <React.Fragment key={index}><span>{part}.</span><wbr /></React.Fragment>)}
    <strong>{parts.at(-1)}</strong>
  </code>;
}

export function InteractionPath({ steps }) {
  if (!steps?.length) return <span className="evidence-path">No recorded interaction path</span>;
  return <span className="evidence-path" aria-label={readablePath(steps)}>
    {steps.map((step, index) => <React.Fragment key={index}>{index > 0 && <span className="path-arrow" aria-hidden="true"> → </span>}<span>{readablePath([step])}</span></React.Fragment>)}
  </span>;
}
