import SupplementaryEvaluation, { useEvaluation } from "./SupplementaryEvaluation";
import React, { useCallback, useEffect, useMemo, useState } from "react";
import { BrandMark, Icon } from "./WorkspaceIcons";
import { activeStatuses, experimentTitle, fixtureLabel } from "./data/overview";
import { ApiMethod, evidenceLabel, InteractionPath } from "./EvidenceLabels";
import { apiRequest, getExperimentDetail, getFinding, getFixtures, loadResearchData } from "./data/researchAdapter";


const navigation = [
  { label: "Overview", path: "/overview", icon: "overview" },
  { label: "Experiments", path: "/experiments", icon: "experiments" },
  { label: "New experiment", path: "/new-experiment", icon: "plus" },
  { label: "Findings", path: "/findings", icon: "findings" },
  { label: "Reports", path: "/reports", icon: "reports" }
];

function currentRoute() {
  const route = window.location.hash.slice(1) || "/overview";
  return route.startsWith("/") ? route : "/overview";
}


function formatDate(value) {
  if (!value) return "Not recorded";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "Not recorded";
  return new Intl.DateTimeFormat("en", { dateStyle: "medium", timeStyle: "short", timeZone: "UTC" }).format(date) + " UTC";
}


function formatDuration(value) {
  return Number.isFinite(value) ? `${value.toFixed(2)} s` : "Not recorded";
}


function strategyLabel(strategy) {
  const labels = {
    bfs: "BFS",
    random: "Random",
    novelty: "Novelty",
    fp_guided: "FP-Guided",
    agent: "Qwen Exploration",
    evidence_feedback: "Evidence feedback"
  };
  return labels[strategy] || strategy || "Not recorded";
}


function statusLabel(status) {
  return ({ queued: "Queued", starting: "Starting", running: "Running", completed: "Completed", partial_failure: "Partial failure", failed: "Failed", canceled: "Canceled", interrupted: "Interrupted", incomplete: "Incomplete" })[status] || "Unknown";
}


function observationLabel(category) {
  return evidenceLabel(category);
}


function categoryCounts(findings) {
  const counts = { initial_load: 0, newly_attributed_action: 0, navigation_load: 0, unknown: 0 };
  for (const finding of findings) {
    const category = counts[finding.observationCategory] === undefined ? "unknown" : finding.observationCategory;
    counts[category] += 1;
  }
  return counts;
}


function safeReportHref(value) {
  return typeof value === "string" && /^\/api\/v1\/reports\/[a-zA-Z0-9._-]+\/download$/.test(value);
}


function Status({ value }) {
  return <span className={`status status-${value || "unknown"}`}>{statusLabel(value)}</span>;
}


function FindingLink({ finding }) {
  const id = finding.findingId;
  const short = id.length > 22 ? `${id.slice(0, 12)}…${id.slice(-6)}` : id;
  return <a className="finding-link" href={`#/finding/${encodeURIComponent(id)}`} title={id} aria-label={`Open finding ${id}`}>{short}</a>;
}

function sharedReportPaths(experiments) {
  const seen = new Set();
  const shared = new Set();
  for (const { reportPath } of experiments) {
    if (!reportPath) continue;
    if (seen.has(reportPath)) shared.add(reportPath);
    seen.add(reportPath);
  }
  return shared;
}

function ExperimentTable({ experiments, emptyText = "No experiments match this view.", detailed = false, sharedReports }) {
  if (!experiments.length) return <div className="empty-state">{emptyText}</div>;
  return <div className="table-wrap"><table className={`data-table ${detailed ? "experiment-table" : "recent-table"}`}>
    <thead><tr><th>Experiment</th>{detailed && <th>Target fixture</th>}<th>Strategy</th><th>Status</th>{detailed && <th>Observations</th>}<th>Findings</th><th title="Pipeline duration where available; otherwise job duration.">Duration</th><th><span className="sr-only">Actions</span></th></tr></thead>
    <tbody>{experiments.map((experiment) => <tr key={experiment.id}>
      <td data-label="Experiment"><a className="row-link" href={`#/experiment/${encodeURIComponent(experiment.id)}`}>
        <span>{experimentTitle(experiment)}</span>{detailed && <small>{experiment.kind === "live" ? "Live investigation" : "Archive"} · {formatDate(experiment.createdAt || experiment.date)}</small>}
      </a></td>
      {detailed && <td data-label="Target fixture">{fixtureLabel(experiment.targetFixture)}</td>}
      <td data-label="Strategy"><span className="strategy-tag">{!detailed && experiment.strategy === "agent" ? "Qwen" : strategyLabel(experiment.strategy)}</span></td>
      <td data-label="Status"><Status value={experiment.status} /></td>
      {detailed && <td data-label="Observations">{experiment.apiObservationEvents ?? "Not recorded"}</td>}
      <td data-label="Findings">{experiment.findingCount ?? experiment.findings?.length ?? "Not recorded"}</td>
      <td data-label="Duration">{formatDuration(experiment.elapsedSeconds)}</td>
      <td className="row-actions" data-label="Actions">{detailed && safeReportHref(experiment.reportPath) && (
        sharedReports?.has(experiment.reportPath)
          ? <a href={experiment.reportPath} download aria-label={`Download shared reference linked from ${experimentTitle(experiment)}`}>Shared reference</a>
          : <a href={experiment.reportPath} download aria-label={`Download report for ${experimentTitle(experiment)}`}>Report</a>
      )}<a className="row-more" href={"#/experiment/" + encodeURIComponent(experiment.id)} aria-label={"Open " + experimentTitle(experiment) + " details"}>···</a></td>
    </tr>)}</tbody>
  </table></div>;
}


