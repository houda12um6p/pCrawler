import React from "react";
import { experimentTitle, fixtureLabel, isCount, outcomePercentages, outcomes, summarizeOverview } from "./data/overview";
import { ApiMethod, evidenceLabel, InteractionPath } from "./EvidenceLabels";

const lines = {
  overview: "M3 10 12 3l9 7v10h-6v-6H9v6H3z",
  experiments: "M9 3h6m-5 0v7L5 19a1 1 0 0 0 1 2h12a1 1 0 0 0 1-2l-5-9V3M8 15h8",
  plus: "M12 5v14M5 12h14",
  findings: "m12 3 9 5-9 5-9-5zM3 12l9 5 9-5M3 16l9 5 9-5",
  reports: "M6 3h8l4 4v14H6zM14 3v5h4M9 12h6m-6 4h6",
  database: "M3 6c0-4 18-4 18 0s-18 4-18 0zm0 0v12c0 4 18 4 18 0V6M3 12c0 4 18 4 18 0",
  chevron: "m6 9 6 6 6-6",
  arrow: "M4 12h15m-6-6 6 6-6 6"
};

export function Icon({ name }) {
  return <svg className="icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.65" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={lines[name]} /></svg>;
}

export function BrandMark() {
  return <svg className="wordmark-mark" viewBox="0 0 36 36" aria-hidden="true"><path fill="#075479" d="M3 11 19 3l13 6-2 12-13 7-6-3 7-4 6-3 1-5-6-3-10 5-1 14-6 3z" /></svg>;
}

function Activity({ days }) {
  if (!days) return <div className="activity"><span>Experiment activity unavailable</span></div>;
  const max = Math.max(1, ...days.map((day) => day.count));
  const end = new Intl.DateTimeFormat("en", { month: "short", day: "numeric", timeZone: "UTC" }).format(days.at(-1).date);
  return <div className="activity">
    <div className="activity-bars" role="img" aria-label={`Daily experiment counts for the 14 UTC days through ${end}: ${days.map((day) => day.count).join(", ")}`}>
      {days.map(({ date, count }) => <span key={date} title={`${new Date(date).toISOString().slice(0, 10)} UTC: ${count}`} style={{ height: `${count / max * 100}%` }} />)}
    </div>
    <span>14 days through {end}<small>Dated records · UTC</small></span>
  </div>;
}

function VerifiedObservation({ finding, experiment }) {
  if (!finding) return <section className="verified-panel"><h2>Verified observation</h2><p className="empty-state">No completed reproducible validation is available.</p></section>;
  const method = finding.apiMethod;
  const category = /WebGL/.test(method) ? "WebGL" : /Canvas/.test(method) ? "Canvas" : "Browser API";
  const conditions = [[ "full_path", "Full path" ], [ "prefix_control", "Prefix-only" ], [ "no_action_control", "No action" ]];
  return <section className="verified-panel">
    <h2><a href={`#/finding/${encodeURIComponent(finding.findingId)}`}>Verified observation</a></h2>
    <p className="section-subtitle">{fixtureLabel(finding.targetFixture || experiment?.targetFixture)} · {category} · {experiment?.kind === "live" ? "Platform job" : "Historical example"}</p>
    <dl className="verified-fields"><dt>API method</dt><dd><ApiMethod method={method} /></dd><dt>Interaction path</dt><dd><InteractionPath steps={finding.interactionPath} /></dd></dl>
    <h3>Validation protocol</h3>
    <div className="condition-bars">
      {conditions.map(([key, label]) => {
        const condition = finding.validation.conditions?.[key];
        const total = condition?.completed;
        const positive = condition?.targetEventTrials;
        const recorded = isCount(total) && isCount(positive) && positive <= total;
        return <div className="condition-bar" key={key}>
          <span>{label}</span><span className="condition-track" aria-hidden="true"><span style={{ width: `${recorded && total ? positive / total * 100 : 0}%` }} /></span>
          <span aria-label={recorded ? `${positive} target-positive of ${total} completed` : undefined}>{recorded ? `${positive} / ${total}` : "Unavailable"}</span>
        </div>;
      })}
    </div>
    <dl className="verified-fields verified-assessment"><dt>Assessment</dt><dd>Reproducible action association</dd><dt>Behavior purpose</dt><dd>{evidenceLabel(finding.analysis?.classification)}</dd></dl>
  </section>;
}

