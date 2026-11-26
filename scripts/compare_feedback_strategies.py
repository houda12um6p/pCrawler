import csv
import json
import subprocess
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright


ROOT = Path(__file__).resolve().parents[1]
URL = "http://127.0.0.1:8000/feedback-benchmark"
OUTPUT_DIRECTORY = ROOT / "data" / "raw" / "feedback_strategy_comparison"
EXPANSION_BUDGETS = [4, 8, 12, 16, 20, 24]
SEEDED_STRATEGIES = ["random", "novelty", "fp_guided"]
SEEDS = [1, 2, 3, 4, 5]
MAX_DEPTH = 3
MAX_STATES = 30
CATEGORIES = [
    "synthetic_fingerprinting_test",
    "benign_graphics",
    "hardware_query_test"
]


def button_selector(button_id):
    return f"button[id={json.dumps(button_id)}]:visible"


def webgl_available(path):
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        try:
            page = browser.new_page()
            page.goto(URL, wait_until="networkidle")

            for button_id in path:
                page.locator(button_selector(button_id)).click()

            return page.locator("#studioExportResult").text_content() != "WebGL unavailable"
        finally:
            browser.close()


def output_path(strategy, seed, budget):
    name = f"{strategy}_budget_{budget}"

    if strategy != "bfs":
        name = f"{name}_seed_{seed}"

    return OUTPUT_DIRECTORY / f"{name}.json"


def error_evidence(strategy, seed, budget, error):
    return {
        "starting_url": URL,
        "strategy": strategy,
        "seed": seed,
        "limits": {
            "max_depth": MAX_DEPTH,
            "max_states": MAX_STATES,
            "max_expansions": budget
        },
        "states": [],
        "transitions": [],
        "exploration_order": [],
        "novelty_decisions": [],
        "fp_guided_decisions": [],
        "api_observations": [],
        "unique_api_observations": [],
        "raw_replay_observations": [],
        "errors": [{"error": error}],
        "summary": {
            "states_discovered": None,
            "expansions_attempted": None,
            "states_expanded": None,
            "transitions_attempted": None,
            "api_events": None,
            "elapsed_seconds": None,
            "stop_reason": "execution_error"
        }
    }


def run_crawl(strategy, seed, budget):
    output = output_path(strategy, seed, budget)
    result = subprocess.run(
        [
            sys.executable,
            "scripts/crawl_journey.py",
            "--url",
            URL,
            "--output",
            str(output),
            "--max-depth",
            str(MAX_DEPTH),
            "--max-states",
            str(MAX_STATES),
            "--max-expansions",
            str(budget),
            "--strategy",
            strategy,
            "--seed",
            str(seed)
        ],
        cwd=ROOT,
        text=True,
        capture_output=True
    )

    if result.returncode == 0 and output.exists():
        return json.loads(output.read_text(encoding="utf-8"))

    evidence = error_evidence(strategy, seed, budget, result.stderr or result.stdout or "Crawler failed")
    output.write_text(json.dumps(evidence, indent=2) + "\n", encoding="utf-8")
    return evidence


def event_apis(events):
    return [event["api"] for event in events]


def behavior_result(evidence, observation, is_webgl_available):
    if observation["intended_behavior_category"] == "hardware_query_test" and not is_webgl_available:
        return None, None

    states = {state["heading"]: state for state in evidence["states"]}
    state = states.get(observation["heading"])

    if state is None or state["path"] != observation["expected_trigger_path"]:
        return False, None

    trace = state["interaction_trace"][-1]
    expected_events = [observation["expected_api"]] * observation["expected_relevant_api_calls"]

    if (
        not state["attribution_complete"]
        or trace["action_prefix"] != observation["expected_trigger_path"]
        or event_apis(state["events"]) != expected_events
        or event_apis(trace["events"]) != expected_events
    ):
        return False, None

    matching_observation = next(
        (
            item for item in evidence["unique_api_observations"]
            if item["path"] == observation["expected_trigger_path"]
        ),
        None
    )
    return True, matching_observation


