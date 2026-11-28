import json
import argparse
import os
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from agents.orchestrator import make_feedback, run_pipeline, write_new


def ensure_fixture():
    try:
        with urlopen("http://127.0.0.1:8000/", timeout=1):
            return None
    except Exception:
        process = subprocess.Popen([sys.executable, str(ROOT / "fixtures/app.py")], cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(50):
            if process.poll() is not None:
                raise RuntimeError("Local fixture server did not start")
            try:
                with urlopen("http://127.0.0.1:8000/", timeout=1):
                    return process
            except (URLError, TimeoutError):
                time.sleep(0.1)
        process.terminate()
        raise RuntimeError("Local fixture server did not become ready")


def config(path, strategy="bfs", behavior=False, validation=False, execute=True, feedback=None, llm_calls=0):
    return {
        "target_url": "http://127.0.0.1:8000/dynamic-panels",
        "output_dir": str(path),
        "exploration_strategy": strategy,
        "max_depth": 2,
        "seed": 42,
        "navigation_wait": "domcontentloaded",
        "behavior_analysis_qwen": behavior,
        "validation_planning_qwen": validation,
        "execute_validation": execute,
        "feedback_file": feedback,
        "budgets": {"max_expansions": 6, "max_states": 20, "max_findings": 3, "max_llm_calls": llm_calls, "max_validations": 1, "max_browser_actions": 120, "wall_clock_seconds": 1200}
    }


def summarize(report):
    findings = report.get("findings", [])
    crawl_path = report.get("artifacts", {}).get("crawl")
    crawl_data = json.loads((ROOT / crawl_path).read_text(encoding="utf-8")) if crawl_path and (ROOT / crawl_path).is_file() else {}
    return {
        "status": report.get("status"),
        "findings": len(findings),
        "observed_api_paths": sorted({(item.get("browser_observation", {}).get("api_method"), tuple(item.get("source_references", {}).get("interaction_path", []))) for item in findings}),
        "reproducible_action_associations": sum((item.get("deterministic_validation", {}).get("result") or {}).get("assessment") == "reproducible_action_associated" for item in findings),
        "analysis_classifications": {name: sum(item.get("behavior_analysis", {}).get("accepted_classification") == name for item in findings) for name in ["likely_benign", "potentially_fingerprinting_related", "insufficient_evidence"]},
        "validation_decisions": [item.get("validation_plan", {}).get("plan", {}).get("decision") for item in findings],
        "validation_sources": [item.get("validation_plan", {}).get("decision_source") for item in findings],
        "llm_usage": report.get("model_usage"),
        "global_usage": report.get("global_usage"),
        "exploration": report.get("exploration_summary"),
        "exploration_elapsed_seconds": crawl_data.get("summary", {}).get("elapsed_seconds"),
        "overall_wall_time_seconds": report.get("elapsed_seconds"),
        "errors": report.get("errors", []),
        "elapsed_seconds": report.get("elapsed_seconds")
    }


def reconstructed_elapsed(report_path, report):
    if isinstance(report.get("elapsed_seconds"), (int, float)):
        return report["elapsed_seconds"]
    crawl_reference = report.get("artifacts", {}).get("crawl")
    crawl_path = ROOT / crawl_reference if crawl_reference else None
    if not crawl_path or not crawl_path.is_file():
        return None
    crawl = json.loads(crawl_path.read_text(encoding="utf-8"))
    crawler_elapsed = crawl.get("summary", {}).get("elapsed_seconds")
    if not isinstance(crawler_elapsed, (int, float)):
        return None
    post_crawl = max(0.0, Path(report_path).stat().st_mtime - crawl_path.stat().st_mtime)
    return crawler_elapsed + post_crawl


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--resume")
    args = parser.parse_args()
    base = Path(args.resume).resolve() if args.resume else ROOT / "data/raw/orchestrator" / f"ablation_{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}"
    if args.resume:
        base.relative_to(ROOT)
        if not base.is_dir():
            raise SystemExit("Resume directory does not exist")
    else:
        base.mkdir(parents=True, exist_ok=False)
    server = ensure_fixture()
    reports = {}
    timings = {}
    scenarios = [
        ("A_deterministic", config(base / "A_deterministic")),
        ("B_ai_exploration", config(base / "B_ai_exploration", strategy="agent", llm_calls=6)),
        ("C_ai_analysis", config(base / "C_ai_analysis", behavior=True, llm_calls=3)),
        ("D_ai_validation_planning", config(base / "D_ai_validation_planning", validation=True, llm_calls=3))
    ]
    try:
        for name, settings in scenarios:
            saved_report = Path(settings["output_dir"]) / "pipeline_report.json"
            if args.resume and saved_report.is_file():
                reports[name] = json.loads(saved_report.read_text(encoding="utf-8"))
                timings[name] = reconstructed_elapsed(saved_report, reports[name])
            else:
                started = time.perf_counter()
                reports[name] = run_pipeline(settings)
                timings[name] = time.perf_counter() - started

        first = reports["A_deterministic"]
        first_evidence = json.loads((ROOT / first["artifacts"]["final_research_evidence"]).read_text(encoding="utf-8"))
        first_plans = json.loads((ROOT / first["artifacts"]["validation_plans"]).read_text(encoding="utf-8"))
        first_crawl = json.loads((ROOT / first["artifacts"]["crawl"]).read_text(encoding="utf-8"))
        feedback_path = base / "round1_feedback.json"
        if not feedback_path.exists():
            feedback_path = write_new(feedback_path, make_feedback(first_evidence, first_plans, first_crawl))
        common = {"execute": False, "llm_calls": 0}
        control_config = config(base / "E_feedback_control", **common)
        feedback_config = config(base / "E_feedback_enabled", strategy="evidence_feedback", feedback=str(feedback_path), **common)
        for name, settings in [("E_no_feedback", control_config), ("E_feedback", feedback_config)]:
            saved_report = Path(settings["output_dir"]) / "pipeline_report.json"
            if args.resume and saved_report.is_file():
                reports[name] = json.loads(saved_report.read_text(encoding="utf-8"))
                timings[name] = reconstructed_elapsed(saved_report, reports[name])
            else:
                started = time.perf_counter()
                reports[name] = run_pipeline(settings)
                timings[name] = time.perf_counter() - started

        control_crawl = json.loads((ROOT / reports["E_no_feedback"]["artifacts"]["crawl"]).read_text(encoding="utf-8"))
        feedback_crawl = json.loads((ROOT / reports["E_feedback"]["artifacts"]["crawl"]).read_text(encoding="utf-8"))
        control_paths = control_crawl.get("exploration_order", [])
        feedback_paths = feedback_crawl.get("exploration_order", [])
        order_changes = sum(left != right for left, right in zip(control_paths, feedback_paths)) + abs(len(control_paths) - len(feedback_paths))
        round1_observations = set()
        for observation in first_crawl.get("unique_api_observations", []):
            for event in observation.get("events", []):
                round1_observations.add((event.get("api"), tuple(observation.get("path", []))))
        feedback_observations = set()
        for observation in feedback_crawl.get("unique_api_observations", []):
            for event in observation.get("events", []):
                feedback_observations.add((event.get("api"), tuple(observation.get("path", []))))
        fresh_feedback_observations = sorted([{"api": api, "path": list(path)} for api, path in feedback_observations - round1_observations], key=lambda item: (item["api"] or "", item["path"]))
        output = {
            "ablation_version": "1.0",
            "dataset": "controlled local dynamic-panels fixture",
            "model": os.environ.get("PCRAWLER_LLM_MODEL"),
            "runs": {name: {"report": report.get("artifacts", {}).get("final_research_evidence"), "summary": summarize(report), "wall_time_seconds": timings[name], "wall_time_basis": "pipeline elapsed field" if report.get("elapsed_seconds") is not None else "crawler elapsed plus filesystem time through pipeline report; approximate"} for name, report in reports.items()},
            "feedback_comparison": {
                "feedback_source": str(feedback_path.relative_to(ROOT)),
                "signal_source": "completed deterministic validation assessment reproducible_action_associated from Round 1",
                "purpose_hypotheses_used": False,
                "equal_permitted_expansion_budget": reports["E_no_feedback"]["configuration"]["budgets"]["max_expansions"] == reports["E_feedback"]["configuration"]["budgets"]["max_expansions"],
                "equal_browser_action_budget": reports["E_no_feedback"]["configuration"]["budgets"]["max_browser_actions"] == reports["E_feedback"]["configuration"]["budgets"]["max_browser_actions"],
                "feedback_priorities_recorded": len(feedback_crawl.get("evidence_feedback_decisions", [])),
                "selection_order_positions_changed": order_changes,
                "round1_distinct_api_path_observations": len(round1_observations),
                "feedback_round_distinct_api_path_observations": len(feedback_observations),
                "new_distinct_api_path_observations_after_feedback": fresh_feedback_observations,
                "control_browser_actions": reports["E_no_feedback"]["global_usage"]["browser_actions"],
                "feedback_browser_actions": reports["E_feedback"]["global_usage"]["browser_actions"],
                "interpretation": "One controlled fixture comparison; no general feedback benefit is established."
            },
            "limitations": ["Small single-fixture exploratory ablation.", "Ablation runs are not independent website samples.", "Action association does not establish fingerprinting purpose.", "Qwen proposals are counted only when accepted by existing contracts and guards."]
        }
        if args.resume:
            output["artifact_reconciliation"] = [
                "A-D pipeline and model outputs are the original saved runs; no model calls were repeated during report reconstruction.",
                "The runner failed after the six pipeline runs while deriving a summary. Pipeline wall time is reconstructed approximately from each crawler's elapsed value and artifact modification times; per-crawler elapsed time and model request latency are retained directly.",
                "The validation-agent metadata fix separating an intentionally disabled model from a fallback was applied after these raw runs. Decision-source fields and zero-call counts are authoritative; raw model_call_budget_exhausted strings in A/B are stale metadata, not model failures."
            ]
        output_name = "ablation_summary.json"
        if args.resume:
            output_name = "ablation_summary_final.json"
            suffix = 2
            while (base / output_name).exists():
                output_name = f"ablation_summary_final_{suffix}.json"
                suffix += 1
        output_path = write_new(base / output_name, output)
        print(f"Ablation report: {output_path}")
        for name, report in reports.items():
            summary = summarize(report)
            print(f"{name}: findings={summary['findings']} associations={summary['reproducible_action_associations']} llm_calls={summary['global_usage']['llm_calls']} errors={len(summary['errors'])}")
        print(f"Feedback changed selection positions: {order_changes}")
        print(f"New distinct feedback observations: {len(fresh_feedback_observations)}")
    finally:
        if server is not None:
            server.terminate()
            server.wait(timeout=5)


if __name__ == "__main__":
    main()