function FindingTable({ findings, experiments }) {
  if (!findings.length) return <div className="empty-state">No finding records are available.</div>;
  const titles = new Map(experiments.map((experiment) => [experiment.id, experimentTitle(experiment)]));
  return <div className="table-wrap finding-table-wrap"><table className="data-table finding-table">
    <thead><tr><th>Finding</th><th>API and path</th><th>Observation</th><th>Validation</th><th>Purpose classification</th><th>Experiment</th></tr></thead>
    <tbody>{findings.map((finding) => <tr key={finding.findingId}>
      <td data-label="Finding"><FindingLink finding={finding} /></td>
      <td className="finding-method-cell" data-label="API and path"><ApiMethod method={finding.apiMethod} /><InteractionPath steps={finding.interactionPath} /></td>
      <td data-label="Observation">{observationLabel(finding.observationCategory)}</td>
      <td data-label="Validation"><span>{evidenceLabel(finding.validation?.assessment, "Not validated")}</span>{Number.isInteger(finding.validation?.completedTrials) && <small className="cell-detail">{finding.validation.completedTrials} / {finding.validation.requestedRepetitions ?? "unknown"} repetitions</small>}</td>
      <td data-label="Purpose classification">{evidenceLabel(finding.analysis?.classification)}</td>
      <td data-label="Experiment"><a className="text-link" href={`#/experiment/${encodeURIComponent(finding.experimentId)}`}>{titles.get(finding.experimentId) || finding.experimentIdentifier}</a><small className="cell-detail">{fixtureLabel(finding.targetFixture)} · {finding.experimentId?.startsWith("job-") ? "Live investigation" : "Archive"}</small></td>
    </tr>)}</tbody>
  </table></div>;
}


function Experiments({ data }) {
  const [query, setQuery] = useState("");
  const [tab, setTab] = useState("exploration");
  const records = useMemo(() => data.experiments.filter(item => item.kind === (tab === "archive" ? "historical" : "live")), [data.experiments, tab]);
  const filtered = useMemo(() => {
    const normalized = query.trim().toLowerCase();
    if (!normalized) return records;
    return records.filter((experiment) => [experimentTitle(experiment), experiment.runIdentifier, experiment.runGroup, experiment.targetFixture, experiment.kind, experiment.strategy, statusLabel(experiment.status)].join(" ").toLowerCase().includes(normalized));
  }, [records, query]);
  return <>
    <PageHeading title="Experiments" description="Research results and investigation records." />
    <div className="evaluation-tabs" aria-label="Experiment views">{[["exploration", "Exploration evaluation"], ["models", "LLM evaluation"], ["live", "Live investigations"], ["archive", "Archive"]].map(([id, label]) => <button type="button" className={id === "archive" ? "secondary-button archive-tab" : "secondary-button"} aria-pressed={tab === id} key={id} onClick={() => setTab(id)}>{label}</button>)}</div>
    {tab === "exploration" || tab === "models" ? <SupplementaryEvaluation view={tab} /> : <section className="content-section">
      <div className="section-heading"><div><h2>{tab === "archive" ? "Archived investigations" : "Investigation records"}</h2></div>
        <label className="search-field"><span>Search experiments</span><input type="search" value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Run, fixture, or strategy" /></label>
      </div>
      <ExperimentTable experiments={filtered} emptyText="No experiment records match that search." detailed sharedReports={sharedReportPaths(data.experiments)} />
    </section>}
  </>;
}


function Findings({ data }) {
  const [archive, setArchive] = useState(false);
  const ids = new Set(data.experiments.filter(item => item.kind === (archive ? "historical" : "live")).map(item => item.id));
  const findings = data.findings.filter(item => ids.has(item.experimentId));
  return <>
      <PageHeading title="Findings" description="API observations and behavior assessments." />
    <section className="content-section"><div className="section-heading"><div><h2>Research findings</h2><p>{findings.length} recorded {findings.length === 1 ? "finding" : "findings"} · {archive ? "Archive" : "Live investigations"}</p></div></div>
      <div className="evaluation-tabs"><button className="secondary-button" aria-pressed={!archive} onClick={() => setArchive(false)}>Live investigations</button><button className="secondary-button" aria-pressed={archive} onClick={() => setArchive(true)}>Archive</button></div>
      <FindingTable findings={findings} experiments={data.experiments} />
    </section>
    <p className="quiet-note"><abbr title="Instrumentation records attempted API calls. It does not verify successful completion or fingerprinting purpose.">Observations record attempted API calls.</abbr></p>
  </>;
}


function Reports({ data }) {
  const [archive, setArchive] = useState(false);
  const [evaluation] = useEvaluation();
  const reports = data.reports.filter(report => report.id.startsWith(archive ? "historical-" : "job-"));
  return <>
    <PageHeading title="Reports" description="Evaluation records and investigation reports." />
    <section className="content-section"><h2>Research evaluation</h2><p>Run summaries and model results. Individual benchmark reports are unavailable.</p>{evaluation?.available ? <a className="text-link" href="/api/v1/supplementary-evaluation/download" download>Download JSON</a> : <p role="status">{evaluation ? "Evaluation export unavailable." : "Loading evaluation…"}</p>}</section>
    <div className="evaluation-tabs"><button className="secondary-button" aria-pressed={!archive} onClick={() => setArchive(false)}>Investigation reports</button><button className="secondary-button" aria-pressed={archive} onClick={() => setArchive(true)}>Archive reports</button></div>
    <section className="content-section"><div className="section-heading"><div><h2>{archive ? "Archive reports" : "Live investigation reports"}</h2></div></div>
      {reports.length ? <div className="report-list">{reports.map((report) => {
        const sources = data.experiments.filter((experiment) => experiment.reportPath === report.href);
        return <article className="report-row" key={report.id}>
        <div><h3>{report.name}</h3><p>{report.type}</p>
          {sources.length > 1 && <p className="shared-report-note">Shared report</p>}
          {sources.map((experiment) => <p key={experiment.id}><a className="text-link" href={"#/experiment/" + encodeURIComponent(experiment.id)}>{experimentTitle(experiment)}</a><span className="separator">·</span>{statusLabel(experiment.status)}</p>)}
        </div>
        <span className="availability"><span className="availability-dot" />{report.availability}</span>
        {safeReportHref(report.href) ? <a className="open-report" href={report.href} download>{sources.length > 1 ? "Download shared report" : "Download report"}</a> : <span className="muted">Not available</span>}
      </article>;
      })}</div> : <div className="empty-state">No reports are available.</div>}
    </section>
  </>;
}