def evaluate_run(evidence, observations, is_webgl_available):
    counts = {category: 0 for category in CATEGORIES}
    discoveries = []

    if evidence["summary"]["states_discovered"] is None:
        return {category: None for category in CATEGORIES}, discoveries, None, None

    for observation in observations:
        found, evidence_item = behavior_result(evidence, observation, is_webgl_available)
        category = observation["intended_behavior_category"]

        if found is None:
            counts[category] = None
        elif found:
            counts[category] += 1
            discoveries.append((observation, evidence_item))

    synthetic_discoveries = [
        item for item in discoveries
        if item[0]["intended_behavior_category"] == "synthetic_fingerprinting_test"
    ]

    if not synthetic_discoveries:
        return counts, discoveries, None, None

    first = min(synthetic_discoveries, key=lambda item: item[1]["expansion"])
    return counts, discoveries, first[1]["expansion"], first[1]["observed_at_seconds"]


def fp_metrics(evidence):
    decisions = evidence.get("fp_guided_decisions", [])
    bonuses = [decision["api_feedback_bonus"] for decision in decisions]
    return {
        "nonzero_feedback_selections": sum(bonus > 0 for bonus in bonuses),
        "maximum_feedback_bonus": max(bonuses, default=0),
        "parent_feedback_selections": sum(
            decision["distinct_parent_api_method_count"] > 0 for decision in decisions
        ),
        "sibling_feedback_selections": sum(
            decision["previous_event_positive_sibling_count"] > 0 for decision in decisions
        )
    }


def order_comparison(fp_evidence, novelty_evidence):
    fp_order = fp_evidence["exploration_order"]
    novelty_order = novelty_evidence["exploration_order"]
    limit = min(len(fp_order), len(novelty_order))
    divergence_index = next(
        (index for index in range(limit) if fp_order[index] != novelty_order[index]),
        None
    )

    if divergence_index is None and len(fp_order) != len(novelty_order):
        divergence_index = limit

    result = {
        "order_differs": divergence_index is not None,
        "first_divergence_selection": divergence_index + 1 if divergence_index is not None else None,
        "feedback_changed_ranking_at_divergence": None,
        "synthetic_difference_from_novelty": None
    }

    if divergence_index is None or divergence_index >= len(fp_evidence["fp_guided_decisions"]):
        return result

    decision = fp_evidence["fp_guided_decisions"][divergence_index]
    priorities = decision.get("frontier_priorities", [])
    selected = next((item for item in priorities if item["path"] == decision["path"]), None)

    if selected is None:
        return result

    highest_priority_score = max(item["priority_score"] for item in priorities)
    result["feedback_changed_ranking_at_divergence"] = (
        selected["api_feedback_bonus"] > 0
        and selected["priority_score"] == highest_priority_score
        and any(
            candidate["path"] != selected["path"]
            and candidate["generic_novelty_score"] >= selected["generic_novelty_score"]
            and candidate["priority_score"] < selected["priority_score"]
            for candidate in priorities
        )
    )
    return result


def row_from_run(evidence, budget, counts, first_synthetic_expansion, first_synthetic_time, comparison):
    summary = evidence["summary"]
    feedback = fp_metrics(evidence) if evidence["strategy"] == "fp_guided" else None
    return {
        "strategy": evidence["strategy"],
        "seed": "" if evidence["strategy"] == "bfs" else evidence["seed"],
        "expansion_budget": budget,
        "states_discovered": summary["states_discovered"],
        "expansions_attempted": summary["expansions_attempted"],
        "states_expanded": summary["states_expanded"],
        "executed_replay_clicks": summary["transitions_attempted"],
        "newly_attributed_api_observations": summary["api_events"],
        "synthetic_fingerprinting_test_behaviors": counts["synthetic_fingerprinting_test"],
        "benign_graphics_behaviors": counts["benign_graphics"],
        "hardware_query_behaviors": counts["hardware_query_test"],
        "first_synthetic_discovery_expansion": first_synthetic_expansion,
        "time_to_first_synthetic_seconds": first_synthetic_time,
        "elapsed_seconds": summary["elapsed_seconds"],
        "stop_reason": summary["stop_reason"],
        "fp_nonzero_feedback_selections": None if feedback is None else feedback["nonzero_feedback_selections"],
        "fp_maximum_feedback_bonus": None if feedback is None else feedback["maximum_feedback_bonus"],
        "fp_parent_feedback_selections": None if feedback is None else feedback["parent_feedback_selections"],
        "fp_sibling_feedback_selections": None if feedback is None else feedback["sibling_feedback_selections"],
        "fp_order_differs_from_novelty": None if comparison is None else comparison["order_differs"],
        "fp_first_divergence_selection": None if comparison is None else comparison["first_divergence_selection"],
        "fp_feedback_changed_ranking_at_divergence": None if comparison is None else comparison["feedback_changed_ranking_at_divergence"],
        "fp_synthetic_difference_from_novelty": None if comparison is None else comparison["synthetic_difference_from_novelty"],
        "errors": json.dumps(evidence["errors"])
    }


