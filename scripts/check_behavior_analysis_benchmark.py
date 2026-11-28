import json
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DATASET = ROOT / "data/benchmarks/behavior_analysis/benchmark_v1_3.json"
REFERENCE = "benchmark_context.json"
sys.path.insert(0, str(ROOT))

from agents.behavior_analysis_contract import CLASSIFICATIONS


def main():
    dataset = json.loads(DATASET.read_text(encoding="utf-8"))
    cases = dataset["cases"]
    ids = [case["case_id"] for case in cases]
    labels = [case["ground_truth"]["label"] for case in cases]
    if len(ids) != len(set(ids)) or any(label not in CLASSIFICATIONS for label in labels):
        raise SystemExit("Benchmark IDs or labels are invalid")
    if set(case["split"] for case in cases) != {"development", "held_out"}:
        raise SystemExit("Development and held-out splits are required")
    for split, expected in [("development", 2), ("held_out", 8)]:
        split_labels = [case["ground_truth"]["label"] for case in cases if case["split"] == split]
        if any(split_labels.count(label) != expected for label in CLASSIFICATIONS):
            raise SystemExit("Benchmark split is not balanced across labels")
    signatures = {}
    for case in cases:
        finding = case["input_finding"]
        if case["ground_truth"]["label"] in json.dumps(finding):
            raise SystemExit("Ground-truth label leaked into model input")
        if case["ground_truth"]["rationale"] not in json.dumps(case["ground_truth"]):
            raise SystemExit("Ground-truth rationale is missing")
        if case["ground_truth"]["example_type"] not in {"controlled", "constructed"}:
            raise SystemExit("Example provenance is missing")
        if case["ground_truth"]["evidence_source"] == "constructed" and case["ground_truth"]["example_type"] != "constructed":
            raise SystemExit("Constructed evidence is mislabeled")
        if case["ground_truth"]["label"] != "insufficient_evidence" and not finding.get("analysis_context"):
            raise SystemExit("Purpose label lacks explicit supplied context")
        if finding.get("source_references", {}).get("benchmark_case") != REFERENCE:
            raise SystemExit("Benchmark context reference is invalid")
        if any(word in json.dumps(finding).lower() for word in ["password=", "cookie=", "token=", "raw_fingerprint_value"]):
            raise SystemExit("Sensitive benchmark data found")
        context = finding.get("analysis_context", {})
        signatures.setdefault(case["split"], set()).add(context.get("functional_context") or context.get("data_transmission") or context.get("script_purpose") or context.get("related_api_sequence") or finding["interaction_path"][0])
    if signatures["development"] & signatures["held_out"]:
        raise SystemExit("Near-identical scenario appears across splits")
    buckets = {}
    for case in cases:
        number = int(case["case_id"][-2:])
        buckets.setdefault((number - 1) // 10, set()).add(case["ground_truth"]["label"])
    if any(len(values) < 2 for values in buckets.values()):
        raise SystemExit("Case identifiers correlate with label blocks")
    if cases != sorted(cases, key=lambda case: case["case_id"]):
        raise SystemExit("Benchmark ordering is not deterministic")
    print(f"Behavior benchmark check: {len(cases)} cases")
    print(f"Label counts: { {label: labels.count(label) for label in sorted(CLASSIFICATIONS)} }")
    print(f"Development: {sum(case['split'] == 'development' for case in cases)}; held out: {sum(case['split'] == 'held_out' for case in cases)}")


if __name__ == "__main__":
    main()
