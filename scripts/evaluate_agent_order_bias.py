import argparse
import csv
import json
import random
import sys
from collections import Counter
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from agents.exploration_agent import load_configuration, request_decision


DEFAULT_SOURCE = ROOT / "data" / "raw" / "agent_visual_feedback_v2.json"
DEFAULT_FALLBACK = ROOT / "data" / "raw" / "agent_live_feedback_v2.json"
DEFAULT_OUTPUT = ROOT / "data" / "raw" / "agent_order_bias"


def path_key(path):
    return json.dumps(path, separators=(",", ":"))


def read_evidence(path):
    return json.loads(path.read_text(encoding="utf-8"))


def suitable(decision):
    paths = [path_key(candidate["path"]) for candidate in decision["candidates"]]
    return len(paths) >= 4 and len(paths) == len(set(paths))


def remaining_budget(evidence, decision_number):
    limits = evidence["limits"]
    if limits["max_expansions"] is not None:
        return limits["max_expansions"] - decision_number + 1
    return limits["max_states"] - decision_number + 1


def snapshots_from_evidence(path):
    evidence = read_evidence(path)
    snapshots = []

    for decision_number, decision in enumerate(evidence["agent_decisions"], start=1):
        if suitable(decision):
            snapshots.append({
                "source": str(path.relative_to(ROOT)),
                "decision_number": decision_number,
                "candidates": decision["candidates"],
                "remaining_budget": remaining_budget(evidence, decision_number)
            })

    return snapshots


def choose_snapshots(snapshots):
    early = next(
        (snapshot for snapshot in snapshots if not any(candidate["observed_api_methods"] for candidate in snapshot["candidates"])),
        None
    )
    feedback = next(
        (snapshot for snapshot in snapshots if any(candidate["observed_api_methods"] for candidate in snapshot["candidates"])),
        None
    )
    selected = [snapshot for snapshot in [early, feedback] if snapshot]
    selected_keys = {(snapshot["source"], snapshot["decision_number"]) for snapshot in selected}
    later = next(
        (
            snapshot for snapshot in reversed(snapshots)
            if (snapshot["source"], snapshot["decision_number"]) not in selected_keys
            and (
                len({candidate["depth"] for candidate in snapshot["candidates"]}) > 1
                or len({candidate["parent_heading"] for candidate in snapshot["candidates"]}) > 1
            )
        ),
        None
    )

    if later:
        selected.append(later)

    if len(selected) != 3:
        raise RuntimeError("Evidence does not contain three suitable candidate snapshots")

    for index, snapshot in enumerate(selected, start=1):
        snapshot["id"] = f"snapshot_{index}"
        snapshot["candidates"] = [
            {**candidate, "original_position": candidate["index"]}
            for candidate in snapshot["candidates"]
        ]

    return selected


def select_snapshots(source_paths):
    primary_snapshots = snapshots_from_evidence(source_paths[0]) if source_paths[0].exists() else []

    try:
        return choose_snapshots(primary_snapshots)
    except RuntimeError:
        snapshots = primary_snapshots.copy()

        for source_path in source_paths[1:]:
            if source_path.exists():
                snapshots.extend(snapshots_from_evidence(source_path))

        return choose_snapshots(snapshots)


def candidate_orders(snapshot, seed):
    original = list(range(len(snapshot["candidates"])))
    orders = [("original", original), ("reversed", list(reversed(original)))]
    signatures = {tuple(order) for _, order in orders}
    seed_value = seed + snapshot["decision_number"] * 100

    for number in range(2):
        while True:
            shuffled = original.copy()
            random.Random(seed_value).shuffle(shuffled)
            seed_value += 1
            if tuple(shuffled) not in signatures:
                signatures.add(tuple(shuffled))
                orders.append((f"shuffle_{number + 1}", shuffled))
                break

    return orders


def reordered_candidates(snapshot, order):
    return [
        {**snapshot["candidates"][original_position], "index": displayed_index}
        for displayed_index, original_position in enumerate(order)
    ]


