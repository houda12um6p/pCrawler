"""Evaluation-only definitions. Missing measurements stay None."""
import statistics


def ratio(n, d):
    return n / d if d else None


def confusion(rows):
    eligible = [r for r in rows if type(r.get('actual')) is bool]
    conclusive = [r for r in eligible if type(r.get('prediction')) is bool]
    counts = {k: 0 for k in ['tp', 'fp', 'tn', 'fn']}
    for r in conclusive:
        key = ('t' if r['actual'] == r['prediction'] else 'f') + ('p' if r['prediction'] else 'n')
        counts[key] += 1
    tp, fp, tn, fn = [counts[k] for k in ['tp', 'fp', 'tn', 'fn']]
    return {**counts, 'eligible': len(eligible), 'conclusive': len(conclusive),
            'unresolved': len(eligible) - len(conclusive), 'outside_binary': len(rows) - len(eligible),
            'precision': ratio(tp, tp + fp), 'recall': ratio(tp, tp + fn),
            'f1': ratio(2 * tp, 2 * tp + fp + fn), 'false_positive_rate': ratio(fp, fp + tn),
            'coverage': ratio(len(conclusive), len(eligible)),
            'inconclusive_rate': ratio(sum(r.get('decision_status') == 'inconclusive' for r in eligible), len(eligible)),
            'unsupported_rate': ratio(sum(r.get('decision_status') == 'unsupported' for r in eligible), len(eligible))}


def selective(cases, mapping):
    chosen = [c for c in cases if mapping.get(c['case_id']) in
              {'likely_benign', 'potentially_fingerprinting_related'}]
    correct = sum(mapping[c['case_id']] == c['ground_truth']['label'] for c in chosen)
    return {'substantive_predictions': len(chosen), 'cases': len(cases),
            'coverage': ratio(len(chosen), len(cases)), 'selective_correct': correct,
            'selective_accuracy': ratio(correct, len(chosen))}


def acceptance(executions):
    attempted = [x for x in executions if x.get('attempted') or 'request_success' in x]
    accepted = sum(bool(x.get('contract_valid')) and not x.get('fallback_used', True) for x in attempted)
    return {'requests': len(attempted), 'accepted': accepted,
            'fallbacks': sum(bool(x.get('fallback_used')) for x in attempted),
            'contract_valid': sum(bool(x.get('contract_valid')) for x in attempted),
            'sufficiency_rejections': sum(x.get('contract_valid') is True and x.get('sufficiency_accepted') is False for x in attempted)}


def repeated(values):
    known = [x for x in values if isinstance(x, (int, float)) and not isinstance(x, bool)]
    return {'attempts': len(values), 'measured': len(known), 'missing': len(values) - len(known),
            'mean': statistics.mean(known) if known else None,
            'sd': statistics.stdev(known) if len(known) > 1 else None}


def capped_budgets(requested, cap):
    return sorted({min(b, cap) for b in requested})


def normalized_auc(points):
    """Trapezoid integral of recall over the observed COMMON [min,max] budget range."""
    points = sorted(points)
    if len(points) < 2 or any(y is None for _, y in points):
        return None
    width = points[-1][0] - points[0][0]
    return ratio(sum((b - a) * (x + y) / 2 for (a, x), (b, y) in zip(points, points[1:])), width)


def pipeline_levels(report, crawl):
    findings = report.get('findings', [])
    usage = report.get('model_usage', {})
    levels = {'level1': report.get('status') == 'completed', 'level2': bool(findings),
              'level3': all(usage.get(k, {}).get('calls', 0) > 0 for k in
                            ['exploration', 'behavior_analysis', 'validation_planning']),
              'level4': all(usage.get(k, {}).get('accepted', 0) > 0 for k in
                            ['exploration', 'behavior_analysis', 'validation_planning'])}
    linked = []
    validated = []
    accepted_paths = {tuple(d['chosen_path']) for d in crawl.get('agent_decisions', []) if 'chosen_path' in d}
    for f in findings:
        plan = f.get('validation_plan') or {}
        analysis = f.get('behavior_analysis') or {}
        execution = plan.get('deterministic_execution') or {}
        reproduced = execution.get('status') == 'completed' and execution.get('assessment') == 'reproducible_action_associated'
        if reproduced:
            validated.append(f['finding_id'])
        path = tuple((f.get('source_references') or {}).get('interaction_path', []))
        if reproduced and analysis.get('decision_type') == 'llm_accepted' and plan.get('plan_origin') == 'qwen' and path in accepted_paths:
            linked.append(f['finding_id'])
    levels.update(level5=bool(validated), strict_success=bool(linked) and all(levels.values()),
                  validated_findings=validated, strict_finding_chain=linked)
    return levels
