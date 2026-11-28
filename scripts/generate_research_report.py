import argparse
import html
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit, urlunsplit


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def redact_text(value):
    text = str(value)
    text = re.sub(r"(?i)(password|cookie|token|authorization|api[_-]?key|secret)\s*[:=]\s*[^\s,;]+", r"\1=[redacted]", text)
    text = re.sub(r"(?i)(https?://[^\s\]\[<>\"']+)", _redact_url, text)
    return text[:2000]


def _redact_url(match):
    raw = match.group(0).rstrip(".,);}")
    suffix = match.group(0)[len(raw):]
    try:
        parsed = urlsplit(raw)
        if parsed.scheme.lower() not in {"http", "https"} or not parsed.hostname:
            return "[url]" + suffix
        host = parsed.hostname
        if ":" in host:
            host = f"[{host}]"
        if parsed.port:
            host = f"{host}:{parsed.port}"
        sanitized = urlunsplit((parsed.scheme.lower(), host, parsed.path, "", ""))
        return sanitized + suffix
    except ValueError:
        return "[url]" + suffix


def display(value, empty="Not recorded"):
    if value is None or value == "":
        return empty
    if isinstance(value, (dict, list, tuple)):
        value = json.dumps(value, ensure_ascii=False, sort_keys=True)
    elif isinstance(value, bool):
        value = "Yes" if value else "No"
    return redact_text(value)


def safe(value, empty="Not recorded"):
    return html.escape(display(value, empty), quote=True)


def finding_sections(finding):
    observation = finding.get("browser_observation") or {}
    context = finding.get("observation_context") or {}
    analysis = finding.get("behavior_analysis") or {}
    analysis_data = analysis.get("analysis") or {}
    validation = finding.get("deterministic_validation") or {}
    validation_result = validation.get("result") or {}
    plan = finding.get("validation_plan") or {}
    plan_data = plan.get("plan") or {}
    execution = plan.get("deterministic_execution") or {}
    conditions = validation_result.get("conditions") or {}
    if not conditions:
        raw_conditions = execution.get("conditions") or {}
        if raw_conditions:
            conditions = {
                "full_path": {"target_event_trials": raw_conditions.get("full_path_target_trials")},
                "prefix_control": {"target_event_trials": raw_conditions.get("prefix_control_target_trials")},
                "no_action_control": {"target_event_trials": raw_conditions.get("no_action_control_target_trials")}
            }
    path = finding.get("interaction_path")
    if path is None:
        path = (finding.get("source_references") or {}).get("interaction_path")
    provenance = context.get("callsite_provenance") or {}
    if provenance:
        provenance_text = {key: provenance.get(key) for key in ["status", "measured", "kind", "origin_relationship", "script_url"] if key in provenance}
    else:
        provenance_text = "Unavailable or not recorded"
    refs = finding.get("source_references") or {}
    return {
        "id": finding.get("finding_id"),
        "api": observation.get("api_method", "Not recorded"),
        "category": observation.get("observation_kind", "Not recorded"),
        "path": path or [],
        "event_count": observation.get("event_count", "Not recorded"),
        "provenance": provenance_text,
        "missing_context": analysis_data.get("missing_evidence", []),
        "references": refs,
        "classification": analysis_data.get("classification", analysis.get("accepted_classification", "Unknown")),
        "analysis_producer": analysis.get("producer", "Not recorded"),
        "analysis_decision": analysis.get("decision_type", "Not recorded"),
        "analysis_fallback": analysis.get("fallback_used", False),
        "supporting": analysis_data.get("supporting_evidence", []),
        "analysis_missing": analysis_data.get("missing_evidence", []),
        "analysis_limitations": analysis_data.get("limitations", []),
        "analysis_error": (analysis.get("execution") or {}).get("error_category"),
        "plan_decision": plan_data.get("decision", "Not recorded"),
        "plan_source": plan.get("decision_source", plan.get("plan_origin", "Not recorded")),
        "plan_status": execution.get("status", "Not recorded"),
        "assessment": validation_result.get("assessment", execution.get("assessment", "Not recorded")),
        "requested_trials": validation_result.get("requested_runs", execution.get("requested_runs")),
        "completed_trials": validation_result.get("completed_trials", execution.get("completed_trials")),
        "incomplete_trials": validation_result.get("incomplete_trials", execution.get("incomplete_trials")),
        "conditions": conditions,
        "plan_rejection": (plan.get("model_execution") or {}).get("error_category") or (plan.get("model_execution") or {}).get("contract_error"),
        "plan_reference": finding.get("validation_plan_reference"),
        "analysis_reference": finding.get("behavior_analysis_reference")
    }