function PageHeading({ title, description, back }) {
  return <div className="page-heading">
    {back && <a className="back-link" href={back.href}>← {back.label}</a>}
    <h1>{title}</h1><p>{description}</p>
  </div>;
}



function SummaryItem({ label, value }) {
  return <div className="summary-item"><span>{label}</span><strong>{value ?? "Not recorded"}</strong></div>;
}


function ObservationList({ findings, eventCount }) {
  if (!findings.length) {
    return <div className="empty-state">No finding records were produced. {eventCount === 0 ? "No API observations were recorded in this run; that does not establish absence outside the configured instrumentation." : "Observation details are not recorded in this summary."}</div>;
  }
  const counts = categoryCounts(findings);
  return <>
    <div className="category-strip" aria-label="Observation categories">
      {["initial_load", "newly_attributed_action", "navigation_load"].map((category) => <div className="category-count" key={category}><span>{observationLabel(category)}</span><strong>{counts[category]}</strong></div>)}
    </div>
    <div className="observation-list">{findings.map((finding) => <article className="observation-row" key={finding.findingId}>
      <div className="observation-main"><span className={`category-pill category-${finding.observationCategory}`}>{observationLabel(finding.observationCategory)}</span><ApiMethod method={finding.apiMethod} /><p>{finding.eventCount ?? "Not recorded"} event{finding.eventCount === 1 ? "" : "s"}</p><InteractionPath steps={finding.interactionPath} /></div>
      <div className="provenance"><span>Callsite provenance</span><strong>{finding.provenance?.status === "measured" ? `Measured · ${evidenceLabel(finding.provenance.kind, "Kind not recorded")} · ${evidenceLabel(finding.provenance.originRelationship, "Origin not recorded")}` : "Not recorded"}</strong></div>
    </article>)}</div>
  </>;
}


function ValidationPanel({ validation }) {
  if (!validation) return <div className="not-validated"><strong>Not validated</strong><span>No deterministic validation outcome is recorded for this finding.</span></div>;
  const conditions = validation.conditions || {};
  const labels = { full_path: "Full path", prefix_control: "Prefix-only control", no_action_control: "No-action control" };
  return <>
    <div className="validation-summary"><div><span>Validator assessment</span><strong>{evidenceLabel(validation.assessment)}</strong></div><div><span>Completed / requested</span><strong>{validation.completedTrials ?? "Not recorded"} / {validation.requestedRepetitions ?? "Not recorded"}</strong></div><div><span>Incomplete trials</span><strong>{validation.incompleteTrials ?? "Not recorded"}</strong></div></div>
    <div className="condition-list">{["full_path", "prefix_control", "no_action_control"].map((key) => {
      const condition = conditions[key];
      return <div className="condition-row" key={key}><span>{labels[key]}</span><span>{condition ? `${condition.targetEventTrials ?? "Not recorded"} target-event trials` : "Not recorded"}</span><span>{condition ? `${condition.completed ?? "Not recorded"} completed` : "Not recorded"}</span></div>;
    })}</div>
  </>;
}


function AnalysisPanel({ analysis }) {
  if (!analysis) return <div className="empty-state">Behavior analysis was not recorded.</div>;
  return <div className="analysis-panel">
    <div className="analysis-top"><div><span className="field-label">Accepted classification</span><strong>{evidenceLabel(analysis.classification)}</strong></div><div><span className="field-label">Decision source</span><strong>{evidenceLabel(analysis.source)}</strong></div></div>
    {analysis.proposedClassification && <p className={`proposal ${analysis.proposalStatus === "rejected" ? "proposal-rejected" : ""}`}><span>Model proposal </span><strong>{evidenceLabel(analysis.proposedClassification)}</strong> · {evidenceLabel(analysis.proposalStatus, "Status not recorded")}</p>}
    <div className="analysis-columns"><div><h4>Supporting evidence</h4>{analysis.supportingEvidence?.length ? <ul>{analysis.supportingEvidence.map((item, index) => <li key={index}>{item}</li>)}</ul> : <p className="muted">No supporting purpose evidence recorded.</p>}</div>
      <div><h4>Missing context</h4>{analysis.missingEvidence?.length ? <ul>{analysis.missingEvidence.map((item) => <li key={item}>{evidenceLabel(item)}</li>)}</ul> : <p className="muted">No missing fields recorded.</p>}</div></div>
    {analysis.limitations?.length > 0 && <div className="limitations"><h4>Interpretation limitations</h4><ul>{analysis.limitations.map((item, index) => <li key={index}>{item}</li>)}</ul></div>}
  </div>;
}


