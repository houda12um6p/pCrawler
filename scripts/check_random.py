import json
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
URL = "http://127.0.0.1:8000/branching"
TO_DATA_URL_API = "HTMLCanvasElement.prototype.toDataURL"


def run_crawl(name, strategy, seed, max_states):
    output = f"data/raw/{name}.json"
    result = subprocess.run(
        [
            sys.executable,
            "scripts/crawl_journey.py",
            "--url",
            URL,
            "--output",
            output,
            "--max-depth",
            "2",
            "--max-states",
            str(max_states),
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

    return json.loads((ROOT / output).read_text(encoding="utf-8"))


def verify_full_run(evidence, strategy, seed):
    states = evidence["states"]
    comparison = next(state for state in states if state["heading"] == "Product Comparison")
    summary = evidence["summary"]

    if evidence["strategy"] != strategy or evidence["seed"] != seed:
        raise SystemExit("Crawler did not record the requested strategy and seed")
    if len(states) != 6 or len({state["id"] for state in states}) != 6:
        raise SystemExit("Crawler did not discover six unique states")
    if [event["api"] for event in comparison["events"]] != [TO_DATA_URL_API]:
        raise SystemExit("Comparison state did not record one toDataURL event")
    if any(state["events"] for state in states if state["id"] != comparison["id"]):
        raise SystemExit("A non-comparison state recorded API events")
    if summary["states_discovered"] != 6 or summary["states_expanded"] != 6:
        raise SystemExit("Crawler metrics did not record six expanded states")
    if summary["api_events_observed"] != 1 or not summary["event_discovered"]:
        raise SystemExit("Crawler metrics did not record the Canvas event")
    if summary["first_event_path"] != ["browseProducts", "compareProducts"]:
        raise SystemExit("Crawler recorded an unexpected first event path")
    if summary["action_transitions_attempted"] < 5 or summary["elapsed_seconds"] < 0:
        raise SystemExit("Crawler metrics are incomplete")
    if evidence["errors"]:
        raise SystemExit("Crawler recorded exploration errors")


def verify_limited_run(evidence):
    states = evidence["states"]

    if len(states) > evidence["limits"]["max_states"]:
        raise SystemExit("Limited crawl exceeded the state limit")
    if len({state["id"] for state in states}) != len(states):
        raise SystemExit("Limited crawl counted duplicate states")
    if len(states) >= 6:
        raise SystemExit("Limited crawl did not use a smaller exploration budget")


def main():
    crawler_source = (ROOT / "scripts" / "crawl_journey.py").read_text(encoding="utf-8")

    if "browseProducts" in crawler_source or "compareProducts" in crawler_source:
        raise SystemExit("Crawler contains hardcoded branching button IDs")

    bfs = run_crawl("random_check_bfs", "bfs", 42, 10)
    random_runs = {
        seed: run_crawl(f"random_check_seed_{seed}", "random", seed, 10)
        for seed in [1, 2, 3]
    }
    random_repeat = run_crawl("random_check_seed_1_repeat", "random", 1, 10)
    limited_seed_1 = run_crawl("random_check_limited_seed_1", "random", 1, 5)
    limited_seed_2 = run_crawl("random_check_limited_seed_2", "random", 2, 5)

    verify_full_run(bfs, "bfs", 42)

    for seed, evidence in random_runs.items():
        verify_full_run(evidence, "random", seed)

    if random_runs[1]["exploration_order"] != random_repeat["exploration_order"]:
        raise SystemExit("The same random seed did not reproduce the exploration order")
    if len({json.dumps(evidence["exploration_order"]) for evidence in random_runs.values()}) < 2:
        raise SystemExit("Different random seeds did not produce different exploration orders")

    verify_limited_run(limited_seed_1)
    verify_limited_run(limited_seed_2)

    if limited_seed_1["exploration_order"] == limited_seed_2["exploration_order"]:
        raise SystemExit("Limited random runs did not demonstrate order differences")
    if limited_seed_1["summary"]["event_discovered"] == limited_seed_2["summary"]["event_discovered"]:
        raise SystemExit("Limited random runs did not demonstrate different event findings")

    print("Random frontier exploration check")
    print(f"BFS states: {bfs['summary']['states_discovered']}")

    for seed, evidence in random_runs.items():
        print(
            f"Random seed {seed}: {evidence['summary']['states_discovered']} states, "
            f"event found: {evidence['summary']['event_discovered']}"
        )

    print(
        f"Limited seed 1: {limited_seed_1['summary']['states_discovered']} states, "
        f"event found: {limited_seed_1['summary']['event_discovered']}"
    )
    print(
        f"Limited seed 2: {limited_seed_2['summary']['states_discovered']} states, "
        f"event found: {limited_seed_2['summary']['event_discovered']}"
    )
    print("Evidence: data/raw/random_check_seed_1.json")


if __name__ == "__main__":
    main()
