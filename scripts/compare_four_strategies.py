import csv
import json
import subprocess
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright


ROOT = Path(__file__).resolve().parents[1]
URL = "http://127.0.0.1:8000/research-store"
OUTPUT_DIRECTORY = ROOT / "data" / "raw" / "four_strategy_comparison"
EXPANSION_BUDGETS = [4, 6, 8, 12, 16]
RANDOM_SEEDS = [1, 2, 3, 4, 5]
MAX_DEPTH = 3
MAX_STATES = 20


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

            return page.locator("#viewerResult").text_content() != "WebGL unavailable"
        finally:
            browser.close()


def run_crawl(strategy, seed, budget):
    name = f"{strategy}_budget_{budget}"

    if strategy != "bfs":
        name = f"{name}_seed_{seed}"

    output = OUTPUT_DIRECTORY / f"{name}.json"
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

    evidence = {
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
        "api_observations": [],
        "errors": [{"error": result.stderr or result.stdout or "Crawler did not produce evidence"}],
        "summary": {
            "states_discovered": None,
            "expansions_attempted": None,
            "transitions_attempted": None,
            "api_events": None,
            "first_event_path": None,
            "first_event_expansion": None,
            "time_to_first_event_seconds": None,
            "elapsed_seconds": None,
            "stop_reason": "execution_error"
        }
    }
    output.write_text(json.dumps(evidence, indent=2) + "\n", encoding="utf-8")
    return evidence


def evaluate_behaviors(evidence, observations, is_webgl_available):
    states = {state["heading"]: state for state in evidence["states"]}
    results = {}

    for observation in observations:
        category = observation["intended_behavior_category"]

        if category == "hardware_query_test" and not is_webgl_available:
            results[category] = None
            continue

        state = states.get(observation["heading"])

        if state is None or state["path"] != observation["expected_trigger_path"]:
            results[category] = False
            continue

        expected_apis = [observation["expected_api"]] * observation["expected_relevant_api_calls"]
        results[category] = [event["api"] for event in state["events"]] == expected_apis

    return results


def distinct_api_methods(evidence):
    return len({event["api"] for observation in evidence["api_observations"] for event in observation["events"]})


def fp_feedback(evidence):
    bonuses = [decision["api_feedback_bonus"] for decision in evidence.get("fp_guided_decisions", [])]
    return sum(bonus > 0 for bonus in bonuses), max(bonuses, default=0)


def row_from_run(evidence, budget, behaviors, nonzero_bonus, maximum_bonus, order_differs):
    summary = evidence["summary"]
    return {
        "strategy": evidence["strategy"],
        "seed": evidence["seed"],
        "expansion_budget": budget,
        "states_discovered": summary["states_discovered"],
        "expansions_attempted": summary["expansions_attempted"],
        "executed_replay_clicks": summary["transitions_attempted"],
        "api_observations": summary["api_events"],
        "distinct_api_methods": distinct_api_methods(evidence),
        "first_event_path": json.dumps(summary["first_event_path"]),
        "first_event_expansion": summary["first_event_expansion"],
        "time_to_first_event_seconds": summary["time_to_first_event_seconds"],
        "elapsed_seconds": summary["elapsed_seconds"],
        "stop_reason": summary["stop_reason"],
        "synthetic_fingerprinting_test": behaviors["synthetic_fingerprinting_test"],
        "benign_graphics": behaviors["benign_graphics"],
        "hardware_query_test": behaviors["hardware_query_test"],
        "fp_nonzero_bonus_selections": nonzero_bonus,
        "fp_max_feedback_bonus": maximum_bonus,
        "fp_order_differs_from_novelty": order_differs,
        "errors": json.dumps(evidence["errors"])
    }


def completed_runs(runs):
    return [run for run in runs if run["summary"]["states_discovered"] is not None]


def average(runs, field):
    values = [run["summary"][field] for run in completed_runs(runs)]
    return sum(values) / len(values) if values else None


def behavior_rate(runs, category):
    values = [behavior[category] for _, behavior in runs if behavior[category] is not None]
    return f"{sum(values)}/{len(values)}" if values else "unavailable"


def behavior_total(behaviors):
    return sum(value is True for value in behaviors.values())


def behavior_success_rate(runs):
    values = [behavior_total(behaviors) > 0 for _, behaviors in runs]
    return sum(values) / len(values) if values else None


def behavior_text(value):
    if value is None:
        return "unavailable"
    return str(int(value))


