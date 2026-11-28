import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.evaluate_behavior_analysis import evaluate, score_cases


def main():
    labels = ["likely_benign", "potentially_fingerprinting_related", "insufficient_evidence"]
    cases = [{"case_id": f"c{index}", "ground_truth": {"label": label}} for index, label in enumerate(labels * 2)]
    abstain = {case["case_id"]: "insufficient_evidence" for case in cases}
    result = score_cases(cases, abstain)
    assert result["accuracy"] == 2 / 6
    assert result["per_class"]["insufficient_evidence"]["precision"] == 1 / 3
    assert result["per_class"]["insufficient_evidence"]["recall"] == 1
    assert result["confusion_matrix"]["likely_benign"]["insufficient_evidence"] == 2
    partial = score_cases(cases, {"c0": "likely_benign"})
    assert partial["unavailable_predictions"] == 5
    assert partial["accuracy"] == 1 / 6
    assert partial["confusion_matrix"]["potentially_fingerprinting_related"]["unavailable"] == 2
    report = evaluate({"dataset_version": "test", "cases": cases}, {"baseline": abstain, "raw_qwen": {}, "guarded_qwen": abstain})
    assert report["abstention"]["baseline"]["correct_abstentions_on_insufficient"] == 2
    assert report["abstention"]["baseline"]["incorrect_abstentions_on_supported"] == 4
    assert report["abstention"]["baseline"]["substantive_coverage_on_supported"] == 0
    assert report["models"]["raw_qwen"]["unavailable_predictions"] == 6
    print("Behavior analysis evaluation check: passed")


if __name__ == "__main__":
    main()
