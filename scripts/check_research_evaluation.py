import json
import tempfile
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from score_research_evaluation import score_record
from agents.orchestrator import make_feedback
from run_research_evaluation import crawl_action_reservation, validation_action_reservation


def main():
    base = Path(__file__).resolve().parents[1]
    fixture = {
        "unique_api_observations": [
            {"path": ["a"], "events": [{"api": "Canvas.toDataURL"}, {"api": "Canvas.toDataURL"}]},
            {"path": ["background"], "events": [{"api": "Canvas.getImageData"}]}
        ],
        "navigation_observations": [{"action_prefix": ["link:x"], "events": [{"api": "Canvas.toDataURL"}]}]
    }
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "crawl.json"
        path.write_text(json.dumps(fixture), encoding="utf-8")
        record = {"artifact": str(path), "status": "completed", "wall_seconds": 2, "api_events": 4}
        truth = {"targets": [
            {"api": "Canvas.toDataURL", "path": ["a"], "context": "action_associated"},
            {"api": "Canvas.toDataURL", "path": ["link:x"], "context": "navigation_load"},
            {"api": "Canvas.toDataURL", "path": ["missed"], "context": "action_associated"}
        ]}
        result = score_record(record, truth)
        assert result["matched_targets"] == 2
        assert result["expected_targets"] == 3
        assert abs(result["target_recall"] - 2 / 3) < 1e-12
        assert result["distinct_api_paths_observed"] == 3
        assert result["total_wall_seconds"] == 2
        assert result["duplicate_api_events"] == 1
        assert len(result["missed_targets"]) == 1
        assert score_record({"status": "failed"}, {"targets": []})["target_recall"] is None
        timed = score_record({"artifact": str(path), "wall_seconds": 2, "validation_results": [{"wall_seconds": 4}]}, {"targets": []})
        assert timed["total_wall_seconds"] == 6
        missing = score_record({"artifact": str(Path(directory) / "missing.json"), "status": "completed"}, {"targets": [{"api": "Canvas.toDataURL", "path": ["x"], "context": "action_associated"}]})
        assert missing["scoring_status"] == "missing_artifact"
        assert missing["target_recall"] == 0
        malformed_path = Path(directory) / "malformed.json"
        malformed_path.write_text("{", encoding="utf-8")
        malformed = score_record({"artifact": str(malformed_path), "status": "completed"}, {"targets": []})
        assert malformed["scoring_status"] == "malformed_artifact"
    evidence = {"findings": [{"finding_id": "f1", "interaction_path": ["one"], "purpose": "hidden label"}, {"finding_id": "f2", "interaction_path": ["two"]}]}
    plans = {"plans": [{"finding_id": "f1", "deterministic_execution": {"status": "completed", "assessment": "reproducible_action_associated"}}, {"finding_id": "f2", "deterministic_execution": {"status": "completed", "assessment": "inconclusive"}}]}
    feedback = make_feedback(evidence, plans, {"exploration_order": [[], ["one"]]})
    assert feedback["previously_explored_paths"] == [[], ["one"]]
    assert feedback["validated_associations"] == [{"finding_id": "f1", "interaction_path": ["one"], "validation_status": "completed", "assessment": "reproducible_action_associated"}]
    assert "purpose" not in json.dumps(feedback)
    assert crawl_action_reservation(10, 3) == 30
    assert validation_action_reservation(3, 5) == 25
    assert validation_action_reservation(0, 5) == 0
    print("research evaluation scoring checks passed")


if __name__ == "__main__":
    main()