def render_report(report):
    config = report.get("configuration") or {}
    usage = report.get("global_usage") or {}
    exploration = report.get("exploration_summary") or {}
    stages = report.get("stages") or []
    models = report.get("model_usage") or {}
    errors = report.get("errors") or []
    findings = [finding_sections(item) for item in report.get("findings", []) if isinstance(item, dict)]
    origin = "Not recorded"
    raw_url = config.get("target_url")
    if isinstance(raw_url, str):
        try:
            parsed = urlsplit(raw_url)
            if parsed.scheme in {"http", "https"} and parsed.hostname:
                host = parsed.hostname
                if ":" in host:
                    host = f"[{host}]"
                origin = f"{parsed.scheme}://{host}" + (f":{parsed.port}" if parsed.port else "")
        except ValueError:
            pass
    findings_html = []
    for item in findings:
        conditions_html = "".join(
            f"<tr><th>{safe(name)}</th><td>{safe(values.get('completed_trials', 'Not recorded'))}</td><td>{safe(values.get('target_event_trials', 'Not recorded'))}</td><td>{safe(values.get('incomplete_reasons', []))}</td></tr>"
            for name, values in item["conditions"].items() if isinstance(values, dict)
        ) or '<tr><td colspan="4">No validation condition results recorded.</td></tr>'
        findings_html.append(f"""
<article class="finding">
<h3>{safe(item['id'])}</h3>
<dl class="facts">
<dt>API</dt><dd><code>{safe(item['api'])}</code></dd>
<dt>Observation category</dt><dd>{safe(item['category'])}</dd>
<dt>Interaction path</dt><dd>{safe(item['path'])}</dd>
<dt>Event count</dt><dd>{safe(item['event_count'])}</dd>
<dt>Callsite context</dt><dd><code>{safe(item['provenance'])}</code></dd>
<dt>Source references</dt><dd><code>{safe(item['references'])}</code></dd>
</dl>
<h4>Behavior interpretation</h4>
<p><strong>{safe(item['classification'])}</strong> · {safe(item['analysis_producer'])} · decision: {safe(item['analysis_decision'])} · fallback: {safe(item['analysis_fallback'])}</p>
<p>Supporting evidence: {safe(item['supporting'])}</p>
<p>Missing context: {safe(item['analysis_missing'])}</p>
<p>Limitations: {safe(item['analysis_limitations'])}</p>
<p>Analysis error or rejection: {safe(item['analysis_error'], 'None recorded')}</p>
<h4>Validation</h4>
<p>Decision: <code>{safe(item['plan_decision'])}</code>; source: {safe(item['plan_source'])}; execution: {safe(item['plan_status'])}; assessment: <strong>{safe(item['assessment'])}</strong></p>
<p>Trials requested/completed/incomplete: {safe(item['requested_trials'])} / {safe(item['completed_trials'])} / {safe(item['incomplete_trials'])}</p>
<table><thead><tr><th>Condition</th><th>Completed</th><th>Target event trials</th><th>Incomplete reasons</th></tr></thead><tbody>{conditions_html}</tbody></table>
<p>Plan rejection: {safe(item['plan_rejection'], 'None recorded')}</p>
<p>References: <code>{safe(item['analysis_reference'])}</code> · <code>{safe(item['plan_reference'])}</code></p>
</article>""")
    if not findings_html:
        findings_html.append('<p class="empty">No research findings were recorded. This is not evidence that the page has no relevant behavior.</p>')
    stage_rows = "".join(f"<tr><td>{safe(item.get('name'))}</td><td>{safe(item.get('status'))}</td><td>{safe(item.get('producer', item.get('method')))}</td><td>{safe(item.get('error'), 'None')}</td></tr>" for item in stages)
    if not stage_rows:
        stage_rows = '<tr><td colspan="4">Stage details were not recorded.</td></tr>'
    model_rows_list = []
    for name, item in models.items():
        if not isinstance(item, dict):
            continue
        token_usage = item.get("token_usage") or {}
        prompt_tokens = item.get("prompt_tokens", token_usage.get("prompt_tokens"))
        completion_tokens = item.get("completion_tokens", token_usage.get("completion_tokens"))
        model_rows_list.append(f"<tr><td>{safe(name)}</td><td>{safe(item.get('requested', False))}</td><td>{safe(item.get('accepted', 0))}</td><td>{safe(item.get('fallbacks', 0))}</td><td>{safe(item.get('calls', 0))}</td><td>{safe(item.get('mean_latency_seconds'))}</td><td>{safe(prompt_tokens)}</td><td>{safe(completion_tokens)}</td></tr>")
    model_rows = "".join(model_rows_list) or '<tr><td colspan="8">No model usage recorded.</td></tr>'
    error_rows = "".join(f"<li><strong>{safe(item.get('stage'))}</strong> · {safe(item.get('category'))}: {safe(item.get('message'))}</li>" for item in errors if isinstance(item, dict))
    status = report.get("status", "unknown")
    title = f"pCrawler research report — {report.get('run_id', 'run')}"
    elapsed = report.get("elapsed_seconds", "Not recorded")
    body = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; object-src 'none'; base-uri 'none'; form-action 'none'">
