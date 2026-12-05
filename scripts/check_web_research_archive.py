from math import isclose
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from web_backend.jobs import argv_for_job, validate_job_config
from web_backend import supplementary


def main():
    data = supplementary.supplementary_evaluation()
    assert data["available"] and data["model_requests"] == 80 and len(data["runs"]) == 90
    assert [item["hits"] for item in data["exploration"]] == [27, 36, 31, 31, 36]
    assert all((item["crawls"], item["opportunities"]) == (18, 72) for item in data["exploration"])
    assert {row["seed"] for row in data["runs"]} == {42, 43, 44}
    assert {row["cap"] for row in data["runs"]} == {4, 8, 16}
    assert {row["route"] for row in data["runs"]} == {"/feedback-benchmark", "/research-store"}
    assert len({(row["strategy"], row["route"], row["seed"], row["cap"]) for row in data["runs"]}) == 90
    exploration = {row["strategy"]: row for row in data["exploration"]}
    assert round(exploration["random"]["mean_seconds"], 2) == 9.43
    assert round(exploration["agent"]["mean_seconds"], 2) == 26.41
    assert round(exploration["random"]["mean_recall"], 4) == 0.5037
    assert round(exploration["agent"]["mean_recall"], 4) == 0.5111
    models = {(row["agent"], row["model"], row["view"]): row for row in data["models"]}
    for size, view, correct in (("3b", "baseline", 8), ("3b", "guarded_qwen", 8),
                                ("7b", "raw_qwen", 11), ("7b", "guarded_qwen", 18)):
        row = models["behavior", f"qwen2.5:{size}", view]
        assert row["cases"] == 24 and isclose(row["accuracy"], correct / 24)
    guarded = models["behavior", "qwen2.5:7b", "guarded_qwen"]
    assert isclose(guarded["coverage"], 10 / 24) and guarded["selective_accuracy"] == 1
    for size, correct in (("3b", 7), ("7b", 10)):
        raw = models["validation", f"qwen2.5:{size}", "raw_qwen"]
        guarded = models["validation", f"qwen2.5:{size}", "guarded_qwen"]
        assert raw["cases"] == guarded["cases"] == 16 and raw["accuracy"] == correct / 16
        assert (guarded["accuracy"], guarded["accepted_proposals"], guarded["fallback_count"]) == (1, 0, 16)
    assert "data/raw/" not in str(data)
    with tempfile.TemporaryDirectory() as folder, patch.object(supplementary, "EXPORT", Path(folder)):
        assert supplementary.supplementary_evaluation() == {"available": False}
    config = validate_job_config({"fixture_id": "research_store", "seed": 43, "max_expansions": 16, "max_depth": 3, "wall_clock_seconds": 90})
    command = argv_for_job(config, "data/raw/check", "python", "scripts/run_pcrawler_pipeline.py")
    for field, value in {"--target-url": "http://127.0.0.1:8000/research-store", "--seed": "43", "--max-expansions": "16", "--max-depth": "3", "--wall-clock-seconds": "90"}.items():
        assert command[command.index(field) + 1] == value
    for config in ({"seed": 45}, {"max_depth": 4}, {"max_expansions": 17}, {"wall_clock_seconds": 601}, {"model": "arbitrary"}, {"strategy": "agent", "max_llm_calls": 1}):
        try:
            validate_job_config(config)
        except ValueError:
            continue
        raise AssertionError(config)
    print("Published results, archive availability and bounded job configuration passed")


if __name__ == "__main__":
    main()
