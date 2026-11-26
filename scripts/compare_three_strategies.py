import csv
import json
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
URL = "http://127.0.0.1:8000/research-store"
OUTPUT_DIRECTORY = ROOT / "data" / "raw" / "three_strategy_comparison"
EXPANSION_BUDGETS = [4, 8, 12, 16]
RANDOM_SEEDS = [1, 2, 3]
MAX_DEPTH = 3
MAX_STATES = 20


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

    if result.returncode != 0:
        raise SystemExit(result.stderr or result.stdout)

    return json.loads(output.read_text(encoding="utf-8"))


def row_from_evidence(evidence, budget):
    summary = evidence["summary"]
    return {
        "strategy": evidence["strategy"],
        "seed": evidence["seed"],
        "expansion_budget": budget,
        "states_discovered": summary["states_discovered"],
        "api_observations_found": summary["api_events"],
        "first_event_expansion": summary["first_event_expansion"],
        "executed_replay_clicks": summary["transitions_attempted"],
        "elapsed_seconds": summary["elapsed_seconds"],
        "errors": json.dumps(evidence["errors"])
    }


def average(runs, field):
    return sum(run["summary"][field] for run in runs) / len(runs)


def main():
    OUTPUT_DIRECTORY.mkdir(parents=True, exist_ok=True)
    rows = []
    results = {}

    for budget in EXPANSION_BUDGETS:
        bfs = run_crawl("bfs", 42, budget)
        random_runs = [run_crawl("random", seed, budget) for seed in RANDOM_SEEDS]
        novelty_runs = [run_crawl("novelty", seed, budget) for seed in RANDOM_SEEDS]
        results[budget] = {"bfs": bfs, "random": random_runs, "novelty": novelty_runs}
        rows.append(row_from_evidence(bfs, budget))
        rows.extend(row_from_evidence(evidence, budget) for evidence in random_runs)
        rows.extend(row_from_evidence(evidence, budget) for evidence in novelty_runs)

    csv_path = OUTPUT_DIRECTORY / "summary.csv"
    fieldnames = [
        "strategy",
        "seed",
        "expansion_budget",
        "states_discovered",
        "api_observations_found",
        "first_event_expansion",
        "executed_replay_clicks",
        "elapsed_seconds",
        "errors"
    ]

    with csv_path.open("w", newline="", encoding="utf-8") as output_file:
        writer = csv.DictWriter(output_file, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    print("pCrawler - Preliminary Comparison on One Controlled Benchmark")
    print()
    print("Budget | BFS states/events | Random avg states/events | Novelty avg states/events")

    for budget in EXPANSION_BUDGETS:
        bfs = results[budget]["bfs"]["summary"]
        random_runs = results[budget]["random"]
        novelty_runs = results[budget]["novelty"]
        random_states = average(random_runs, "states_discovered")
        random_events = average(random_runs, "api_events")
        novelty_states = average(novelty_runs, "states_discovered")
        novelty_events = average(novelty_runs, "api_events")
        print(
            f"{budget:>6} | {bfs['states_discovered']}/{bfs['api_events']:^17} | "
            f"{random_states:.2f}/{random_events:.2f}                 | "
            f"{novelty_states:.2f}/{novelty_events:.2f}"
        )

    print()
    print(f"Evidence saved: {OUTPUT_DIRECTORY}")
    print(f"CSV saved: {csv_path}")


if __name__ == "__main__":
    main()