function NewExperiment({ csrfToken, workerAvailable, llmAvailable, modelLabel, onCreated, onExpired }) {
  const [fixtures, setFixtures] = useState([]);
  const [fixtureError, setFixtureError] = useState("");
  const [fixtureId, setFixtureId] = useState("dynamic_panels");
  const [strategy, setStrategy] = useState("bfs");
  const [seed, setSeed] = useState(42);
  const [depth, setDepth] = useState(2);
  const [runtime, setRuntime] = useState(600);
  const applyPreset = (id, cap, replay) => {
    setFixtureId(id); setStrategy("bfs"); setSeed(42); setDepth(id === "dynamic_panels" ? 2 : 3);
    setMaxExpansions(cap); setMaxStates(20); setMaxFindings(1); setMaxBrowserActions(id === "dynamic_panels" ? 27 : 60);
    setRuntime(600); setValidationEnabled(replay); setAiModes([]);
  };
  const [maxStates, setMaxStates] = useState(20);
  const [maxExpansions, setMaxExpansions] = useState(10);
  const [maxFindings, setMaxFindings] = useState(10);
  const [maxBrowserActions, setMaxBrowserActions] = useState(120);
  const [maxLlmCalls, setMaxLlmCalls] = useState(4);
  const [validationEnabled, setValidationEnabled] = useState(false);
  const [aiModes, setAiModes] = useState([]);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");
  const [previousSubmission, setPreviousSubmission] = useState(null);
  const needsModel = strategy === "agent" || aiModes.length > 0;
  const fixture = fixtures.find((item) => item.id === fixtureId);
  useEffect(() => {
    let active = true;
    getFixtures().then((items) => {
      if (active) {
        setFixtures(items);
        if (items.length) setFixtureId(current =>
          items.some(item => item.id === current) ? current : items[0].id
        );
      }
    }).catch((reason) => {
      if (!active) return;
      if (reason.status === 401) onExpired();
      else setFixtureError(reason.message);
    });
    return () => { active = false; };
  }, [onExpired]);
  const toggleMode = (mode) => setAiModes((current) => current.includes(mode) ? current.filter((item) => item !== mode) : [...current, mode]);
  const submit = async (event) => {
    event.preventDefault();
    if (submitting || !workerAvailable || !fixture) return;
    setError("");
    setSubmitting(true);
    const body = {
      fixture_id: fixtureId,
      strategy,
      seed: Number(seed), max_depth: Number(depth), wall_clock_seconds: Number(runtime),
      max_states: Number(maxStates),
      max_expansions: Number(maxExpansions),
      max_findings: Number(maxFindings),
      max_browser_actions: Number(maxBrowserActions),
      max_llm_calls: needsModel ? Number(maxLlmCalls) : 0,
      validation_enabled: validationEnabled && fixture.validation_supported === true,
      ai_modes: aiModes
    };
    try {
      const payload = JSON.stringify(body);
      const key = previousSubmission?.payload === payload ? previousSubmission.key : crypto.randomUUID().replaceAll("-", "");
      setPreviousSubmission({ key, payload });
      const result = await apiRequest("/api/v1/experiments", { method: "POST", headers: { "Content-Type": "application/json", "X-CSRF-Token": csrfToken, "Idempotency-Key": key }, body: payload });
      onCreated(result.experiment_id);
    } catch (reason) {
      if (reason.status === 401) onExpired();
      else setError(reason.message || "Experiment could not be submitted.");
    } finally {
      setSubmitting(false);
    }
  };
  return <>
    <PageHeading title="New experiment" description="Configure a local investigation." back={{ href: "#/experiments", label: "Experiments" }} />
    <section className="content-section form-section">
      <form className="research-form" onSubmit={submit}>
        <div className="evaluation-tabs">{[["research_store", 8, false, "Research-store exploration"], ["feedback_benchmark", 4, false, "Feedback-benchmark exploration"], ["dynamic_panels", 6, true, "Dynamic Panels replay"]].filter(([id]) => fixtures.some(fixture => fixture.id === id)).map(([id, cap, replay, label]) => <button className="secondary-button" type="button" key={id} onClick={() => applyPreset(id, cap, replay)}>{label}</button>)}</div>
        {fixtureError && <p className="form-error" role="alert">Fixtures unavailable: {fixtureError}</p>}
        <div className="form-grid form-targets"><label className="form-field"><span>Research fixture</span><select value={fixtureId} onChange={(event) => { setFixtureId(event.target.value); setValidationEnabled(false); }} disabled={!fixtures.length} required>
          {fixtures.map((item) => <option value={item.id} key={item.id}>{item.label}</option>)}
        </select></label>
        <label className="form-field"><span>Exploration strategy</span><select value={strategy} onChange={(event) => setStrategy(event.target.value)}>
          <option value="bfs">BFS</option><option value="random">Random</option><option value="novelty">Novelty</option><option value="fp_guided">FP-Guided</option><option value="agent" disabled={!llmAvailable}>Qwen exploration</option>
        </select></label></div>
        <div className="form-grid">
          <label className="form-field"><span>Maximum states</span><input type="number" min="1" max="20" value={maxStates} onChange={(event) => setMaxStates(event.target.value)} required /></label>
          <label className="form-field"><span>Maximum expansions</span><input type="number" min="1" max="16" list="paper-caps" value={maxExpansions} onChange={(event) => setMaxExpansions(event.target.value)} required /></label>
          <label className="form-field"><span>Finding limit</span><input type="number" min="1" max="10" value={maxFindings} onChange={(event) => setMaxFindings(event.target.value)} required /></label>
          <label className="form-field"><span>Browser-action budget</span><input type="number" min="1" max="120" value={maxBrowserActions} onChange={(event) => setMaxBrowserActions(event.target.value)} required /></label>
        </div>
        <datalist id="paper-caps"><option value="4" /><option value="8" /><option value="16" /></datalist>
        <div className="form-grid"><label className="form-field">Seed<select value={seed} onChange={event => setSeed(event.target.value)}>{[42, 43, 44].map(value => <option key={value}>{value}</option>)}</select></label><label className="form-field">Maximum depth<input type="number" min="0" max="3" required value={depth} onChange={event => setDepth(event.target.value)} /></label><label className="form-field">Runtime limit (s)<input type="number" min="30" max="600" required value={runtime} onChange={event => setRuntime(event.target.value)} /></label></div>
        <fieldset className="form-fieldset"><legend>AI agents {!llmAvailable && <span className="muted availability-note">Unavailable</span>}</legend>
          {llmAvailable && <p className="muted">Configured model: {modelLabel || "Server default"}</p>}
          <label className="check-field"><input type="checkbox" checked={aiModes.includes("behavior_analysis")} onChange={() => toggleMode("behavior_analysis")} disabled={!llmAvailable} /><span>AI behavior analysis</span></label>
          <label className="check-field"><input type="checkbox" checked={aiModes.includes("validation_planning")} onChange={() => toggleMode("validation_planning")} disabled={!llmAvailable} /><span>AI validation planning</span></label>
          {needsModel && <label className="form-field model-budget"><span>Model-call limit</span><input type="number" min="1" max="8" value={maxLlmCalls} onChange={(event) => setMaxLlmCalls(event.target.value)} required /></label>}
        </fieldset>
        <fieldset className="form-fieldset"><legend>Controlled replay</legend>
          <label className="check-field"><input type="checkbox" checked={validationEnabled} disabled={!fixture?.validation_supported} onChange={(event) => setValidationEnabled(event.target.checked)} /><span>Enable controlled replay</span></label>
          {fixture?.validation_supported === false && <small>Unavailable for this fixture</small>}
        </fieldset>
        {!workerAvailable && <p className="form-warning" role="status">Worker unavailable. Start it to submit an investigation.</p>}
        {error && <p className="form-error" role="alert">{error}</p>}
        <div className="form-actions"><button className="primary-button" type="submit" disabled={submitting || !workerAvailable || !fixtures.length}>{submitting ? "Submitting…" : "Submit experiment"}</button><a className="text-link" href="#/experiments">Cancel</a></div>
      </form>
    </section>
  </>;
}


