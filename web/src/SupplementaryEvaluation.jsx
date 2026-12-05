import { useEffect, useState } from "react";
import { apiRequest } from "./data/researchAdapter";

const pct = n => Number.isFinite(n) ? (n * 100).toFixed(1) + "%" : "Unavailable";
const num = n => Number.isFinite(n) ? n.toFixed(2) : "Unavailable";
const names = { bfs: "BFS", random: "Random", novelty: "Novelty", fp_guided: "FP-Guided", llm: "Qwen 7B", agent: "Qwen 7B", qwen: "Qwen 7B", qwen_7b: "Qwen 7B" };
const strategy = value => names[value] || value;
const labels = { baseline: "Deterministic baseline", deterministic_baseline: "Deterministic baseline", raw_qwen: "Raw", guarded_qwen: "Guarded" };

export function useEvaluation() {
  const [result, setResult] = useState(null);
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    apiRequest("/api/v1/supplementary-evaluation", { signal: controller.signal })
      .then(value => { if (!controller.signal.aborted) setResult(value || { available: false }); })
      .catch(error => { if (error.name !== "AbortError" && !controller.signal.aborted) setResult({ available: false }); });
    return () => controller.abort();
  }, [attempt]);
  return [result, () => { setResult(null); setAttempt(value => value + 1); }];
}

function Grid({ headings, rows }) {
  return <div className="table-wrap"><table className="data-table"><thead><tr>
    {headings.map(heading => <th scope="col" key={heading}>{heading}</th>)}
  </tr></thead><tbody>{rows.map(({ key, cells }) => <tr key={key}>
    {cells.map((value, index) => <td key={headings[index]} data-label={headings[index]}>{value}</td>)}
  </tr>)}</tbody></table></div>;
}

function Bars({ title, rows, max, format }) {
  return <section className="content-section evaluation-chart"><h3>{title}</h3>
    {rows.map(row => <div className="evaluation-bar" key={row.label}>
      <span>{row.label}</span><span className="evaluation-track" aria-hidden="true"><span style={{width: ((row.value ?? 0) / max * 100) + "%"}} /></span>
      <strong>{format(row.value)}</strong>
    </div>)}
  </section>;
}

function ModelTable({ models, agent }) {
  const group = models.filter(row => row.agent === agent);
  const baseline = group.find(row => ["baseline", "deterministic_baseline"].includes(row.view));
  const rows = [baseline, ...group.filter(row => ["raw_qwen", "guarded_qwen"].includes(row.view))].filter(Boolean);
  const behavior = agent === "behavior";
  return <section className="content-section">
    <h2>{behavior ? "Behavior analysis" : "Validation planning"}</h2>
    <p>{behavior ? "24 authored cases per model, eight per class. Coverage counts substantive predictions across all cases." : "16 authored cases per model. Guarded decisions used deterministic fallback. Planning only."}</p>
    <Grid headings={["View", "Cases", "Accuracy", ...(behavior ? ["Macro F1", "Coverage", "Selective accuracy"] : []), "Accepted", "Fallbacks", "Mean request (s)"]}
      rows={rows.map(row => {
        const model = row.view.endsWith("_qwen");
        const guarded = row.view === "guarded_qwen";
        return { key: row.model + row.view, cells: [
          model ? row.model + " · " + labels[row.view] : labels[row.view], row.cases, Number.isFinite(row.accuracy) && Number.isInteger(row.cases) ? Math.round(row.accuracy * row.cases) + "/" + row.cases + " (" + pct(row.accuracy) + ")" : "Unavailable",
          ...(behavior ? [Number.isFinite(row.macro_f1) ? row.macro_f1.toFixed(3) : "Unavailable", pct(row.coverage), row.coverage === 0 ? "Undefined" : Number.isInteger(row.selective_correct) && Number.isInteger(row.substantive_predictions) ? row.selective_correct + "/" + row.substantive_predictions + " (" + pct(row.selective_accuracy) + ")" : pct(row.selective_accuracy)] : []),
          guarded ? row.accepted_proposals ?? "Unavailable" : "—", guarded ? row.fallback_count ?? "Unavailable" : "—",
          model ? num(row.mean_seconds) : "—",
        ] };
      })} />
    <p className="quiet-note">Raw and guarded views share requests. Mean latency includes endpoint overhead.</p>
  </section>;
}