def main():
    OUTPUT_DIRECTORY.mkdir(parents=True, exist_ok=True)
    ground_truth = json.loads((ROOT / "fixtures" / "research_store_ground_truth.json").read_text(encoding="utf-8"))
    observations = ground_truth["api_observations"]
    viewer_observation = next(item for item in observations if item["intended_behavior_category"] == "hardware_query_test")
    is_webgl_available = webgl_available(viewer_observation["expected_trigger_path"])
    rows = []
    results = {}
    runs_attempted = 0

    for budget in EXPANSION_BUDGETS:
        bfs = run_crawl("bfs", 42, budget)
        runs_attempted += 1
        random_runs = []
        novelty_runs = []
        fp_guided_runs = []

        for seed in RANDOM_SEEDS:
            random_runs.append(run_crawl("random", seed, budget))
            novelty_runs.append(run_crawl("novelty", seed, budget))
            fp_guided_runs.append(run_crawl("fp_guided", seed, budget))
            runs_attempted += 3

        results[budget] = {
            "bfs": bfs,
            "random": random_runs,
            "novelty": novelty_runs,
            "fp_guided": fp_guided_runs
        }

        bfs_behaviors = evaluate_behaviors(bfs, observations, is_webgl_available)
        rows.append(row_from_run(bfs, budget, bfs_behaviors, None, None, None))

        for strategy, runs in [("random", random_runs), ("novelty", novelty_runs), ("fp_guided", fp_guided_runs)]:
            for index, evidence in enumerate(runs):
                behaviors = evaluate_behaviors(evidence, observations, is_webgl_available)

                if strategy == "fp_guided":
                    nonzero_bonus, maximum_bonus = fp_feedback(evidence)
                    order_differs = evidence["exploration_order"] != novelty_runs[index]["exploration_order"]
                else:
                    nonzero_bonus, maximum_bonus, order_differs = None, None, None

                rows.append(row_from_run(evidence, budget, behaviors, nonzero_bonus, maximum_bonus, order_differs))

    csv_path = OUTPUT_DIRECTORY / "summary.csv"
    fieldnames = [
        "strategy",
        "seed",
        "expansion_budget",
        "states_discovered",
        "expansions_attempted",
        "executed_replay_clicks",
        "api_observations",
        "distinct_api_methods",
        "first_event_path",
        "first_event_expansion",
        "time_to_first_event_seconds",
        "elapsed_seconds",
        "stop_reason",
        "synthetic_fingerprinting_test",
        "benign_graphics",
        "hardware_query_test",
        "fp_nonzero_bonus_selections",
        "fp_max_feedback_bonus",
        "fp_order_differs_from_novelty",
        "errors"
    ]

    with csv_path.open("w", newline="", encoding="utf-8") as output_file:
        writer = csv.DictWriter(output_file, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    print("pCrawler - Four-Strategy Preliminary Comparison")
    print()
    print("Budget | BFS states/behaviors | Random avg states/behaviors/success | Novelty avg states/behaviors/success | FP avg states/behaviors/success")

    for budget in EXPANSION_BUDGETS:
        group = results[budget]
        bfs = group["bfs"]
        bfs_behaviors = behavior_total(evaluate_behaviors(bfs, observations, is_webgl_available))
        random_runs = [(run, evaluate_behaviors(run, observations, is_webgl_available)) for run in group["random"]]
        novelty_runs = [(run, evaluate_behaviors(run, observations, is_webgl_available)) for run in group["novelty"]]
        fp_guided_runs = [(run, evaluate_behaviors(run, observations, is_webgl_available)) for run in group["fp_guided"]]
        random_behavior_average = sum(behavior_total(behavior) for _, behavior in random_runs) / len(random_runs)
        novelty_behavior_average = sum(behavior_total(behavior) for _, behavior in novelty_runs) / len(novelty_runs)
        fp_behavior_average = sum(behavior_total(behavior) for _, behavior in fp_guided_runs) / len(fp_guided_runs)
        random_success = behavior_success_rate(random_runs)
        novelty_success = behavior_success_rate(novelty_runs)
        fp_success = behavior_success_rate(fp_guided_runs)
        print(
            f"{budget:>6} | {bfs['summary']['states_discovered']}/{bfs_behaviors:^20} | "
            f"{average(group['random'], 'states_discovered'):.2f}/{random_behavior_average:.2f}/{random_success:.0%}                    | "
            f"{average(group['novelty'], 'states_discovered'):.2f}/{novelty_behavior_average:.2f}/{novelty_success:.0%}                     | "
            f"{average(group['fp_guided'], 'states_discovered'):.2f}/{fp_behavior_average:.2f}/{fp_success:.0%}"
        )

    print()
    print("Behavior | Budget | BFS | Random | Novelty | FP-Guided")

    for category in [item["intended_behavior_category"] for item in observations]:
        for budget in EXPANSION_BUDGETS:
            group = results[budget]
            bfs_behavior = evaluate_behaviors(group["bfs"], observations, is_webgl_available)[category]
            random_runs = [(run, evaluate_behaviors(run, observations, is_webgl_available)) for run in group["random"]]
            novelty_runs = [(run, evaluate_behaviors(run, observations, is_webgl_available)) for run in group["novelty"]]
            fp_guided_runs = [(run, evaluate_behaviors(run, observations, is_webgl_available)) for run in group["fp_guided"]]
            print(
                f"{category} | {budget} | {behavior_text(bfs_behavior)} | {behavior_rate(random_runs, category)} | "
                f"{behavior_rate(novelty_runs, category)} | {behavior_rate(fp_guided_runs, category)}"
            )

    print()
    print(f"Runs attempted: {runs_attempted}")
    print(f"WebGL available: {is_webgl_available}")
    print(f"Evidence saved: {OUTPUT_DIRECTORY}")
    print(f"CSV saved: {csv_path}")


if __name__ == "__main__":
    main()