function FindingsChart({ experiments }) {
  const maxCount = experiments.reduce((max, row) => isCount(row.findingCount) ? Math.max(max, row.findingCount) : max, 0);
  const step = Math.max(1, Math.ceil(maxCount / 3));
  const levels = Math.max(2, Math.ceil(maxCount / step));
  const max = step * levels;
  return <section className="chart-panel">
    <h2>Findings by experiment</h2>
    <p className="chart-scope">Historical examples and platform jobs</p>
    {!experiments.length ? <p className="empty-state">No experiment records.</p> :
      <div className="findings-chart-scroll"><div className="findings-chart" style={{ "--chart-min-width": `${Math.min(experiments.length * 79 + 30, 2000)}px` }}>
        <div className="chart-ticks" aria-hidden="true">
          {Array.from({ length: levels + 1 }, (_, index) => <div key={index} style={{ bottom: `${index / levels * 100}%` }}><span>{index * step}</span></div>)}
        </div>
        <div className="chart-columns">
          {experiments.map((experiment) => {
            const title = experimentTitle(experiment);
            const count = isCount(experiment.findingCount) ? experiment.findingCount : null;
            return <a className="chart-column" key={experiment.id} href={`#/experiment/${encodeURIComponent(experiment.id)}`}
              aria-label={`${title}: ${count === null ? "finding count unavailable" : `${count} findings`}`} title={`${title}: ${count ?? "unavailable"}`}>
              <span className="chart-plot" aria-hidden="true">{count === null ? <span className="chart-unavailable">?</span> : <span className="chart-bar" style={{ "--bar-fraction": `${count / max * 100}%` }} />}</span>
              <span className="chart-label">{title.replace(/ reproduction$/, "").replace(/ ablation$/, "").replace(/ exploration attempt$/, " attempt").replace(/-environment$/, "-env.")}</span>
              <span className="chart-mobile-label">{title}</span>
              <span className="chart-count" aria-hidden="true">{count ?? "N/A"}</span>
            </a>;
          })}
        </div>
        <div className="chart-mobile-axis" aria-hidden="true"><span>0</span><span>{max}</span></div>
      </div></div>}
  </section>;
}

function OutcomeChart({ total, counts }) {
  const items = Object.entries(outcomes).filter(([key]) => counts[key] || ["completed", "partial_failure", "failed", "running"].includes(key));
  const percentages = outcomePercentages(counts, total);
  let offset = 0;
  return <section className="chart-panel">
    <h2>Experiment outcomes</h2><p className="chart-scope">Historical examples and platform jobs</p>
    <div className="outcome-chart">
      <div className="donut">
        <svg viewBox="0 0 128 128" aria-hidden="true">
          <circle cx="64" cy="64" r="53" fill="none" stroke="#e7e7e5" strokeWidth="18" />
          {items.map(([key, [, color]]) => {
            const size = total ? counts[key] / total * 100 : 0;
            const start = offset;
            offset += size;
            return size > 0 && <circle key={key} cx="64" cy="64" r="53" pathLength="100" fill="none" stroke={color} strokeWidth="18"
              transform="rotate(-90 64 64)" strokeDasharray={`${size} ${100 - size}`} strokeDashoffset={-start} />;
          })}
        </svg>
        <div className="donut-label"><strong>{total}</strong><span>Experiments</span></div>
      </div>
      {total ? <ul className="outcome-legend">{items.map(([key, [label, color]]) => <li key={key}>
        <span className="legend-name"><i style={{ backgroundColor: counts[key] ? color : "#e7e7e5" }} />{label}</span>
        <strong>{counts[key]}</strong><span>({percentages[key]}%)</span>
      </li>)}</ul> : <p className="muted">No experiment records.</p>}
    </div>
  </section>;
}

export default function ResearchOverview({ data, ExperimentTable }) {
  const stats = summarizeOverview(data.experiments, data.findings);
  const metrics = [
    ["Active platform runs", stats.active, "Platform jobs that are queued, starting, or running"],
    ["Historical experiments", stats.historical, "Curated historical experiment records"],
    ["Finding records", data.findings.length, "Finding records across historical examples and platform jobs"],
    ["Validated associations", stats.associations, "Distinct fixture, API, observation context and ordered path with a completed reproducible validation"]
  ];
  return <div className="research-overview">
    <div className="overview-intro">
      <div><h1 className="sr-only">Overview</h1><p className="eyebrow">Research overview</p><p>Explore interaction paths, inspect browser API observations, and verify reproducibility.</p></div>
      <a className="primary-button overview-create" href="#/new-experiment"><Icon name="plus" />New experiment</a>
    </div>
    <div className="overview-metrics">
      {metrics.map(([label, value, definition]) => <div className="overview-metric" key={label} title={definition}>
        <strong>{value}</strong><span aria-label={definition}>{label}</span>
      </div>)}
      <Activity days={stats.activity} />
    </div>
    <div className="overview-columns">
      <section className="recent-experiments">
        <div className="overview-section-heading"><div><h2>Recent experiments</h2><p>Recorded research runs and their outcomes.</p></div><a className="text-link" href="#/experiments">View all <Icon name="arrow" /></a></div>
        <ExperimentTable experiments={stats.ordered.slice(0, 5)} />
      </section>
      <VerifiedObservation finding={stats.verified} experiment={stats.ordered.find((item) => item.id === stats.verified?.experimentId)} />
    </div>
    <div className="overview-charts"><FindingsChart experiments={stats.ordered} /><OutcomeChart total={stats.ordered.length} counts={stats.counts} /></div>
  </div>;
}