function Exploration({ data }) {
  const [filters, setFilters] = useState({});
  const fields = [["route", "Fixture"], ["strategy", "Strategy"], ["seed", "Seed"], ["cap", "Expansion cap"]];
  const shown = data.runs.filter(row => fields.every(([field]) => !filters[field] || String(row[field]) === filters[field]));
  return <>
    <section className="content-section">
      <h2>Exploration strategy comparison</h2>
      <p>{data.measured_crawls} completed crawls on two controlled fixtures, 18 per strategy. Mean recall weights runs equally; pooled recall weights target opportunities.</p>
      <Grid headings={["Strategy", "Runs", "Matches / opportunities", "Pooled recall", "Mean recall", "Mean actions", "Mean elapsed (s)"]}
        rows={data.exploration.map(row => ({key: row.strategy, cells: [strategy(row.strategy), row.crawls, row.hits + "/" + row.opportunities, pct(row.hits / row.opportunities), pct(row.mean_recall), num(row.mean_actions), num(row.mean_seconds)]}))} />
    </section>
    <section className="content-section">
      <h2>Exploration runs</h2>
      <p>Derived run records</p>
      <div className="form-grid">{fields.map(([field, label]) => <label className="form-field" key={field}>{label}<select value={filters[field] || ""} onChange={event => setFilters({...filters, [field]: event.target.value})}>
        <option value="">All</option>{[...new Set(data.runs.map(row => row[field]))].map(value => <option key={value} value={value}>{field === "strategy" ? strategy(value) : value}</option>)}
      </select></label>)}</div>
      <p role="status">{shown.length} matching runs</p>
      {shown.length ? <Grid headings={["Fixture", "Strategy", "Seed", "Cap", "Matches", "Recall", "Actions", "Elapsed (s)"]}
        rows={shown.map(row => ({key: [row.route,row.strategy,row.seed,row.cap].join(":"), cells: [row.route,strategy(row.strategy),row.seed,row.cap,row.hits + "/" + row.opportunities,pct(row.recall),row.actions,num(row.seconds)]}))} /> : <p className="empty-state">No runs match these filters.</p>}
    </section>
  </>;
}

export default function SupplementaryEvaluation({ view }) {
  const [result, retry] = useEvaluation();
  if (!result) return <p role="status">Loading research evaluation…</p>;
  if (!result.available) return <div className="empty-state" role="status">Research evaluation unavailable. <button type="button" className="secondary-button" onClick={retry}>Retry evaluation</button></div>;
  if (view === "exploration") return <Exploration data={result} />;
  if (view === "models") return <>
    <p>{result.model_requests} held-out model requests</p>
    <ModelTable models={result.models} agent="behavior" /><ModelTable models={result.models} agent="validation" />
  </>;
  const behavior = result.models.filter(row => row.agent === "behavior" && row.view === "guarded_qwen");
  const planning = result.models.filter(row => row.agent === "validation" && row.view === "guarded_qwen");
  const best = behavior.find(row => row.model.endsWith(":7b"));
  return <>
    <div className="evaluation-metrics">{[
      [result.measured_crawls, "Exploration crawls"], [result.model_requests, "Held-out model requests"],
      [result.exploration.length, "Exploration strategies"], [behavior.length, "Evaluated Qwen models"],
      [pct(best?.accuracy), "Guarded 7B accuracy"], [planning.every(row => Number.isInteger(row.accepted_proposals)) && planning.length ? planning.reduce((total,row) => total + row.accepted_proposals, 0) : "Unavailable", "Accepted planning proposals"],
    ].map(([number,label]) => <div key={label}><strong>{number}</strong><span>{label}</span></div>)}</div>
    <div className="evaluation-charts">
      <Bars title="Pooled discovery recall" rows={result.exploration.map(row => ({label: strategy(row.strategy),value: row.hits / row.opportunities}))} max={1} format={pct} />
      <Bars title="Mean elapsed per crawl (s)" rows={result.exploration.map(row => ({label: strategy(row.strategy),value: row.mean_seconds}))} max={Math.max(1,...result.exploration.map(row => row.mean_seconds))} format={num} />
      <Bars title="Guarded behavior accuracy and coverage" rows={behavior.flatMap(row => [{label: row.model + " accuracy",value: row.accuracy},{label: row.model + " coverage",value: row.coverage}])} max={1} format={pct} />
      <Bars title="Planning decisions supplied by fallback" rows={planning.map(row => ({label: row.model,value: row.fallback_count == null ? null : row.fallback_count / row.cases}))} max={1} format={pct} />
    </div>
  </>;
}