<title>{safe(title)}</title><style>
:root{{color-scheme:light;--ink:#17212b;--muted:#556575;--line:#d8e0e7;--accent:#176b87;--soft:#f3f7f9}}
*{{box-sizing:border-box}}body{{margin:0;background:#f6f8fa;color:var(--ink);font:16px/1.55 system-ui,-apple-system,"Segoe UI",sans-serif}}
main{{max-width:1080px;margin:32px auto;padding:0 24px}}header{{background:#fff;border:1px solid var(--line);border-top:5px solid var(--accent);padding:28px 32px;margin-bottom:20px}}
h1{{font-size:1.9rem;line-height:1.2;margin:0 0 8px}}h2{{font-size:1.35rem;margin:0 0 16px}}h3{{font-size:1.12rem}}h4{{font-size:.98rem;margin:22px 0 8px;color:#203a4d}}
p{{margin:8px 0}}section,.finding{{background:#fff;border:1px solid var(--line);padding:22px 26px;margin:16px 0}}.finding{{border-left:3px solid var(--accent)}}
.facts{{display:grid;grid-template-columns:minmax(140px, .7fr) 2fr;gap:5px 16px}}dt{{font-weight:650;color:#33495a}}dd{{margin:0;overflow-wrap:anywhere}}
.grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:12px}}.metric{{background:var(--soft);padding:12px 14px;border:1px solid var(--line)}}.metric strong{{display:block;font-size:1.05rem;overflow-wrap:anywhere}}
table{{width:100%;border-collapse:collapse;margin:10px 0 18px;font-size:.92rem}}th,td{{border:1px solid var(--line);padding:8px 10px;text-align:left;vertical-align:top;overflow-wrap:anywhere}}th{{background:var(--soft)}}code{{font-family:ui-monospace,SFMono-Regular,Consolas,monospace;font-size:.9em;overflow-wrap:anywhere}}.badge{{display:inline-block;padding:3px 9px;border-radius:14px;background:var(--soft);border:1px solid var(--line);font-weight:650}}
.notice{{border-left:4px solid #c18a2c;padding:10px 14px;background:#fff8e8}}.muted,.empty,footer{{color:var(--muted)}}footer{{padding:20px 0 36px;font-size:.9rem}}
@media print{{body{{background:#fff;font-size:10.5pt}}main{{max-width:none;margin:0;padding:0}}header,section,.finding{{break-inside:avoid;border-color:#aeb8c1;box-shadow:none}}.finding{{break-inside:auto}}h2,h3,h4{{break-after:avoid}}table{{break-inside:avoid}}}}
</style></head><body><main>
<header><p class="muted">Interaction-aware browser API observation and validation</p><h1>Research run report</h1><p><span class="badge">{safe(status)}</span> &nbsp; Run <code>{safe(report.get('run_id'))}</code></p>
<p>API activity and reproducible action association are reported separately from purpose interpretation.</p></header>
<section><h2>Experiment overview</h2><div class="grid">
<div class="metric">Target origin<strong>{safe(origin)}</strong></div><div class="metric">Strategy<strong>{safe(config.get('strategy_used', config.get('exploration_strategy')))}</strong></div>
<div class="metric">Elapsed time<strong>{safe(elapsed)} seconds</strong></div><div class="metric">Validation execution<strong>{safe(config.get('validation_execution_enabled', False))}</strong></div>
<div class="metric">Budgets<strong>{safe(config.get('budgets', {}))}</strong></div><div class="metric">Optional agents<strong>{safe(config.get('optional_agents', {}))}</strong></div>
</div><h3>Pipeline stages</h3><table><thead><tr><th>Stage</th><th>Status</th><th>Method/producer</th><th>Error</th></tr></thead><tbody>{stage_rows}</tbody></table></section>
<section><h2>Exploration results</h2><div class="grid">
<div class="metric">States<strong>{safe(exploration.get('states', 0))}</strong></div><div class="metric">Expansions<strong>{safe(exploration.get('expansions', 0))}</strong></div>
<div class="metric">Browser actions<strong>{safe(usage.get('browser_actions', exploration.get('browser_actions', 0)))}</strong></div><div class="metric">API observations<strong>{safe(exploration.get('api_events', 0))}</strong></div>
<div class="metric">Distinct findings<strong>{len(findings)}</strong></div><div class="metric">Run status<strong>{safe(status)}</strong></div></div>
<p>Exploration errors and stop limits are listed with the stage record and below when present. A missing event is not a negative finding.</p></section>
<section><h2>Findings and interpretations</h2>{''.join(findings_html)}</section>
<section><h2>Model and resource use</h2><p>Total browser actions: {safe(usage.get('browser_actions', 'Not recorded'))}; validation condition trials: {safe(usage.get('validation_condition_trials', 'Not recorded'))}; validation procedures: {safe(usage.get('validation_count', 'Not recorded'))}; model calls: {safe(usage.get('llm_calls', 'Not recorded'))}.</p>
<table><thead><tr><th>Component</th><th>Requested</th><th>Accepted decisions</th><th>Fallbacks</th><th>Calls</th><th>Mean latency (s)</th><th>Prompt tokens</th><th>Completion tokens</th></tr></thead><tbody>{model_rows}</tbody></table></section>
<section><h2>Errors and limitations</h2>{('<ul>' + error_rows + '</ul>') if error_rows else '<p>No stage errors were recorded.</p>'}
<p class="notice">An observed browser API call does not establish fingerprinting purpose. A reproducible action association does not prove tracking. Model hypotheses can be uncertain or rejected by deterministic contracts.</p>
<p>Playwright request routing and loopback checks are not a complete operating-system network sandbox. They do not establish containment of every DNS, WebSocket, browser-internal, or system-level network path. Controlled fixture findings do not automatically generalize to public websites.</p>
<p>Missing, skipped, failed, or incomplete stages must not be interpreted as successful negative results.</p></section>
<footer>Generated offline from finalized pipeline evidence. Dynamic values are escaped and sensitive URL query values are omitted.</footer></main></body></html>"""
    return body


def generate(input_path, output_path):
    input_path = Path(input_path).resolve()
    output_path = Path(output_path).resolve()
    if input_path == output_path:
        raise ValueError("Report output must not overwrite its source JSON")
    report = json.loads(input_path.read_text(encoding="utf-8"))
    if not isinstance(report, dict):
        raise ValueError("Pipeline report must be a JSON object")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    content = render_report(report)
    with output_path.open("x", encoding="utf-8") as stream:
        stream.write(content)
    return output_path


def main():
    parser = argparse.ArgumentParser(description="Generate a self-contained, offline HTML report from a finalized pCrawler pipeline report.")
    parser.add_argument("--input", required=True, help="pipeline_report.json")
    parser.add_argument("--output", required=True, help="new HTML output path; existing files are never overwritten")
    args = parser.parse_args()
    try:
        path = generate(args.input, args.output)
    except (OSError, ValueError, json.JSONDecodeError) as error:
        parser.error(str(error))
    print(path)


if __name__ == "__main__":
    main()