function Login({ onLogin, backendError }) {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const submit = async (event) => {
    event.preventDefault();
    if (busy) return;
    setBusy(true);
    setError("");
    try {
      const csrf = await apiRequest("/api/v1/auth/csrf");
      const result = await apiRequest("/api/v1/auth/login", { method: "POST", headers: { "Content-Type": "application/json", "X-CSRF-Token": csrf.csrf_token }, body: JSON.stringify({ username, password }) });
      setPassword("");
      onLogin(result);
    } catch (reason) {
      setPassword("");
      setError(reason.message || "Sign-in failed.");
    } finally {
      setBusy(false);
    }
  };
  return <main className="login-shell"><section className="login-panel">
    <a className="wordmark login-wordmark" href="#/overview" aria-label="pCrawler"><BrandMark /><span>pCrawler</span></a>
    <h1>Research workspace</h1><p>Sign in to pCrawler.</p>
    {backendError && <p className="form-error" role="alert">Research API unavailable. Start the local backend and retry.</p>}
    <form className="research-form" onSubmit={submit}>
      <label className="form-field"><span>Username</span><input autoComplete="username" value={username} onChange={(event) => setUsername(event.target.value)} required maxLength="120" /></label>
      <label className="form-field"><span>Password</span><input type="password" autoComplete="current-password" value={password} onChange={(event) => setPassword(event.target.value)} required maxLength="1024" /></label>
      {error && <p className="form-error" role="alert">{error}</p>}
      {backendError ? <button className="secondary-button" type="button" onClick={() => window.location.reload()}>Retry connection</button> : <button className="primary-button" type="submit" disabled={busy}>{busy ? "Signing in…" : "Sign in"}</button>}
    </form>
  </section></main>;
}