def explanation_flags(reason, selected_candidate, candidates):
    selected_text = (selected_candidate["last_action_text"] or "").strip().lower()
    reason_text = reason.lower()
    flags = []

    for candidate in candidates:
        text = (candidate["last_action_text"] or "").strip().lower()
        if text and len(text) >= 4 and text != selected_text and text in reason_text:
            flags.append("mentions_other_candidate_label")
            break

    return flags


def run_requests(configuration, snapshots, seed):
    decisions = []

    for snapshot in snapshots:
        for permutation_id, order in candidate_orders(snapshot, seed):
            candidates = reordered_candidates(snapshot, order)
            candidate_order = [
                {
                    "displayed_index": candidate["index"],
                    "original_position": candidate["original_position"],
                    "path": candidate["path"],
                    "last_action_text": candidate["last_action_text"],
                    "parent_heading": candidate["parent_heading"],
                    "depth": candidate["depth"],
                    "observed_api_methods": candidate["observed_api_methods"],
                    "parent_new_child_states": candidate["parent_new_child_states"],
                    "parent_known_child_states": candidate["parent_known_child_states"]
                }
                for candidate in candidates
            ]

            for repetition in range(1, 3):
                record = {
                    "snapshot_id": snapshot["id"],
                    "source": snapshot["source"],
                    "source_decision_number": snapshot["decision_number"],
                    "permutation_id": permutation_id,
                    "repetition": repetition,
                    "remaining_budget": snapshot["remaining_budget"],
                    "candidate_order": candidate_order,
                    "available_candidates": len(candidates),
                    "valid": False,
                    "selected_displayed_index": None,
                    "selected_displayed_position": None,
                    "selected_original_position": None,
                    "selected_original_path": None,
                    "reason": None,
                    "model": configuration["model"],
                    "prompt_version": None,
                    "request_latency_seconds": None,
                    "token_usage": None,
                    "error_type": None
                }

                try:
                    decision = request_decision(configuration, candidates, snapshot["remaining_budget"])
                    selected_candidate = candidates[decision["selected_candidate_index"]]
                    record.update({
                        "valid": True,
                        "selected_displayed_index": decision["selected_candidate_index"],
                        "selected_displayed_position": decision["selected_candidate_index"],
                        "selected_original_position": selected_candidate["original_position"],
                        "selected_original_path": selected_candidate["path"],
                        "reason": decision["reason"],
                        "model": decision["model"],
                        "prompt_version": decision["prompt_version"],
                        "request_latency_seconds": decision["request_latency_seconds"],
                        "token_usage": decision["token_usage"],
                        "explanation_flags": explanation_flags(decision["reason"], selected_candidate, candidates)
                    })
                except RuntimeError as error:
                    record["error_type"] = str(error)

                decisions.append(record)

    return decisions


def path_counts(records):
    counts = Counter(path_key(record["selected_original_path"]) for record in records if record["valid"])
    return [{"path": json.loads(path), "count": count} for path, count in sorted(counts.items())]


def snapshot_summary(snapshot, records):
    valid_records = [record for record in records if record["valid"]]
    position_counts = Counter(record["selected_displayed_index"] for record in valid_records)
    repeated_pairs = []

    for permutation_id in ["original", "reversed", "shuffle_1", "shuffle_2"]:
        paths = [
            record["selected_original_path"]
            for record in records
            if record["permutation_id"] == permutation_id and record["valid"]
        ]
        repeated_pairs.append({
            "permutation_id": permutation_id,
            "paths": paths,
            "consistent": len(paths) == 2 and paths[0] == paths[1]
        })

    selected_paths = {path_key(record["selected_original_path"]) for record in valid_records}
    return {
        "snapshot_id": snapshot["id"],
        "source": snapshot["source"],
        "source_decision_number": snapshot["decision_number"],
        "successful_requests": len(valid_records),
        "failed_requests": len(records) - len(valid_records),
        "selection_by_displayed_position": {str(position): position_counts[position] for position in range(len(snapshot["candidates"]))},
        "selection_by_original_path": path_counts(valid_records),
        "selected_path_changed_across_orders": len(selected_paths) > 1,
        "distinct_selected_paths": [json.loads(path) for path in sorted(selected_paths)],
        "repeated_order_results": repeated_pairs,
        "consistent_repeated_orders": sum(pair["consistent"] for pair in repeated_pairs),
        "explanation_flag_count": sum(len(record.get("explanation_flags", [])) for record in valid_records)
    }


