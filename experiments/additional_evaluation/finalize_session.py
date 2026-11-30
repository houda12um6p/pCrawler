"""Record an append-only completion audit after plotting, without editing earlier results."""
import argparse
from pathlib import Path

from common import ROOT, digest, preservation, read, utc_id, write_new


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--session', type=Path, required=True)
    p.add_argument('--derived', type=Path, required=True)
    a = p.parse_args()
    session, derived = a.session.resolve(), a.derived.resolve()
    session.relative_to(ROOT / 'data/raw/additional_evaluation')
    derived.relative_to(ROOT / 'docs/additional_evaluation')
    processes = [{'artifact': str(f.relative_to(ROOT)), **read(f)} for f in sorted(session.rglob('process_result.json'))]
    result = {
        'audit_id': utc_id(), 'preservation': preservation(),
        'recorded_process_count': len(processes),
        'summed_recorded_process_elapsed_seconds': sum(r['elapsed_seconds'] for r in processes),
        'summed_recorded_child_user_cpu_seconds': sum(r.get('child_user_cpu_seconds', 0) for r in processes),
        'summed_recorded_child_system_cpu_seconds': sum(r.get('child_system_cpu_seconds', 0) for r in processes),
        'max_recorded_cumulative_children_peak_rss_bytes': max((r.get('cumulative_children_peak_rss_bytes', 0) for r in processes), default=None),
        'resource_limitations': 'Sum of serial process elapsed records, not total project elapsed time; excludes unrecorded interactive inspection/development. RSS is explicitly a cumulative child high-water mark per recorder. Development smoke and tests are not scientific experiments.',
        'processes': processes,
        'derived_artifact_sha256': {str(f.relative_to(ROOT)): digest(f) for f in sorted(derived.rglob('*')) if f.is_file()},
        'raw_evaluation_sha256': {str(f.relative_to(ROOT)): digest(f) for f in sorted(session.glob('attempts/*/*/evaluation.json'))},
        'models_called': 0 if not read(session / 'protocol.json')['models'] else 'see genuine request records',
        'inference_cost_observed': 0 if not read(session / 'protocol.json')['models'] else None}
    write_new(session / 'completion_audits' / (result['audit_id'] + '.json'), result)
    write_new(derived / 'execution_resource_summary.json', result)
    print({k: v for k, v in result.items() if k not in ['processes', 'derived_artifact_sha256', 'raw_evaluation_sha256']})


if __name__ == '__main__':
    main()