function ExperimentDetail({ experiment, onCancel, canceling, cancelError, sharedReports }) {
  if (!experiment) return <NotFound title="Experiment not found" />;
  const pending = experiment.kind === "live" && activeStatuses.has(experiment.status);
  const findings = (experiment.findings || []).map((finding) => ({ ...finding, experimentId: experiment.id, experimentIdentifier: experiment.runIdentifier }));
  return <>
    <PageHeading title="Experiment detail" description={experiment.kind === "live" ? "Live investigation" : "Archived investigation"} back={{ href: "#/experiments", label: "Experiments" }} />
    <section className="detail-section"><div className="section-heading"><div><h2>Experiment overview</h2><p className="run-id">{experiment.runIdentifier}</p></div><Status value={experiment.status} /></div>
      <div className="summary-grid"><SummaryItem label="Target fixture" value={experiment.targetFixtureLabel || experiment.targetFixture || "Not recorded"} /><SummaryItem label="Strategy" value={strategyLabel(experiment.strategy)} /><SummaryItem label="Created" value={formatDate(experiment.createdAt || experiment.date)} /><SummaryItem label="Started" value={formatDate(experiment.startedAt)} /><SummaryItem label="States visited" value={experiment.statesVisited ?? "Not recorded"} /><SummaryItem label="Browser actions" value={experiment.browserActions ?? "Not recorded"} /><SummaryItem label="Elapsed time" value={formatDuration(experiment.elapsedSeconds)} /><SummaryItem label="Current stage" value={experiment.currentStage || "Not recorded"} /></div>
      {experiment.config && <div className="configuration-summary"><strong>Requested configuration</strong><span>{strategyLabel(experiment.config.strategy)} · {experiment.config.max_states ?? "Not recorded"} state limit · {experiment.config.max_expansions ?? "Not recorded"} expansion limit · validation {experiment.config.validation_enabled ? "requested" : "not requested"}</span></div>}
      {experiment.kind === "live" && <div className="job-actions">
        {experiment.canCancel && <button className="secondary-button" type="button" onClick={onCancel} disabled={canceling}>{canceling ? "Requesting cancellation…" : "Cancel experiment"}</button>}
        {cancelError && <p className="form-error" role="alert">{cancelError}</p>}
        {safeReportHref(experiment.reportPath) && <a className="text-link" href={experiment.reportPath} download>Download research report</a>}
      </div>}
      {experiment.kind !== "live" && (
        !safeReportHref(experiment.reportPath)
          ? <p className="muted">Report unavailable for this investigation.</p>
          : sharedReports?.has(experiment.reportPath)
          ? <p><a className="text-link" href={experiment.reportPath} download>Download shared reference report</a></p>
          : <p><a className="text-link" href={experiment.reportPath} download>Download research report</a></p>
      )}
      {experiment.errors?.length > 0 && <div className="error-note"><strong>Recorded stage issue</strong><ul>{experiment.errors.map((error, index) => <li key={index}>{typeof error === "string" ? error : [error?.stage, error?.category].filter(Boolean).join(": ") || "Unspecified issue"}</li>)}</ul></div>}
    </section>
    <section className="detail-section"><div className="section-heading"><div><h2>Observations</h2><p>{experiment.apiObservationEvents == null ? (pending ? "Observations pending." : "API event count unavailable.") : experiment.apiObservationEvents + " recorded API events."}</p></div></div>
      {pending && !findings.length ? <p className="empty-state">Awaiting observations.</p> : <ObservationList findings={findings} eventCount={experiment.apiObservationEvents} />}
    </section>
    <section className="detail-section"><div className="section-heading"><div><h2>Research findings</h2></div></div>
      {findings.length ? <div className="detail-findings">{findings.map((finding) => <article className="detail-finding" key={finding.findingId}>
        <div className="finding-title"><div><span className="field-label">Stable finding identifier</span><FindingLink finding={finding} /></div><span className="category-pill category-newly_attributed_action">{observationLabel(finding.observationCategory)}</span></div>
        <div className="finding-structure"><div><h3>Behavior analysis</h3><AnalysisPanel analysis={finding.analysis} /></div><div><h3>Validation</h3><ValidationPanel validation={finding.validation} /></div></div>
        <p className="source-ref">Source reference: <code>{finding.sourceReference || "Not recorded"}</code></p>
      </article>)}</div> : <div className="empty-state">{pending ? "Finding records are pending." : "No findings were recorded for this run."}</div>}
    </section>
    {experiment.stages?.length > 0 && <section className="detail-section"><h2>Recorded pipeline stages</h2><ol>{experiment.stages.map((stage, index) => <li key={index}>{evidenceLabel(stage.name)} · {evidenceLabel(stage.status)}</li>)}</ol></section>}
    {experiment.modelUsage?.length > 0 && <section className="detail-section"><h2>Agent decisions</h2><div className="table-wrap"><table className="data-table compact-table"><thead><tr><th>Component</th><th>Mode</th><th>Calls</th><th>Accepted</th><th>Fallbacks</th></tr></thead><tbody>{experiment.modelUsage.map((item) => <tr key={item.component}><td data-label="Component">{item.component}</td><td data-label="Mode">{item.mode}</td><td data-label="Calls">{item.calls}</td><td data-label="Accepted">{item.accepted}</td><td data-label="Fallbacks">{item.fallbacks}</td></tr>)}</tbody></table></div></section>}
  </>;
}


function FindingDetail({ finding }) {
  if (!finding) return <NotFound title="Finding not found" />;
  return <>
    <PageHeading title="Finding detail" description="Observation, evidence, and replay." back={{ href: "#/findings", label: "Findings" }} />
    <section className="detail-section finding-overview"><div className="section-heading"><div><h2>Observed browser API activity</h2><p className="run-id">{finding.findingId}</p></div><span className="category-pill">{observationLabel(finding.observationCategory)}</span></div>
      <div className="summary-grid"><SummaryItem label="API method" value={<ApiMethod method={finding.apiMethod} />} /><SummaryItem label="Event count" value={finding.eventCount ?? "Not recorded"} /><SummaryItem label="Interaction path" value={<InteractionPath steps={finding.interactionPath} />} /><SummaryItem label="Callsite provenance" value={finding.provenance?.status === "measured" ? `${evidenceLabel(finding.provenance.kind)}; ${evidenceLabel(finding.provenance.originRelationship)}` : "Not recorded"} /><SummaryItem label="Source experiment" value={<a className="text-link" href={`#/experiment/${encodeURIComponent(finding.experimentId)}`}>{finding.experimentIdentifier}</a>} /><SummaryItem label="Source evidence" value={finding.sourceReference || "Not recorded"} /><SummaryItem label="Event timestamps (ms)" value={finding.timestampsMs?.length ? finding.timestampsMs.map(value => value.toFixed(1)).join(", ") : "Not recorded"} /></div>
    </section>
    <section className="detail-section"><h2>Behavior analysis</h2><AnalysisPanel analysis={finding.analysis} />{finding.analysis?.contradictingEvidence?.length > 0 && <><h3>Contradicting evidence</h3><ul>{finding.analysis.contradictingEvidence.map((item, index) => <li key={index}>{item}</li>)}</ul></>}</section>
    <section className="detail-section"><h2>Deterministic validation</h2>{finding.replayEligible != null && <p className="muted">{finding.replayEligible ? "Eligible for standard replay" : "Ineligible for standard replay"}</p>}<ValidationPanel validation={finding.validation} /></section>
    <p className="scope-note">Replay tests action association only.</p>
  </>;
}


