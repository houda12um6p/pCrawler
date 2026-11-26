import csv
import json
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
URL = "http://127.0.0.1:8000/branching"
OUTPUT_DIRECTORY = ROOT / "data" / "raw" / "strategy_comparison"
EXPANSION_BUDGETS = [2, 3, 4, 5, 6]
RANDOM_SEEDS = [1, 2, 3, 4, 5]
MAX_DEPTH = 2
MAX_STATES = 10


def run_crawl(strategy, seed, budget):
    name = f"{strategy}_budget_{budget}"

    if strategy == "random":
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
        "expansions_attempted": summary["expansions_attempted"],
        "transitions_attempted": summary["transitions_attempted"],
        "event_found": summary["event_discovered"],
        "first_event_expansion": summary["first_event_expansion"],
        "time_to_first_event_seconds": summary["time_to_first_event_seconds"],
        "elapsed_seconds": summary["elapsed_seconds"],
        "errors": json.dumps(evidence["errors"])
    }


def main():
    OUTPUT_DIRECTORY.mkdir(parents=True, exist_ok=True)
    rows = []
    results = {}

    for budget in EXPANSION_BUDGETS:
        bfs = run_crawl("bfs", 42, budget)
        random_runs = [run_crawl("random", seed, budget) for seed in RANDOM_SEEDS]
        results[budget] = {"bfs": bfs, "random": random_runs}
        rows.append(row_from_evidence(bfs, budget))
        rows.extend(row_from_evidence(evidence, budget) for evidence in random_runs)

    csv_path = OUTPUT_DIRECTORY / "summary.csv"
    fieldnames = [
        "strategy",
        "seed",
        "expansion_budget",
        "states_discovered",
        "expansions_attempted",
        "transitions_attempted",
        "event_found",
        "first_event_expansion",
        "time_to_first_event_seconds",
        "elapsed_seconds",
        "errors"
    ]

    with csv_path.open("w", newline="", encoding="utf-8") as output_file:
        writer = csv.DictWriter(output_file, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    print("pCrawler - Strategy Comparison")
    print()
    print("Budget | BFS event | Random events | Avg random states | Avg random seconds")

    for budget in EXPANSION_BUDGETS:
        bfs = results[budget]["bfs"]["summary"]
        random_runs = results[budget]["random"]
        random_events = sum(run["summary"]["event_discovered"] for run in random_runs)
        average_states = sum(run["summary"]["states_discovered"] for run in random_runs) / len(random_runs)
        average_seconds = sum(run["summary"]["elapsed_seconds"] for run in random_runs) / len(random_runs)
        bfs_event = "yes" if bfs["event_discovered"] else "no"
        print(f"{budget:>6} | {bfs_event:^9} | {random_events}/5          | {average_states:>17.2f} | {average_seconds:>18.3f}")

    print()
    print(f"Evidence saved: {OUTPUT_DIRECTORY}")
    print(f"CSV saved: {csv_path}")


if __name__ == "__main__":
    main()
