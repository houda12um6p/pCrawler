"""Synthetic software regression data live only in temporary directories, never scientific results."""
import contextlib
import io
import json
import subprocess
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
from common import ROOT, preservation, read, write_new
from metrics import acceptance, capped_budgets, confusion, normalized_auc, pipeline_levels, repeated, selective
from plans import crawl_command, plan
from run_all import events, latest, record, runnable
from aggregate_results import crawl_metrics, summarize_crawls
from scripts.score_research_evaluation import score_record


class EvaluationChecks(unittest.TestCase):
    def test_all_supplementary_python_parses(self):
        import ast
        for path in HERE.rglob('*.py'):
            ast.parse(path.read_text(), filename=str(path))

    def test_frozen_implementation_and_historical_files(self):
        result = preservation()
        self.assertTrue(result['unchanged'], result)
        self.assertEqual(result['checked_files'], 187)

    def test_write_never_overwrites(self):
        with tempfile.TemporaryDirectory() as temp:
            p = Path(temp) / 'x.json'
            write_new(p, {'value': 1})
            with self.assertRaises(FileExistsError):
                write_new(p, {'value': 2})
            self.assertEqual(read(p), {'value': 1})

    def test_confusion(self):
        r = confusion([{'actual': a, 'prediction': b} for a, b in [(True, True), (False, True), (False, False), (True, False)]])
        self.assertEqual([r[k] for k in ['tp', 'fp', 'tn', 'fn']], [1, 1, 1, 1])
        self.assertEqual(r['precision'], .5)
        self.assertEqual(r['recall'], .5)
        self.assertEqual(r['f1'], .5)
        self.assertEqual(r['false_positive_rate'], .5)

    def test_inconclusive_never_true_negative(self):
        r = confusion([{'actual': False, 'prediction': None, 'decision_status': 'inconclusive'},
                       {'actual': True, 'prediction': True}])
        self.assertEqual(r['tn'], 0)
        self.assertEqual(r['unresolved'], 1)
        self.assertEqual(r['coverage'], .5)
        self.assertEqual(r['inconclusive_rate'], .5)

    def test_unsupported_and_outside_binary(self):
        r = confusion([{'actual': None, 'prediction': False}, {'actual': True, 'prediction': None, 'decision_status': 'unsupported'}])
        self.assertEqual(r['eligible'], 1)
        self.assertEqual(r['outside_binary'], 1)
        self.assertEqual(r['unsupported_rate'], 1)
        self.assertIsNone(r['precision'])

    def test_zero_substantive_selective_accuracy(self):
        cases = [{'case_id': 'a', 'ground_truth': {'label': 'likely_benign'}}]
        r = selective(cases, {'a': 'insufficient_evidence'})
        self.assertEqual(r['coverage'], 0)
        self.assertIsNone(r['selective_accuracy'])

    def test_all_case_coverage_denominator(self):
        cases = [{'case_id': str(i), 'ground_truth': {'label': label}} for i, label in enumerate(['likely_benign', 'insufficient_evidence', 'potentially_fingerprinting_related'])]
        r = selective(cases, {'0': 'likely_benign', '1': 'likely_benign', '2': 'insufficient_evidence'})
        self.assertEqual(r['coverage'], 2 / 3)
        self.assertEqual(r['selective_accuracy'], .5)

    def test_acceptance_is_not_fallback(self):
        r = acceptance([{'attempted': True, 'contract_valid': False, 'fallback_used': True},
                        {'attempted': True, 'contract_valid': True, 'fallback_used': False},
                        {'attempted': False, 'fallback_used': True}])
        self.assertEqual(r['requests'], 2)
        self.assertEqual(r['accepted'], 1)
        self.assertEqual(r['fallbacks'], 1)

    def test_route_specific_caps_deduplicate(self):
        self.assertEqual(capped_budgets([4, 8, 12, 16, 20, 24, 32], 8), [4, 8])
        self.assertEqual(capped_budgets([4, 8, 12, 16, 20, 24, 32], 10), [4, 8, 10])

    def test_auc_and_missing(self):
        self.assertEqual(normalized_auc([(4, 0), (8, 1)]), .5)
        self.assertIsNone(normalized_auc([(4, 0)]))
        self.assertIsNone(normalized_auc([(4, None), (8, 1)]))

    def test_failed_missing_not_zero(self):
        jobs = plan(read(HERE / 'protocol.json'))
        job = jobs[0]
        r, trace, detail = crawl_metrics(job, {'status': 'failed'}, {'targets': [{'api': 'x', 'path': [], 'context': 'initial_load'}]})
        self.assertIsNone(r['target_recall'])
        self.assertIsNone(r['matched_targets'])
        self.assertIsNone(r['time_to_first_matched_target'])
        self.assertEqual(trace, [])

    def test_completed_no_discovery_is_censored_and_actions_recorded(self):
        job = plan(read(HERE / 'protocol.json'))[0]
        with tempfile.TemporaryDirectory(dir=HERE / 'checks') as temp:
            base = Path(temp)
            write_new(base / 'crawl.json', {
                'unique_api_observations': [{'path': [], 'events': []}],
                'api_observations': [{'path': [], 'events': []}],
                'summary': {'states_discovered': 1, 'expansions_attempted': 1, 'transitions_attempted': 0}})
            write_new(base / 'execution_trace.json', {'click_attempts': 0, 'completed_clicks': 0, 'expansions': [{
                'expansion': 1, 'state_id': 'initial', 'path': [], 'events': [],
                'cumulative_click_attempts': 0, 'cumulative_completed_clicks': 0, 'elapsed_seconds': .7}]})
            row, trace, score = crawl_metrics(job, {'status': 'completed', 'attempt': str(base)},
                {'targets': [{'api': 'target', 'path': ['a'], 'context': 'action_associated'}]})
            self.assertEqual(row['matched_targets'], 0)
            self.assertIsNone(row['time_to_first_matched_target'])
            self.assertIsNone(row['actions_to_first_matched_target'])
            self.assertEqual(row['first_discovery_status'], 'not_reached_within_observed_budget')
            self.assertEqual(row['actual_browser_actions'], 0)
            self.assertEqual(row['expansions'], 1)

    def test_attribution_unexecuted_missing_and_real_inconclusive(self):
        from aggregate_results import attribution
        job = next(j for j in plan(read(HERE / 'protocol.json')) if j['kind'] == 'attribution')
        missing = attribution(job, {'status': 'pending'})
        self.assertTrue(all(r['prediction'] is None for r in missing))
        with tempfile.TemporaryDirectory(dir=HERE / 'checks') as temp:
            base = Path(temp)
            write_new(base / 'observed/observation.json', {'state': {
                'raw_replay_events': [{'api': job['scenario']['api']}],
                'events': [{'api': job['scenario']['api']}]}, 'completed_clicks': 1})
            write_new(base / 'replay/validation.json', {'summary': {'assessment': 'inconclusive'}})
            rows = attribution(job, {'status': 'completed', 'attempt': str(base)})
            self.assertTrue(rows[0]['prediction'])
            self.assertTrue(rows[1]['prediction'])
            self.assertIsNone(rows[2]['prediction'])
            self.assertEqual(rows[2]['decision_status'], 'inconclusive')

    def test_repetition_aggregation_missing(self):
        self.assertEqual(repeated([1, 3, None]), {'attempts': 3, 'measured': 2, 'missing': 1, 'mean': 2, 'sd': 2 ** .5})
        self.assertIsNone(repeated([None])['mean'])
        rows = [{'configuration': 'A', 'status': 'completed', 'target_recall': .5, 'matched_targets': 1, 'expected_targets': 2},
                {'configuration': 'A', 'status': 'failed', 'target_recall': None, 'matched_targets': None, 'expected_targets': 2}]
        r = summarize_crawls(rows, ['configuration'])[0]
        self.assertEqual(r['completed_target_recall'], .5)
        self.assertEqual(r['completed'], 1)
        self.assertEqual(r['failed'], 1)
        self.assertEqual(r['missing_outcomes'], 1)

    def test_resume_and_append_only_events(self):
        with tempfile.TemporaryDirectory() as temp:
            p = Path(temp)
            job = {'job_id': 'test_only'}
            record(p, job, 'running')
            record(p, job, 'completed')
            self.assertEqual(len(events(p)), 2)
            self.assertFalse(runnable(latest(p)['test_only'], True))
            self.assertTrue(runnable({'status': 'pending'}))
            self.assertFalse(runnable({'status': 'failed'}))
            self.assertTrue(runnable({'status': 'interrupted'}, True))

    def test_exact_target_scoring_not_event_count(self):
        with tempfile.TemporaryDirectory() as temp:
            p = Path(temp) / 'crawl.json'
            write_new(p, {'unique_api_observations': [{'path': [], 'events': [{'api': 'x'}] * 12},
                                                     {'path': ['dismiss', 'run'], 'events': [{'api': 'y'}]}],
                          'navigation_observations': [{'action_prefix': ['link'], 'events': [{'api': 'z'}]}]})
            r = score_record({'artifact': str(p), 'status': 'completed'}, {'targets': [
                {'api': 'x', 'path': [], 'context': 'initial_load'}, {'api': 'y', 'path': ['run'], 'context': 'action_associated'},
                {'api': 'z', 'path': ['link'], 'context': 'navigation_load'}]})
            self.assertEqual(r['matched_targets'], 2)
            self.assertEqual(r['expected_targets'], 3)
            self.assertEqual(r['distinct_api_paths_observed'], 3)

    def test_pipeline_fallback_not_strict(self):
        r = pipeline_levels({'status': 'completed', 'findings': [], 'model_usage': {
            k: {'calls': 1, 'accepted': int(k != 'validation_planning')} for k in ['exploration', 'behavior_analysis', 'validation_planning']}}, {})
        self.assertTrue(r['level3'])
        self.assertFalse(r['level4'])
        self.assertFalse(r['strict_success'])

    def test_pipeline_same_finding_chain(self):
        f = {'finding_id': 'test', 'source_references': {'interaction_path': ['x']},
             'behavior_analysis': {'decision_type': 'llm_accepted'},
             'validation_plan': {'plan_origin': 'qwen', 'deterministic_execution': {'status': 'completed', 'assessment': 'reproducible_action_associated'}}}
        report = {'status': 'completed', 'findings': [f], 'model_usage': {k: {'calls': 1, 'accepted': 1} for k in ['exploration', 'behavior_analysis', 'validation_planning']}}
        self.assertFalse(pipeline_levels(report, {'agent_decisions': [{'chosen_path': ['other']} ]})['strict_success'])
        self.assertTrue(pipeline_levels(report, {'agent_decisions': [{'chosen_path': ['x']} ]})['strict_success'])

    def test_no_leakage_in_commands_and_fixed_workloads(self):
        jobs = plan(read(HERE / 'protocol.json'))
        self.assertEqual(sum(j['phase'] == 'A' for j in jobs), 90)
        self.assertEqual(sum(j['phase'] == 'D' for j in jobs), 400)
        self.assertEqual(sum(j['phase'] == 'D_llm' for j in jobs), 18)
        self.assertEqual(sum(j['phase'] == 'E' for j in jobs), 36)
        for j in jobs:
            if j['kind'] == 'crawl':
                command = json.dumps(crawl_command(j, Path('/tmp/test_only.json')))
                self.assertNotIn('ground_truth', command)
                self.assertNotIn('targets', j['scenario'])
                self.assertLessEqual(j['budget'], j['scenario']['max_expansions'])
                self.assertLessEqual(j['depth'], j['scenario']['max_depth'])

    def test_click_attempt_and_completion_distinct(self):
        from crawl_adapter import ClickCounter
        c = ClickCounter()
        class Locator:
            def click(self):
                raise RuntimeError('test-only failed click')
        with self.assertRaises(RuntimeError):
            c.wrap(Locator()).click()
        self.assertEqual(c.attempts, 1)
        self.assertEqual(c.completed, 0)

    def test_frozen_frontier_zero_and_depth_one(self):
        # The Playwright module is replaced only for this control-flow regression test.
        # No browser calls or scientific measurements are claimed by these synthetic runs.
        fake = types.ModuleType('playwright.sync_api')
        fake.sync_playwright = lambda: None
        with patch.dict(sys.modules, {'playwright': types.ModuleType('playwright'), 'playwright.sync_api': fake}):
            from scripts import crawl_journey as crawler
        class Browser:
            def close(self):
                pass
        class Driver:
            def __enter__(self):
                self.chromium = types.SimpleNamespace(launch=lambda **kw: Browser())
                return self
            def __exit__(self, *args):
                pass
        def explore(browser, monitor, url, path, *args):
            state = {'id': str(path), 'path': path, 'url': url, 'heading': 'test only',
                     'buttons': ['next'], 'button_texts': {'next': 'Next'}, 'events': [],
                     'raw_replay_events': [], 'attribution_complete': True,
                     'document_id': 'synthetic', 'navigation_observations': []}
            return state, None, len(path), [], {}
        with tempfile.TemporaryDirectory() as temp:
            for depth in [0, 1]:
                output = Path(temp) / str(depth)
                argv = ['crawl', '--max-depth', str(depth), '--max-states', '20', '--max-expansions', '10', '--output', str(output)]
                with patch.object(crawler, 'sync_playwright', Driver), patch.object(crawler, 'explore_path', explore), patch.object(sys, 'argv', argv), contextlib.redirect_stdout(io.StringIO()):
                    crawler.main()
                result = read(output)
                self.assertTrue(all(len(p) <= depth for p in result['exploration_order']))
                self.assertEqual(result['summary']['transitions_attempted'], depth)
                self.assertEqual(result['summary']['expansions_attempted'], depth + 1)

    def test_existing_offline_checks(self):
        for name in ['check_behavior_analysis_benchmark', 'check_behavior_analysis_evaluation',
                     'check_behavior_analysis_agent', 'check_validation_agent_benchmark',
                     'check_validation_agent_evaluation', 'check_research_benchmark']:
            r = subprocess.run([sys.executable, '-B', str(HERE / 'offline_imports.py'), 'scripts/' + name + '.py'], cwd=ROOT, capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, name + '\n' + r.stdout + r.stderr)

    def test_offline_import_guard_cannot_run_browser(self):
        command = [sys.executable, '-B', '-c',
                   "import sys;sys.path.insert(0,'experiments/additional_evaluation');from offline_imports import install_browser_import_guard;active=install_browser_import_guard();from playwright.sync_api import sync_playwright;sync_playwright() if active else None"]
        r = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
        if r.returncode != 0:
            self.assertIn('Browser execution is unavailable', r.stderr)


if __name__ == '__main__':
    unittest.main()