def completed_runs(runs):
    return [run for run in runs if run["summary"]["states_discovered"] is not None]


def average(values):
    values = [value for value in values if value is not None]
    return sum(values) / len(values) if values else None


def format_average(value):
    return "unavailable" if value is None else f"{value:.2f}"


def synthetic_success_rate(evaluations):
    values = [counts["synthetic_fingerprinting_test"] for counts, _, _, _ in evaluations]
    values = [value for value in values if value is not None]
    return "unavailable" if not values else f"{100 * sum(value > 0 for value in values) / len(values):.0f}%"


def write_csv(rows):
    fieldnames = [
        "strategy",
        "seed",
        "expansion_budget",
        "states_discovered",
        "expansions_attempted",
        "states_expanded",
        "executed_replay_clicks",
        "newly_attributed_api_observations",
        "synthetic_fingerprinting_test_behaviors",
        "benign_graphics_behaviors",
        "hardware_query_behaviors",
        "first_synthetic_discovery_expansion",
        "time_to_first_synthetic_seconds",
        "elapsed_seconds",
        "stop_reason",
        "fp_nonzero_feedback_selections",
        "fp_maximum_feedback_bonus",
        "fp_parent_feedback_selections",
        "fp_sibling_feedback_selections",
        "fp_order_differs_from_novelty",
        "fp_first_divergence_selection",
        "fp_feedback_changed_ranking_at_divergence",
        "fp_synthetic_difference_from_novelty",
        "errors"
    ]
    csv_path = OUTPUT_DIRECTORY / "summary.csv"

    with csv_path.open("w", newline="", encoding="utf-8") as output_file:
        writer = csv.DictWriter(output_file, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    return csv_path


def verify_runs(results, rows, csv_path):
    all_runs = [evidence for group in results.values() for runs in group.values() for evidence in runs]

    if len(all_runs) != 96 or len(rows) != 96:
        raise SystemExit("Experiment did not attempt exactly 96 runs")

    for evidence in all_runs:
        json.loads(output_path(
            evidence["strategy"], evidence["seed"], evidence["limits"]["max_expansions"]
        ).read_text(encoding="utf-8"))

        attempted = evidence["summary"]["expansions_attempted"]
        budget = evidence["limits"]["max_expansions"]

        if attempted is not None and attempted > budget:
            raise SystemExit("A run exceeded its expansion budget")
        if len({state["id"] for state in evidence["states"]}) != len(evidence["states"]):
            raise SystemExit("A run counted duplicate states")

    with csv_path.open(newline="", encoding="utf-8") as input_file:
        csv_rows = list(csv.DictReader(input_file))

    if len(csv_rows) != len(rows):
        raise SystemExit("CSV rows do not match experiment runs")


def print_summary(results, evaluations):
    print("pCrawler - Feedback Benchmark Preliminary Comparison")
    print()
    print("Budget | BFS states/synthetic/benign/hardware | Random averages and synthetic rate | Novelty averages and synthetic rate | FP-Guided averages and synthetic rate")

    for budget in EXPANSION_BUDGETS:
        group = results[budget]
        bfs = group["bfs"][0]
        bfs_counts = evaluations[budget]["bfs"][0][0]
        bfs_text = (
            f"{bfs['summary']['states_discovered']}/"
            f"{bfs_counts['synthetic_fingerprinting_test']}/"
            f"{bfs_counts['benign_graphics']}/"
            f"{bfs_counts['hardware_query_test']}"
        )
        strategy_text = []

        for strategy in SEEDED_STRATEGIES:
            runs = group[strategy]
            strategy_evaluations = evaluations[budget][strategy]
            states = average([run["summary"]["states_discovered"] for run in completed_runs(runs)])
            synthetic = average([item[0]["synthetic_fingerprinting_test"] for item in strategy_evaluations])
            benign = average([item[0]["benign_graphics"] for item in strategy_evaluations])
            hardware = average([item[0]["hardware_query_test"] for item in strategy_evaluations])
            strategy_text.append(
                f"{format_average(states)}/{format_average(synthetic)}/{format_average(benign)}/{format_average(hardware)}/{synthetic_success_rate(strategy_evaluations)}"
            )

        print(f"{budget:>6} | {bfs_text:^38} | {strategy_text[0]:^39} | {strategy_text[1]:^39} | {strategy_text[2]:^39}")

    print()
    print("Values are average states/synthetic/benign/hardware and synthetic discovery rate across five exploratory seeds.")
    print("Ground truth was applied only after crawling for offline evaluation.")

    print()
    print("FP-Guided versus Novelty")
    print("Budget | Different orders | Ranking changes at first divergence | FP synthetic minus Novelty synthetic")

    for budget in EXPANSION_BUDGETS:
        comparisons = evaluations[budget]["fp_comparisons"]
        different_orders = sum(item["order_differs"] for item in comparisons)
        ranking_changes = sum(item["feedback_changed_ranking_at_divergence"] is True for item in comparisons)
        synthetic_difference = sum(
            item["synthetic_difference_from_novelty"]
            for item in comparisons
            if item["synthetic_difference_from_novelty"] is not None
        )
        print(f"{budget:>6} | {different_orders}/5             | {ranking_changes}/5                              | {synthetic_difference:+d}")


def main():
    evaluate_only = "--evaluate-only" in sys.argv

    if OUTPUT_DIRECTORY.exists() and any(OUTPUT_DIRECTORY.iterdir()) and not evaluate_only:
        raise SystemExit("Feedback comparison output directory already contains evidence")

    if evaluate_only:
        results = {
            budget: {
                "bfs": [json.loads(output_path("bfs", 42, budget).read_text(encoding="utf-8"))],
                **{
                    strategy: [
                        json.loads(output_path(strategy, seed, budget).read_text(encoding="utf-8"))
                        for seed in SEEDS
                    ]
                    for strategy in SEEDED_STRATEGIES
                }
            }
            for budget in EXPANSION_BUDGETS
        }
    else:
        OUTPUT_DIRECTORY.mkdir(parents=True, exist_ok=True)
        results = {}

        for budget in EXPANSION_BUDGETS:
            results[budget] = {"bfs": [run_crawl("bfs", 42, budget)]}

            for strategy in SEEDED_STRATEGIES:
                results[budget][strategy] = [
                    run_crawl(strategy, seed, budget) for seed in SEEDS
                ]

    ground_truth = json.loads(
        (ROOT / "fixtures" / "feedback_benchmark_ground_truth.json").read_text(encoding="utf-8")
    )
    observations = ground_truth["api_observations"]
    export_path = next(
        item["expected_trigger_path"] for item in observations
        if item["intended_behavior_category"] == "hardware_query_test"
    )
    is_webgl_available = webgl_available(export_path)
    evaluations = {}
    rows = []

    for budget, group in results.items():
        evaluations[budget] = {"fp_comparisons": []}
        novelty_by_seed = {
            evidence["seed"]: evidence for evidence in group["novelty"]
        }
        novelty_evaluations_by_seed = {}

        for strategy, runs in group.items():
            evaluations[budget][strategy] = []

            for evidence in runs:
                evaluation = evaluate_run(evidence, observations, is_webgl_available)
                evaluations[budget][strategy].append(evaluation)
                comparison = None

                if strategy == "novelty":
                    novelty_evaluations_by_seed[evidence["seed"]] = evaluation

                if strategy == "fp_guided":
                    comparison = order_comparison(evidence, novelty_by_seed[evidence["seed"]])
                    novelty_counts = novelty_evaluations_by_seed[evidence["seed"]][0]
                    fp_synthetic = evaluation[0]["synthetic_fingerprinting_test"]
                    novelty_synthetic = novelty_counts["synthetic_fingerprinting_test"]

                    if fp_synthetic is not None and novelty_synthetic is not None:
                        comparison["synthetic_difference_from_novelty"] = fp_synthetic - novelty_synthetic

                    evaluations[budget]["fp_comparisons"].append(comparison)

                rows.append(row_from_run(
                    evidence,
                    budget,
                    evaluation[0],
                    evaluation[2],
                    evaluation[3],
                    comparison
                ))


    csv_path = write_csv(rows)
    verify_runs(results, rows, csv_path)
    print_summary(results, evaluations)
    print()
    print("Runs attempted: 96")
    print(f"WebGL available: {is_webgl_available}")
    print(f"Evidence saved: {OUTPUT_DIRECTORY}")
    print(f"CSV saved: {csv_path}")


if __name__ == "__main__":
    main()
