import hashlib
import json
from pathlib import Path
import tempfile
import sys


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.generate_research_report import generate, render_report


def sample_report():
    return {
        "run_id": "safe-run",
        "status": "completed",
        "elapsed_seconds": 12.5,
        "configuration": {"target_url": "http://user:pass@127.0.0.1:8000/path?token=private#secret", "strategy_used": "bfs", "budgets": {}, "optional_agents": {}, "validation_execution_enabled": True},
        "exploration_summary": {"states": 2, "expansions": 1, "browser_actions": 1, "api_events": 1},
        "global_usage": {"browser_actions": 1, "validation_condition_trials": 3, "validation_count": 1, "llm_calls": 1},
        "stages": [{"name": "exploration", "status": "completed", "method": "bfs"}],
        "model_usage": {"behavior_analysis": {"requested": True, "accepted": 0, "fallbacks": 1, "calls": 1, "mean_latency_seconds": 3.0}},
        "errors": [],
        "findings": [{
            "finding_id": "finding-stable-1",
            "interaction_path": ["button:<script>alert('x')</script>", "details:ok"],
            "browser_observation": {"api_method": "HTMLCanvasElement.prototype.toDataURL", "event_count": 2, "observation_kind": "newly_attributed_action"},
            "observation_context": {"callsite_provenance": {"status": "measured", "kind": "same-origin", "script_url": "http://127.0.0.1:8000/app?session=secret"}},
            "source_references": {"crawl_report": "crawl.json#state-1"},
            "behavior_analysis_reference": "analysis.json#finding-stable-1",
            "behavior_analysis": {"producer": "deterministic_baseline_fallback", "decision_type": "deterministic_fallback", "fallback_used": True, "analysis": {"classification": "insufficient_evidence", "missing_evidence": ["application_purpose_evidence"], "limitations": ["Unknown purpose"]}},
            "validation_plan_reference": "plan.json#finding-stable-1",
            "validation_plan": {"decision_source": "deterministic_fallback", "plan": {"decision": "run_standard_validation"}, "deterministic_execution": {"status": "completed", "assessment": "reproducible_action_associated", "requested_runs": 1, "completed_trials": 1, "incomplete_trials": 0, "conditions": {"full_path_target_trials": 1, "prefix_control_target_trials": 0, "no_action_control_target_trials": 0}}},
            "deterministic_validation": {"status": "linked", "result": {"assessment": "reproducible_action_associated", "requested_runs": 1, "completed_trials": 1, "incomplete_trials": 0, "conditions": {"full_path": {"completed_trials": 1, "target_event_trials": 1}, "prefix_control": {"completed_trials": 1, "target_event_trials": 0}, "no_action_control": {"completed_trials": 1, "target_event_trials": 0}}}}
        }]
    }


def check():
    source = sample_report()
    original_hash = hashlib.sha256(json.dumps(source, sort_keys=True).encode()).hexdigest()
    html = render_report(source)
    assert "finding-stable-1" in html
    assert "insufficient_evidence" in html
    assert "reproducible_action_associated" in html
    assert "<th>full_path</th><td>1</td><td>1</td>" in html
    assert "<th>prefix_control</th><td>1</td><td>0</td>" in html
    assert "<th>no_action_control</th><td>1</td><td>0</td>" in html
    assert "&lt;script&gt;" in html
    assert "<script>alert" not in html
    assert "session=secret" not in html and "token=private" not in html and "#secret" not in html
    assert "user:pass" not in html and "127.0.0.1:8000/app" in html
    assert "default-src 'none'" in html
    assert "src=\"http" not in html and "href=\"http" not in html
    assert "<script" not in html.lower()
    assert hashlib.sha256(json.dumps(source, sort_keys=True).encode()).hexdigest() == original_hash

    empty = {"run_id": "empty", "status": "partial_failure", "findings": [], "errors": [{"stage": "exploration", "message": "failed"}]}
    empty_html = render_report(empty)
    assert "No research findings were recorded" in empty_html
    assert "partial_failure" in empty_html and "exploration" in empty_html

    sparse = render_report({"run_id": "sparse", "findings": [{"finding_id": "legacy"}]})
    assert "legacy" in sparse and "Not recorded" in sparse
    assert "No validation condition results recorded" in sparse

    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary)
        source_path = root / "pipeline_report.json"
        output_path = root / "report.html"
        source_path.write_text(json.dumps(source), encoding="utf-8")
        file_hash = hashlib.sha256(source_path.read_bytes()).hexdigest()
        generate(source_path, output_path)
        assert hashlib.sha256(source_path.read_bytes()).hexdigest() == file_hash
        try:
            generate(source_path, output_path)
        except FileExistsError:
            pass
        else:
            raise AssertionError("Report generation overwrote an existing file")
        try:
            generate(source_path, source_path)
        except ValueError:
            pass
        else:
            raise AssertionError("Report generation accepted source overwrite")


if __name__ == "__main__":
    check()
    print("research report checks passed")