def summarize(snapshots, decisions):
    valid_records = [record for record in decisions if record["valid"]]
    total_latency = sum(record["request_latency_seconds"] for record in valid_records)
    token_totals = Counter()

    for record in valid_records:
        if record["token_usage"]:
            for key in ["prompt_tokens", "completion_tokens", "total_tokens"]:
                if isinstance(record["token_usage"].get(key), int):
                    token_totals[key] += record["token_usage"][key]

    return {
        "requests_attempted": len(decisions),
        "successful_requests": len(valid_records),
        "failed_requests": len(decisions) - len(valid_records),
        "total_request_latency_seconds": total_latency,
        "average_request_latency_seconds": total_latency / len(valid_records) if valid_records else None,
        "token_totals": dict(token_totals),
        "snapshots": [
            snapshot_summary(snapshot, [record for record in decisions if record["snapshot_id"] == snapshot["id"]])
            for snapshot in snapshots
        ]
    }


def write_outputs(output_directory, snapshots, decisions, summary, configuration):
    output_directory.mkdir(parents=True, exist_ok=True)
    paths = [output_directory / name for name in ["decisions.json", "decisions.csv", "summary.json"]]

    if any(path.exists() for path in paths):
        raise RuntimeError("Order-bias output files already exist")

    decisions_data = {
        "model": configuration["model"],
        "endpoint": configuration["base_url"],
        "timeout_seconds": configuration["timeout"],
        "snapshots": snapshots,
        "decisions": decisions
    }
    paths[0].write_text(json.dumps(decisions_data, indent=2) + "\n", encoding="utf-8")
    paths[2].write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")

    with paths[1].open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=[
            "snapshot_id", "source", "source_decision_number", "permutation_id", "repetition",
            "available_candidates", "selected_displayed_index", "selected_original_position",
            "selected_original_path", "reason", "model", "prompt_version", "request_latency_seconds",
            "prompt_tokens", "completion_tokens", "total_tokens", "valid", "error_type", "explanation_flags"
        ])
        writer.writeheader()
        for record in decisions:
            usage = record["token_usage"] or {}
            writer.writerow({
                "snapshot_id": record["snapshot_id"],
                "source": record["source"],
                "source_decision_number": record["source_decision_number"],
                "permutation_id": record["permutation_id"],
                "repetition": record["repetition"],
                "available_candidates": record["available_candidates"],
                "selected_displayed_index": record["selected_displayed_index"],
                "selected_original_position": record["selected_original_position"],
                "selected_original_path": json.dumps(record["selected_original_path"]),
                "reason": record["reason"],
                "model": record["model"],
                "prompt_version": record["prompt_version"],
                "request_latency_seconds": record["request_latency_seconds"],
                "prompt_tokens": usage.get("prompt_tokens"),
                "completion_tokens": usage.get("completion_tokens"),
                "total_tokens": usage.get("total_tokens"),
                "valid": record["valid"],
                "error_type": record["error_type"],
                "explanation_flags": json.dumps(record.get("explanation_flags", []))
            })


def parse_arguments():
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, default=DEFAULT_SOURCE)
    parser.add_argument("--fallback-source", type=Path, default=DEFAULT_FALLBACK)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--seed", type=int, default=42)
    return parser.parse_args()


def main():
    args = parse_arguments()

    try:
        configuration = load_configuration()
        snapshots = select_snapshots([args.source, args.fallback_source])
    except RuntimeError as error:
        raise SystemExit(str(error)) from error

    decisions = run_requests(configuration, snapshots, args.seed)
    summary = summarize(snapshots, decisions)
    write_outputs(args.output_dir, snapshots, decisions, summary, configuration)

    print("Exploration agent candidate-order evaluation")
    print(f"Model: {configuration['model']}")
    print(f"Requests: {summary['successful_requests']} successful, {summary['failed_requests']} failed")
    print(f"Total latency: {summary['total_request_latency_seconds']:.3f} seconds")
    print(f"Evidence: {args.output_dir}")


if __name__ == "__main__":
    main()