function NotFound({ title = "Page not found" }) {
  return <section className="empty-state"><h2>{title}</h2><p>This record is unavailable.</p><a className="text-link" href="#/overview">Return to overview</a></section>;
}


function routeInfo(route) {
  const parts = route.split("/").filter(Boolean);
  if (parts.length === 1 && ["overview", "experiments", "new-experiment", "findings", "reports"].includes(parts[0])) return { page: parts[0] };
  if (parts.length === 2 && ["experiment", "finding"].includes(parts[0])) {
    try {
      return { page: parts[0], id: decodeURIComponent(parts[1]) };
    } catch {
      return { page: "not-found" };
    }
  }
  return { page: "not-found" };
}


export default function App() {
  const [route, setRoute] = useState(currentRoute);
  const [authState, setAuthState] = useState("loading");
  const [session, setSession] = useState(null);
  const [data, setData] = useState(null);
  const [loadError, setLoadError] = useState("");
  const [detail, setDetail] = useState(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [detailError, setDetailError] = useState("");
  const [canceling, setCanceling] = useState(false);
  const [cancelError, setCancelError] = useState("");
  const [logoutError, setLogoutError] = useState("");
  const endSession = useCallback(() => {
    setSession(null);
    setData(null);
    setAuthState("logged_out");
  }, []);
  useEffect(() => {
    const updateRoute = () => setRoute(currentRoute());
    window.addEventListener("hashchange", updateRoute);
    window.addEventListener("popstate", updateRoute);
    apiRequest("/api/v1/session").then((result) => {
      setSession(result.authenticated ? result : null);
      setAuthState(result.authenticated ? "authenticated" : "logged_out");
    }).catch(() => setAuthState("unavailable"));
    return () => {
      window.removeEventListener("hashchange", updateRoute);
      window.removeEventListener("popstate", updateRoute);
    };
  }, []);
  useEffect(() => {
    if (authState !== "authenticated") return undefined;
    let active = true;
    const verifySession = async () => {
      try {
        const currentSession = await apiRequest("/api/v1/session");
        if (!active) return;
        if (!currentSession.authenticated) {
          setSession(null);
          setData(null);
          setAuthState("logged_out");
        } else setSession(currentSession);
      } catch (error) {
        if (active && error.status === 401) {
          setSession(null);
          setData(null);
          setAuthState("logged_out");
        }
      }
    };
    const expires = session?.expires_at ? new Date(session.expires_at).getTime() : NaN;
    const timer = Number.isFinite(expires) ? window.setTimeout(verifySession, Math.max(0, expires - Date.now())) : null;
    window.addEventListener("focus", verifySession);
    return () => {
      active = false;
      if (timer !== null) window.clearTimeout(timer);
      window.removeEventListener("focus", verifySession);
    };
  }, [authState, session?.expires_at]);
  const hasActiveJobs = Boolean(data?.experiments?.some((item) => ["queued", "starting", "running"].includes(item.status)));
  useEffect(() => {
    if (authState !== "authenticated" || !hasActiveJobs || routeInfo(route).page === "experiment") return undefined;
    let active = true;
    const refresh = async () => {
      try {
        const current = await loadResearchData();
        if (active) setData(current);
      } catch (error) {
        if (active && error.status === 401) {
          setSession(null);
          setData(null);
          setAuthState("logged_out");
        }
      }
    };
    const timer = window.setInterval(refresh, 2000);
    return () => {
      active = false;
      window.clearInterval(timer);
    };
  }, [authState, hasActiveJobs, route]);
  useEffect(() => {
    if (authState !== "authenticated") return undefined;
    let active = true;
    setLoadError("");
    loadResearchData().then((result) => { if (active) setData(result); }).catch((error) => {
      if (!active) return;
      if (error.status === 401) {
        setSession(null);
        setAuthState("logged_out");
      } else {
        setLoadError(error.message || "Research data could not be loaded.");
      }
    });
    return () => { active = false; };
  }, [authState, route]);
  useEffect(() => {
    if (authState !== "authenticated" || !data) return undefined;
    const current = routeInfo(route);
    if (current.page !== "experiment") {
      setDetail(null);
      setDetailError("");
      return undefined;
    }
    let active = true;
    let timer = null;
    setDetail(null);
    setDetailError("");
    setDetailLoading(true);
    const poll = async () => {
      try {
        const result = await getExperimentDetail(current.id);
        if (!active) return;
        if (result.findings?.length) {
          setData(currentData => currentData ? {
            ...currentData,
            findings: [...currentData.findings.filter(item => item.experimentId !== result.id),
              ...result.findings.map(item => ({ ...item, experimentId: result.id, experimentIdentifier: result.runIdentifier }))],
          } : currentData);
        }
        setDetail(result);
        setDetailLoading(false);
        if (["queued", "starting", "running"].includes(result.status)) timer = window.setTimeout(poll, 1500);
        else loadResearchData().then((updated) => { if (active) setData(updated); }).catch(() => {});
      } catch (error) {
        if (!active) return;
        setDetailLoading(false);
        if (error.status === 401) {
          setSession(null);
          setAuthState("logged_out");
        } else setDetailError(error.message || "Experiment details could not be loaded.");
      }
    };
    poll();
    return () => { active = false; if (timer) window.clearTimeout(timer); };
  }, [authState, route, data?.experiments?.length]);

  const handleLogin = (result) => {
    setSession(result);
    setAuthState("authenticated");
    setData(null);
    setLoadError("");
    setLogoutError("");
    window.location.hash = "#/overview";
  };

  const logout = async () => {
    setLogoutError("");
    try {
      await apiRequest("/api/v1/auth/logout", { method: "POST", headers: { "X-CSRF-Token": session?.csrf_token || "" } });
      setSession(null);
      setData(null);
      setAuthState("logged_out");
      window.location.hash = "#/overview";
    } catch (error) {
      if (error.status === 401) {
        setSession(null);
        setData(null);
        setAuthState("logged_out");
      } else setLogoutError(error.message || "Sign-out could not be confirmed.");
    }
  };

  const cancelExperiment = async () => {
    if (!detail?.canCancel || canceling) return;
    setCanceling(true);
    setCancelError("");
    try {
      await apiRequest(`/api/v1/experiments/${encodeURIComponent(detail.id)}/cancel`, { method: "POST", headers: { "X-CSRF-Token": session?.csrf_token || "" } });
      setDetail(await getExperimentDetail(detail.id));
    } catch (error) {
      if (error.status === 401) {
        setSession(null);
        setAuthState("logged_out");
      } else setCancelError(error.message || "Cancellation could not be requested.");
    } finally {
      setCanceling(false);
    }
  };

  const current = routeInfo(route);
  const activePage = current.page === "experiment" ? "experiments" : current.page === "finding" ? "findings" : current.page;
  let title = ({ overview: "Overview", experiments: "Experiments", "new-experiment": "New experiment", findings: "Findings", reports: "Reports", experiment: "Experiment detail", finding: "Finding detail" })[current.page] || "Overview";
  if (authState === "loading") return <main className="login-shell"><div className="loading-state" role="status">Connecting to the private research platform…</div></main>;
  if (authState !== "authenticated") return <Login onLogin={handleLogin} backendError={authState === "unavailable"} />;
  let content = <div className="loading-state" role="status">Loading research records…</div>;
  if (loadError) content = <div className="empty-state" role="alert"><h2>Research data unavailable</h2><p>{loadError}</p><button className="secondary-button" onClick={async () => { setLoadError(""); try { setData(await loadResearchData()); } catch (error) { if (error.status === 401) endSession(); else setLoadError(error.message || "Research data could not be loaded."); } }}>Retry</button></div>;
  else if (data) {
    if (current.page === "overview") content = <><PageHeading title="Overview" description="Browser API observation and guarded model evaluation." /><div className="evaluation-tabs"><a className="secondary-button" href="#/experiments">Explore evaluation</a><a className="primary-button" href="#/new-experiment">New experiment</a></div><SupplementaryEvaluation /><section className="content-section"><h2>Local investigations</h2><ExperimentTable experiments={data.experiments.filter(item => item.kind === "live").slice(0, 5)} emptyText="No live investigations yet." /></section></>;
    else if (current.page === "experiments") content = <Experiments data={data} />;
    else if (current.page === "new-experiment") content = <NewExperiment csrfToken={session?.csrf_token} workerAvailable={data.workerAvailable} llmAvailable={session?.llm_available} modelLabel={session?.model_label} onExpired={endSession} onCreated={(id) => { window.location.hash = `#/experiment/${encodeURIComponent(id)}`; }} />;
    else if (current.page === "findings") content = <Findings data={data} />;
    else if (current.page === "reports") content = <Reports data={data} />;
    else if (current.page === "experiment") content = detailLoading ? <div className="loading-state" role="status">Loading experiment details…</div> : detailError ? <div className="empty-state" role="alert">{detailError}</div> : <ExperimentDetail experiment={detail} onCancel={cancelExperiment} canceling={canceling} cancelError={cancelError} sharedReports={sharedReportPaths(data.experiments)} />;
    else if (current.page === "finding") content = <FindingDetail finding={getFinding(data, current.id)} />;
    else content = <NotFound />;
  }
  if (current.page === "experiment" && detail) title = "Experiments";
  if (current.page === "finding" && data && getFinding(data, current.id)) title = "Findings";
  return <div className="app-shell">
    <a className="skip-link" href="#workspace-content" onClick={(event) => { event.preventDefault(); document.getElementById("workspace-content").focus(); }}>Skip to content</a>
    <aside className="sidebar">
      <a className="wordmark" href="#/overview" aria-label="pCrawler overview"><BrandMark /><span>pCrawler</span></a>
      <nav aria-label="Primary navigation" className="primary-nav">
        {navigation.map((item) => <a key={item.path} className={`nav-link ${activePage === item.path.slice(1) ? "active" : ""}`} href={`#${item.path}`} aria-current={activePage === item.path.slice(1) ? "page" : undefined}><Icon name={item.icon} /><span>{item.label}</span></a>)}
      </nav>
      <div className="sidebar-footer"><Icon name="database" /><div><strong>Research workspace</strong><span>Controlled environment</span></div></div>
    </aside>
    <div className="main-shell">
      <header className="topbar"><div className="breadcrumb"><span>Workspace</span><span aria-hidden="true">/</span><strong>{title}</strong></div><div className="account-controls"><span className="topbar-status"><span className="status-dot" />Local research</span><details className="account-menu" onKeyDown={(event) => { if (event.key === "Escape") { event.currentTarget.open = false; event.currentTarget.querySelector("summary").focus(); } }}><summary aria-label="Account menu"><span>{session?.user?.username || "Account"}</span><Icon name="chevron" /></summary><div className="account-popup"><span>{session?.user?.role || "Signed in"}</span><button className="logout-button" onClick={logout}>Sign out</button></div></details></div></header>
      {logoutError && <p className="form-error global-error" role="alert">{logoutError}</p>}
      <main className="main-content" id="workspace-content" tabIndex={-1}>{content}</main>
    </div>
  </div>;
}
