"""Software-only tests; synthetic responses remain in temporary directories, never scientific outputs."""
import ast
import os
import sys
import tempfile
import unittest
from collections import Counter
from pathlib import Path
from unittest.mock import patch

from support import LOCAL, ROOT, build_plan, fixture_hashes, previous_integrity
from common import preservation, read
from model_cases import atomic_record, dataset_for, merged_report, one_case, verified_record
from run_local import cost, register_runtime, spent


class ReducedChecks(unittest.TestCase):
    def setUp(self):
        self.protocol = read(LOCAL / 'protocol_reduced_m3_v1.json')
        self.jobs = build_plan(self.protocol)

    def test_originals_and_previous_pending_manifests_unchanged(self):
        self.assertTrue(preservation()['unchanged'])
        self.assertTrue(previous_integrity()['unchanged'])

    def test_registered_counts(self):
        self.assertEqual(Counter(j['phase'] for j in self.jobs), {'A': 21, 'B': 16, 'C': 4, 'D': 72, 'D_llm': 18, 'E': 6})
        self.assertEqual(len(self.jobs), 137)
        self.assertEqual(len({j['job_id'] for j in self.jobs}), 137)

    def test_A_heldout_only_one_seed_and_depths(self):
        jobs = [j for j in self.jobs if j['phase'] == 'A']
        self.assertEqual(len({j['scenario']['scenario_id'] for j in jobs}), 7)
        self.assertTrue(all(j['scenario']['split'] == 'held_out' and j['seed'] == 42 for j in jobs))
        for j in jobs:
            self.assertEqual(j['depth'], {'A0': 0, 'A1': 1, 'A2': j['scenario']['max_depth']}[j['configuration']])

    def test_B_all_controls_retained(self):
        cases = [j['scenario'] for j in self.jobs if j['phase'] == 'B']
        self.assertEqual(sum(c['replay_applicable'] for c in cases), 14)
        self.assertEqual(self.protocol['B']['replay_repetitions'], 5)
        self.assertEqual(self.protocol['B']['condition_trials'], 14 * 3 * 5)

    def test_C_models_grouped_and_case_counts(self):
        jobs = [j for j in self.jobs if j['phase'] == 'C']
        self.assertEqual([j['model'] for j in jobs], ['qwen2.5:3b'] * 2 + ['qwen2.5:7b'] * 2)
        count = sum(24 if j['agent'] == 'behavior' else 16 for j in jobs)
        self.assertEqual(count, 80)
        self.assertTrue(all(j['repetition'] == 0 for j in jobs))

    def test_D_preselected_caps_seeds_and_no_duplicates(self):
        for phase in ['D', 'D_llm']:
            jobs = [j for j in self.jobs if j['phase'] == phase]
            self.assertEqual({j['scenario']['scenario_id'] for j in jobs}, {'held_research_store', 'held_feedback_benchmark'})
            self.assertEqual({j['budget'] for j in jobs}, {4, 8, 16})
            self.assertEqual({j['seed'] for j in jobs}, {42, 43, 44})
            self.assertTrue(all(j['budget'] <= j['scenario']['max_expansions'] for j in jobs))
            self.assertEqual(len(jobs), len({(j['scenario']['scenario_id'], j['strategy'], j['seed'], j['budget']) for j in jobs}))

    def test_D_prospective_route_interleaving(self):
        jobs = [j for j in self.jobs if j['phase'] == 'D_llm']
        self.assertNotEqual(jobs[0]['scenario']['scenario_id'], jobs[1]['scenario']['scenario_id'])
        self.assertEqual(jobs[0]['budget'], jobs[1]['budget'])

    def test_E_only_registered_three_configs_and_routes(self):
        from plans import pipeline_command
        jobs = [j for j in self.jobs if j['phase'] == 'E']
        self.assertEqual({j['configuration'] for j in jobs}, {'E0', 'E2', 'E3'})
        self.assertEqual({j['scenario']['route'] for j in jobs}, {'/dynamic-panels', '/research-store'})
        for j in jobs:
            cmd = pipeline_command(j, ROOT / 'experiments/additional_evaluation/local_reduced/test_only_output', self.protocol)
            self.assertIn('--execute-validation', cmd)
            self.assertEqual('--validation-planning-qwen' in cmd, j['configuration'] == 'E2')
            self.assertEqual('--behavior-analysis-qwen' in cmd, j['configuration'] in ['E2', 'E3'])

    def test_cumulative_budgets_never_reset(self):
        with tempfile.TemporaryDirectory() as temp:
            p = Path(temp)
            cost(p, 'C', 'first attempt', 10)
            cost(p, 'C', 'resumed attempt', 5)
            cost(p, 'A', 'other phase', 99)
            self.assertEqual(spent(p, 'C'), 15)

    def test_atomic_write_and_tamper_detection(self):
        with tempfile.TemporaryDirectory() as temp:
            p = Path(temp) / 'record.json'
            atomic_record(p, {'value': 1})
            with self.assertRaises(FileExistsError):
                atomic_record(p, {'value': 2})
            self.assertEqual(verified_record(p), {'value': 1})
            p.write_text(p.read_text().replace('"value": 1', '"value": 3'))
            with self.assertRaises(RuntimeError):
                verified_record(p)

    def test_completed_case_does_not_repeat_request(self):
        import agents.behavior_analysis_agent as runtime
        from agents.behavior_analysis_baseline import annotate
        case = next(c for c in dataset_for('behavior')['cases'] if c['split'] == 'development')
        metadata = {'model': 'qwen2.5:3b', 'latency_seconds': .01, 'token_usage': None, 'http_success': True, 'parsing_success': True}
        config = {'model': 'qwen2.5:3b', 'base_url': 'http://127.0.0.1:11435/v1', 'timeout': 60, 'api_key': ''}
        with tempfile.TemporaryDirectory() as temp, patch.dict(os.environ, {'PCRAWLER_LLM_MODEL': config['model'], 'PCRAWLER_LLM_BASE_URL': config['base_url'], 'PCRAWLER_LLM_TIMEOUT': '60'}):
            path = Path(temp)
            with patch.object(runtime, 'request_analysis', return_value=(annotate(case['input_finding'])[0], metadata)) as fake:
                first = one_case('behavior', case, path, config)
                second = one_case('behavior', case, path, config)
                self.assertEqual(fake.call_count, 1)
                self.assertEqual(first, second)

    def test_recover_response_after_interruption_without_inference(self):
        import agents.behavior_analysis_agent as runtime
        from agents.behavior_analysis_baseline import annotate
        case = next(c for c in dataset_for('behavior')['cases'] if c['split'] == 'development')
        config = {'model': 'qwen2.5:3b', 'base_url': 'http://127.0.0.1:11435/v1', 'timeout': 60, 'api_key': ''}
        with tempfile.TemporaryDirectory() as temp, patch.dict(os.environ, {'PCRAWLER_LLM_MODEL': config['model'], 'PCRAWLER_LLM_BASE_URL': config['base_url'], 'PCRAWLER_LLM_TIMEOUT': '60'}):
            path = Path(temp)
            atomic_record(path / 'genuine_response.json', {'success': True, 'proposal': annotate(case['input_finding'])[0],
                'metadata': {'latency_seconds': .01, 'token_usage': None, 'http_success': True, 'parsing_success': True},
                'source': 'UNIT TEST ONLY', 'case_id': case['case_id']})
            with patch.object(runtime, 'request_analysis', side_effect=AssertionError('A saved response must not cause a request')):
                result = one_case('behavior', case, path, config)
            self.assertTrue(result['response_recovered_for_reanalysis'])

    def test_runtime_fingerprint_refuses_drift(self):
        with tempfile.TemporaryDirectory() as temp:
            p = Path(temp)
            env = {'os': 'Darwin', 'architecture': 'arm64', 'python': 'test', 'packages': {}}
            register_runtime(p, env)
            register_runtime(p, env)
            with self.assertRaises(RuntimeError):
                register_runtime(p, dict(env, python='changed'))

    def test_validation_case_merge_uses_canonical_equal_budget_metrics(self):
        from offline_imports import install_browser_import_guard
        install_browser_import_guard()
        from scripts import evaluate_validation_agent as evaluator
        from agents.validation_agent_baseline import baseline_plan
        dataset = dataset_for('validation')
        cases = [c for c in dataset['cases'] if c['split'] == 'held_out']
        lookup = {c['model_input']['finding_id']: c for c in cases}
        config = {'model': 'qwen2.5:3b', 'base_url': 'http://127.0.0.1:11435/v1', 'timeout': 60, 'api_key': ''}
        def fake_request(configuration, model_input):
            c = lookup[model_input['finding_id']]
            eligibility = evaluator.expected_eligibility(c)
            proposal = baseline_plan(evaluator.synthetic_finding(c['model_input']), eligibility, c['model_input']['remaining_validation_budget'] > 0)
            return proposal, {'latency_seconds': .01, 'token_usage': None, 'http_success': True, 'parse_success': True}
        with tempfile.TemporaryDirectory() as temp, patch.object(evaluator, 'request_plan', side_effect=fake_request) as fake:
            reports = [one_case('validation', c, Path(temp) / c['case_id'], config) for c in cases]
            result = merged_report('validation', dataset, cases, reports, config['model'])
            self.assertEqual(fake.call_count, 16)
            self.assertEqual(result['metrics']['guarded_qwen']['correct_decisions'], 16)
            self.assertEqual(result['metrics']['guarded_qwen']['selected_within_equal_budget'], 4)
            self.assertEqual(result['metrics']['guarded_qwen']['known_reproducible_outcomes_selected'], 2)
            self.assertEqual(result['accepted_model_plans'], 16)
            self.assertIsNone(result['llm_runtime']['total_prompt_tokens'])
            # A provider can return a usage object without individual token fields.
            reports[0]['llm_runtime']['usage_returned_calls'] = 1
            reports[0]['llm_runtime']['total_prompt_tokens'] = None
            reports[0]['llm_runtime']['total_completion_tokens'] = None
            self.assertIsNone(merged_report('validation', dataset, cases, reports, config['model'])['llm_runtime']['total_prompt_tokens'])

    def test_behavior_merge_zero_substantive_accuracy_undefined(self):
        import agents.behavior_analysis_agent as runtime
        from agents.behavior_analysis_baseline import annotate
        case = next(c for c in dataset_for('behavior')['cases'] if c['split'] == 'held_out')
        config = {'model': 'qwen2.5:3b', 'base_url': 'http://127.0.0.1:11435/v1', 'timeout': 60, 'api_key': ''}
        with tempfile.TemporaryDirectory() as temp, patch.dict(os.environ, {'PCRAWLER_LLM_MODEL': config['model'], 'PCRAWLER_LLM_BASE_URL': config['base_url'], 'PCRAWLER_LLM_TIMEOUT': '60'}), patch.object(runtime, 'request_analysis', return_value=(annotate(case['input_finding'])[0], {'latency_seconds': .01, 'token_usage': None, 'http_success': True, 'parsing_success': True})):
            report = one_case('behavior', case, Path(temp), config)
            result = merged_report('behavior', dataset_for('behavior'), [case], [report], config['model'])
            self.assertEqual(result['selective_metrics_all_cases']['guarded_qwen']['coverage'], 0)
            self.assertIsNone(result['selective_metrics_all_cases']['guarded_qwen']['selective_accuracy'])

    def test_original_validator_decisions_preserved(self):
        from offline_imports import install_browser_import_guard
        install_browser_import_guard()
        from scripts.validate_trigger import assessment
        self.assertEqual(assessment(5, 5, 5, 0, 0), 'reproducible_action_associated')
        self.assertEqual(assessment(5, 5, 5, 1, 0), 'inconclusive')
        self.assertEqual(assessment(5, 4, 0, 0, 0), 'inconclusive')
        self.assertEqual(assessment(5, 5, 0, 0, 0), 'not_reproduced')

    def test_no_label_leakage_in_runtime_commands(self):
        from plans import crawl_command
        import json
        for j in self.jobs:
            if j['kind'] == 'crawl':
                command = json.dumps(crawl_command(j, Path('/tmp/unit_test_only.json')))
                self.assertNotIn('ground_truth', command)
                self.assertNotIn('expected_decision', command)
                self.assertNotIn('actual_final_responsibility', command)

    def test_profile_python_parses(self):
        for path in LOCAL.rglob('*.py'):
            ast.parse(path.read_text(), filename=str(path))


if __name__ == '__main__':
    unittest.main()
