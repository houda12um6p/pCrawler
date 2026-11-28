import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from urllib.error import URLError
from urllib.request import urlopen
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from agents import orchestrator
from agents.behavior_analysis_baseline import annotate
from agents.validation_agent_baseline import inspect_finding
from scripts.build_research_evidence import build_evidence, source_reference
from scripts.crawl_journey import read_evidence_feedback


def require(value, message):
    if not value:
        raise SystemExit(message)


def start_fixture_if_needed():
    try:
        with urlopen("http://127.0.0.1:8000/", timeout=1):
            return None
    except Exception:
        process = subprocess.Popen([sys.executable, str(ROOT / "fixtures/app.py")], cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(50):
            if process.poll() is not None:
                raise SystemExit("Local fixture server failed to start")
            try:
                with urlopen("http://127.0.0.1:8000/", timeout=1):
                    return process
            except (URLError, TimeoutError):
                time.sleep(0.1)
        process.terminate()
        raise SystemExit("Local fixture server did not become ready")


def config(output, url="http://127.0.0.1:8000/dynamic-panels", strategy="bfs", execute=False, depth=2, expansions=6, feedback=None, browser_actions=120):
    return {
        "target_url": url,
        "output_dir": str(output),
        "exploration_strategy": strategy,
        "max_depth": depth,
        "seed": 42,
        "navigation_wait": "domcontentloaded",
        "behavior_analysis_qwen": False,
        "validation_planning_qwen": False,
        "execute_validation": execute,
        "feedback_file": feedback,
        "budgets": {"max_expansions": expansions, "max_states": 20, "max_findings": 10, "max_llm_calls": 0, "max_validations": 1, "max_browser_actions": browser_actions, "wall_clock_seconds": 900}
    }


def main():
    server = start_fixture_if_needed()
    test_root = ROOT / "data/raw/orchestrator"
    test_root.mkdir(parents=True, exist_ok=True)
    test_dir = Path(tempfile.mkdtemp(prefix="check_", dir=test_root))
    try:
        try:
            orchestrator.local_target("https://example.com")
            raise SystemExit("External target was accepted")
        except ValueError:
            pass
        try:
            orchestrator.local_target("http://user:pass@127.0.0.1:8000/fixture")
            raise SystemExit("Credential-bearing target was accepted")
        except ValueError:
            pass

        full = orchestrator.run_pipeline(config(test_dir / "full", execute=True))
        require(full["status"] == "completed", "Deterministic pipeline did not complete")
        require(full["global_usage"]["source_evidence_unchanged"], "Source evidence hash changed")
        require(full["global_usage"]["llm_calls"] == 0, "Deterministic mode made an LLM call")
        require(full["global_usage"]["browser_actions"] <= full["configuration"]["budgets"]["max_browser_actions"], "Global browser action budget exceeded")
        require(full["global_usage"]["validation_count"] == 1, "Explicit validation was not executed")
        require(full["global_usage"]["validation_condition_trials"] == 15, "Three-condition repetitions were not counted accurately")
        require(len(full["findings"]) == 1, "Expected exactly one controlled Canvas finding")
        finding = full["findings"][0]
        require(finding["browser_observation"]["api_method"] == "HTMLCanvasElement.prototype.toDataURL", "Unexpected target API")
        require(finding["behavior_analysis"]["accepted_classification"] == "insufficient_evidence", "Deterministic analysis did not abstain")
        require(finding["validation_plan"]["decision_source"] == "deterministic_baseline", "Validation planner source was misreported")
        require(finding["validation_plan"]["deterministic_execution"]["assessment"] == "reproducible_action_associated", "Validator assessment was not preserved")
        require(finding["deterministic_validation"]["status"] == "linked", "Validator report was not linked into final evidence")
        require(finding["deterministic_validation"]["result"]["assessment"] == "reproducible_action_associated", "Final evidence changed validation assessment")
        initial_path = Path(ROOT / full["artifacts"]["research_evidence"])
        final_path = Path(ROOT / full["artifacts"]["final_research_evidence"])
        initial = json.loads(initial_path.read_text(encoding="utf-8"))
        final = json.loads(final_path.read_text(encoding="utf-8"))
        require([item["finding_id"] for item in initial["findings"]] == [item["finding_id"] for item in final["findings"]], "Adding validation references changed stable finding IDs")
        require(not any(stage["status"] == "failed" for stage in full["stages"]), "A deterministic stage failed")

        no_execution = orchestrator.run_pipeline(config(test_dir / "planning_only", url="http://127.0.0.1:8000/readiness-empty", execute=False, depth=0, expansions=1, browser_actions=0))
        require(no_execution["status"] == "completed", "Planning-only no-observation pipeline failed")
        require(no_execution["findings"] == [], "No-observation fixture generated a finding")
        require(no_execution["global_usage"]["validation_count"] == 0, "Planning-only pipeline executed validation")
        require(not list((test_dir / "planning_only").glob("*.validation-*.json")), "Plan-only mode created a validator report")

        no_action_budget = orchestrator.run_pipeline(config(test_dir / "zero_action_budget", url="http://127.0.0.1:8000/readiness-empty", execute=True, depth=0, expansions=1, browser_actions=0))
        require(no_action_budget["global_usage"]["validation_count"] == 0, "Validation began with an exhausted action budget")

        feedback = orchestrator.make_feedback(final, json.loads((Path(ROOT) / full["artifacts"]["validation_plans"]).read_text(encoding="utf-8")), json.loads((Path(ROOT) / full["artifacts"]["crawl"]).read_text(encoding="utf-8")))
        require(len(feedback["validated_associations"]) == 1, "Validated feedback signal was not created")
        feedback_path = orchestrator.write_new(test_dir / "feedback.json", feedback)
        control_round = orchestrator.run_pipeline(config(test_dir / "round2_control", execute=False))
        feedback_round = orchestrator.run_pipeline(config(test_dir / "round2_feedback", strategy="evidence_feedback", execute=False, feedback=str(feedback_path)))
        require(feedback_round["status"] == "completed", "Feedback round failed")
        feedback_crawl = json.loads((Path(ROOT) / feedback_round["artifacts"]["crawl"]).read_text(encoding="utf-8"))
        require(bool(feedback_crawl.get("evidence_feedback_decisions")), "Feedback selection decisions were not recorded")
        require(feedback_round["configuration"]["budgets"] == control_round["configuration"]["budgets"], "Feedback comparison budgets differed")
        require(feedback_round["exploration_summary"]["expansions"] <= control_round["configuration"]["budgets"]["max_expansions"], "Feedback exploration exceeded its expansion limit")
        inconclusive = {"feedback_schema_version": "1.0", "previously_explored_paths": [], "validated_associations": [{"finding_id": "f", "interaction_path": ["tab:X"], "validation_status": "completed", "assessment": "inconclusive"}]}
        inconclusive_path = orchestrator.write_new(test_dir / "inconclusive_feedback.json", inconclusive)
        inconclusive_round = orchestrator.run_pipeline(config(test_dir / "inconclusive_round", strategy="evidence_feedback", execute=False, depth=1, expansions=1, feedback=str(inconclusive_path)))
        inconclusive_crawl = json.loads((Path(ROOT) / inconclusive_round["artifacts"]["crawl"]).read_text(encoding="utf-8"))
        require(all(not item["feedback_finding_ids"] for item in inconclusive_crawl["evidence_feedback_decisions"]), "Inconclusive feedback affected prioritization")
        missing_feedback = orchestrator.run_pipeline(config(test_dir / "missing_feedback", strategy="evidence_feedback", execute=False, depth=0, expansions=1, feedback=str(test_dir / "missing.json")))
        require(missing_feedback["status"] == "completed" and missing_feedback["configuration"]["strategy_used"] == "bfs", "Missing feedback did not safely fall back to BFS")

        crawl_path = test_dir / "navigation_crawl.json"
        navigation_crawl = {
            "starting_url": "http://127.0.0.1:8000/validator-navigation",
            "network_configuration": {"permitted_origin": "http://127.0.0.1:8000", "allowed_methods": ["GET", "HEAD"], "service_workers": "block"},
            "states": [], "api_observations": [], "raw_replay_observations": [],
            "navigation_observations": [{"action_prefix": ["button-name:Open Navigation Observation"], "source_url": "http://127.0.0.1:8000/validator-navigation", "destination_url": "http://127.0.0.1:8000/validator-navigation/observed", "events": [{"api": "HTMLCanvasElement.prototype.toDataURL"}]}]
        }
        crawl_path.write_text(json.dumps(navigation_crawl), encoding="utf-8")
        navigation_evidence = build_evidence(navigation_crawl, source_reference(crawl_path), [])
        nav_finding = navigation_evidence["findings"][0]
        require(inspect_finding(nav_finding, navigation_evidence)["status"] == "not_applicable_navigation_load", "Navigation-only observation was eligible for action validation")
        initial_evidence = json.loads((Path(ROOT) / full["artifacts"]["research_evidence"]).read_text(encoding="utf-8"))
        initial_finding = initial_evidence["findings"][0]
        unsupported = dict(initial_finding)
        unsupported["interaction_path"] = ["bad\naction"]
        unsupported["source_references"] = dict(initial_finding["source_references"], interaction_path=["bad\naction"])
        unsupported_result = inspect_finding(unsupported, initial_evidence)
        require(not unsupported_result["eligible"] and unsupported_result["status"] == "unsupported_action", "Unsupported action was accepted")
        missing_source = dict(initial_finding)
        missing_source["source_references"] = dict(initial_finding["source_references"], crawl_report="data/raw/orchestrator/not-present.json")
        require(not inspect_finding(missing_source, initial_evidence)["eligible"], "Missing raw crawl evidence was accepted")
        legacy = dict(finding)
        legacy.pop("analysis_context", None)
        legacy["observation_context"] = {key: value for key, value in legacy["observation_context"].items() if key != "callsite_provenance"}
        require(annotate(legacy)[0]["classification"] == "insufficient_evidence", "Legacy finding compatibility failed")

        validation_input = json.loads(initial_path.read_text(encoding="utf-8"))
        incomplete_report = {
            "interaction_path": initial_finding["interaction_path"],
            "target_api": finding["browser_observation"]["api_method"],
            "requested_runs": 1,
            "summary": {"assessment": "inconclusive", "completed_trials": 0, "incomplete_trials": 1},
            "trials": [{"complete": False, "full_path": {"complete": False, "incomplete_reason": "replay_timeout"}, "prefix_control": {"complete": True}, "no_action_control": {"complete": True}}]
        }
        linked_incomplete = build_evidence(json.loads((Path(ROOT) / full["artifacts"]["crawl"]).read_text(encoding="utf-8")), source_reference(Path(ROOT) / full["artifacts"]["crawl"]), [{"reference": "data/raw/orchestrator/mock_incomplete_validation.json", "report": incomplete_report}])
        require(linked_incomplete["findings"][0]["deterministic_validation"]["result"]["assessment"] == "inconclusive", "Incomplete replay was rewritten as a negative result")
        require(linked_incomplete["findings"][0]["deterministic_validation"]["result"]["incomplete_trials"] == 1, "Incomplete trial count was lost")

        feedback_input = {"feedback_schema_version": "1.0", "previously_explored_paths": [["tab:Specifications"]], "validated_associations": [
            {"finding_id": "valid", "interaction_path": ["tab:Specifications", "details:Technical Information"], "validation_status": "completed", "assessment": "reproducible_action_associated"},
            {"finding_id": "link", "interaction_path": ["link:{\"name\":\"External\",\"url\":\"http://example.com/\"}"], "validation_status": "completed", "assessment": "reproducible_action_associated"},
            {"finding_id": "unknown", "interaction_path": ["tab:Reviews"], "validation_status": "inconclusive", "assessment": "inconclusive"}
        ]}
        feedback_file = test_dir / "policy_feedback.json"
        feedback_file.write_text(json.dumps(feedback_input), encoding="utf-8")
        prior_paths, associations = read_evidence_feedback(feedback_file, 2)
        require(tuple(["tab:Specifications"]) in prior_paths and len(associations) == 1 and associations[0]["finding_id"] == "valid", "Feedback policy accepted invalid or inconclusive provenance")

        with patch.object(orchestrator, "run_subprocess", return_value=subprocess.CompletedProcess([], 1, "", "fixture failure")):
            failed = orchestrator.run_pipeline(config(test_dir / "failed_exploration", execute=False, depth=0, expansions=1))
        require(failed["status"] == "partial_failure", "Exploration failure was not represented")
        require(all(item["status"] == "skipped" for item in failed["stages"][1:]), "Downstream stages did not isolate exploration failure")

        fake_config = {"model": "mock-local", "timeout": 1.0}
        with patch.object(orchestrator, "load_configuration", return_value=fake_config), patch.object(orchestrator, "analyze_with_qwen", side_effect=RuntimeError("mock timeout")):
            fallback = orchestrator.analysis_report(final, True, 1, time.monotonic(), 10)
        require(fallback["summary"]["llm_calls"] == 1 and fallback["summary"]["accepted_llm_annotations"] == 0, "Mock Agent 2 failure was misreported")
        require(fallback["annotations"][0]["producer"] == "deterministic_baseline_fallback", "Agent 2 failure did not use deterministic fallback")

        forbidden = ["cookie=", "token=secret", "<script", "raw_stack_trace"]
        report_text = json.dumps(full)
        require(not any(item in report_text for item in forbidden), "Pipeline summary exposed sensitive or raw browser content")
        require(full["model_usage"]["validation_planning"]["accepted"] == 0, "Disabled Qwen planner was credited with an accepted decision")

        print("Orchestrator integration check: passed")
        print("Controlled finding: reproducible action-associated Canvas observation")
        print("Purpose annotation: insufficient_evidence")
        print("Validation: full-path, prefix-only and no-action controls linked")
        print("Feedback comparison: equal configured budgets; no outcome claim from the small fixture")
        print(f"Artifacts: {test_dir}")
    finally:
        if server is not None:
            server.terminate()
            server.wait(timeout=5)


if __name__ == "__main__":
    main()
