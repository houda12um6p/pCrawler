import hashlib
import json
import shutil
import re
import os
import signal
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import urlparse


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from agents.behavior_analysis_baseline import build_output as build_baseline_analysis
from agents.behavior_analysis_agent import analyze_finding as analyze_with_qwen
from agents.exploration_agent import load_configuration
from agents.validation_agent import analyze as plan_validations
from scripts.build_research_evidence import build_evidence, read_json, source_reference


PIPELINE_VERSION = "1.0"
MAX_EXPLORATION_EXPANSIONS = 30
MAX_STATES = 50
MAX_FINDINGS = 20
MAX_LLM_CALLS = 30
MAX_VALIDATIONS = 10
MAX_BROWSER_ACTIONS = 500
MAX_WALL_SECONDS = 1800


def local_target(url):
    parsed = urlparse(url)
    if parsed.scheme != "http" or parsed.hostname not in {"127.0.0.1", "localhost", "::1"} or parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise ValueError("The orchestrator accepts only an HTTP loopback fixture target")


def write_new(path, value):
    path = Path(path).resolve()
    path.relative_to(ROOT)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as stream:
        stream.write(json.dumps(value, indent=2) + "\n")
    return path


def file_sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def safe_output_text(value):
    if not isinstance(value, str):
        return None
    value = re.sub(r"(?i)(password|cookie|token|authorization|api[_-]?key)\s*[:=]\s*[^\s,;]+", r"\1=[redacted]", value)
    value = re.sub(r"(?i)https?://[^\s]+", "[url]", value)
    return value[:500]


def stage(name, component, method):
    return {"name": name, "component": component, "method": method, "status": "pending", "continued": False, "error": None, "artifact": None}


def run_subprocess(command, timeout):
    process = subprocess.Popen(command, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, start_new_session=os.name == "posix")
    try:
        stdout, stderr = process.communicate(timeout=timeout)
    except KeyboardInterrupt:
        stop_owned_process(process)
        raise
    except subprocess.TimeoutExpired:
        stop_owned_process(process)
        stdout, stderr = process.communicate()
        raise subprocess.TimeoutExpired(command, timeout, output=stdout, stderr=stderr)
    return subprocess.CompletedProcess(command, process.returncode, stdout, stderr)


def stop_owned_process(process):
    if process.poll() is not None:
        return
    if os.name == "posix":
        try:
            os.killpg(process.pid, signal.SIGTERM)
        except ProcessLookupError:
            return
    else:
        process.terminate()
    try:
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        if os.name == "posix":
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
        else:
            process.kill()
        process.wait()


def load_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def elapsed_budget(started, budget):
    remaining = budget - (time.monotonic() - started)
    if remaining <= 0:
        raise TimeoutError("Global wall-clock budget exhausted")
    return remaining


def safe_agent_metadata(crawl):
    decisions = crawl.get("agent_decisions", [])
    latencies = [item.get("request_latency_seconds") for item in decisions if isinstance(item, dict) and isinstance(item.get("request_latency_seconds"), (int, float))]
    usages = [item.get("token_usage") for item in decisions if isinstance(item, dict) and isinstance(item.get("token_usage"), dict)]
    return {
        "model": crawl.get("agent_summary", {}).get("model"),
        "successful_calls": crawl.get("agent_summary", {}).get("successful_calls", 0),
        "failed_calls": crawl.get("agent_summary", {}).get("failed_calls", 0),
        "decisions": len(decisions),
        "mean_latency_seconds": sum(latencies) / len(latencies) if latencies else None,
        "prompt_tokens": sum(item.get("prompt_tokens", 0) for item in usages),
        "completion_tokens": sum(item.get("completion_tokens", 0) for item in usages)
    }


def analysis_report(evidence, use_qwen, call_budget, started, wall_budget):
    baseline = build_baseline_analysis(evidence)
    annotations = []
    calls = 0
    accepted = 0
    fallbacks = 0
    latencies = []
    prompt_tokens = 0
    completion_tokens = 0
    errors = {}
    configuration = None
    configuration_error = None
    if use_qwen and call_budget:
        try:
            configuration = load_configuration()
        except RuntimeError as error:
            configuration_error = str(error)
    for finding, baseline_item in zip(evidence.get("findings", []), baseline["annotations"]):
        if use_qwen and configuration is not None and calls < call_budget and time.monotonic() - started < wall_budget:
            calls += 1
            call_configuration = dict(configuration)
            call_configuration["timeout"] = min(call_configuration["timeout"], max(0.1, wall_budget - (time.monotonic() - started)))
            try:
                result = analyze_with_qwen(call_configuration, finding)
            except Exception as error:
                result = {
                    "proposed_classification": None,
                    "accepted_classification": baseline_item["analysis"]["classification"],
                    "annotation": baseline_item["analysis"],
                    "execution": {"fallback_used": True, "error_category": type(error).__name__, "latency_seconds": None, "token_usage": None}
                }
            execution = result["execution"]
            if isinstance(execution.get("latency_seconds"), (int, float)):
                latencies.append(execution["latency_seconds"])
            usage = execution.get("token_usage")
            if isinstance(usage, dict):
                prompt_tokens += usage.get("prompt_tokens", 0) if isinstance(usage.get("prompt_tokens"), int) else 0
                completion_tokens += usage.get("completion_tokens", 0) if isinstance(usage.get("completion_tokens"), int) else 0
            is_fallback = execution.get("fallback_used", True)
            accepted += int(not is_fallback)
            fallbacks += int(is_fallback)
            if execution.get("error_category"):
                category = execution["error_category"]
                errors[category] = errors.get(category, 0) + 1
            annotation = result.get("annotation", baseline_item["analysis"])
            annotations.append({
                "finding_id": finding.get("finding_id"),
                "producer": "qwen_behavior_analysis" if not is_fallback else "deterministic_baseline_fallback",
                "decision_type": "llm_accepted" if not is_fallback else "deterministic_fallback",
                "proposed_classification": result.get("proposed_classification"),
                "accepted_classification": result.get("accepted_classification"),
                "fallback_used": is_fallback,
                "execution": execution,
                "analysis": annotation
            })
        else:
            reason = "qwen_disabled" if not use_qwen else "model_configuration_unavailable" if configuration_error else "llm_budget_or_time_exhausted"
            fallbacks += int(use_qwen)
            annotations.append({
                "finding_id": finding.get("finding_id"),
                "producer": "deterministic_behavior_baseline",
                "decision_type": "deterministic",
                "proposed_classification": None,
                "accepted_classification": baseline_item["analysis"]["classification"],
                "fallback_used": False,
                "execution": {"fallback_used": bool(use_qwen), "error_category": reason if use_qwen else None},
                "analysis": baseline_item["analysis"]
            })
    return {
        "analysis_schema_version": baseline["analysis_schema_version"],
        "source_schema_version": evidence.get("schema_version"),
        "model": configuration.get("model") if configuration else None,
        "summary": {"findings": len(annotations), "llm_calls": calls, "accepted_llm_annotations": accepted, "fallback_annotations": fallbacks, "mean_latency_seconds": sum(latencies) / len(latencies) if latencies else None, "prompt_tokens": prompt_tokens, "completion_tokens": completion_tokens, "errors": errors, "configuration_error": configuration_error},
        "annotations": annotations
    }


def linked_findings(evidence, analyses, plans):
    annotations = {item["finding_id"]: item for item in analyses.get("annotations", []) if isinstance(item, dict)}
    planning = {item["finding_id"]: item for item in plans.get("plans", []) if isinstance(item, dict)}
    results = []
    for finding in evidence.get("findings", []):
        finding_id = finding.get("finding_id")
        plan = planning.get(finding_id)
        if plan is not None:
            plan = dict(plan)
            plan["decision_source"] = "qwen_contract_accepted" if plan.get("plan_origin") == "qwen" else "deterministic_fallback" if plan.get("model_execution", {}).get("attempted") else "deterministic_baseline"
        results.append({
            "finding_id": finding_id,
            "browser_observation": finding.get("browser_observation"),
            "observation_context": finding.get("observation_context"),
            "behavior_analysis_reference": f"analysis_annotations.json#{finding_id}",
            "behavior_analysis": annotations.get(finding_id),
            "validation_plan_reference": f"validation_plans.json#{finding_id}",
            "validation_plan": plan,
            "deterministic_validation": finding.get("deterministic_validation"),
            "uncertainty": finding.get("uncertainty"),
            "source_references": finding.get("source_references")
        })
    return results


def run_pipeline(config):
    config = dict(config)
    local_target(config["target_url"])
    limits = config.get("budgets", {})
    budget = {
        "max_expansions": min(int(limits.get("max_expansions", 12)), MAX_EXPLORATION_EXPANSIONS),
        "max_states": min(int(limits.get("max_states", 20)), MAX_STATES),
        "max_findings": min(int(limits.get("max_findings", 10)), MAX_FINDINGS),
        "max_llm_calls": min(int(limits.get("max_llm_calls", 0)), MAX_LLM_CALLS),
        "max_validations": min(int(limits.get("max_validations", 1)), MAX_VALIDATIONS),
        "max_browser_actions": min(int(limits.get("max_browser_actions", 120)), MAX_BROWSER_ACTIONS),
        "wall_clock_seconds": min(int(limits.get("wall_clock_seconds", 900)), MAX_WALL_SECONDS),
        "max_repetitions": 5
    }
    if any(value < 0 for key, value in budget.items() if key != "wall_clock_seconds") or budget["wall_clock_seconds"] < 1:
        raise ValueError("Pipeline budgets must be nonnegative and wall-clock budget must be positive")
    max_depth = int(config.get("max_depth", 2))
    if max_depth < 0 or max_depth > 10:
        raise ValueError("max_depth must be between 0 and 10")
    budget["max_expansions"] = min(budget["max_expansions"], max(1, budget["max_browser_actions"] // max(1, max_depth)))
    strategy = config.get("exploration_strategy", "bfs")
    if strategy not in {"bfs", "random", "novelty", "fp_guided", "agent", "evidence_feedback"}:
        raise ValueError("Unsupported exploration strategy")
    use_analysis_qwen = bool(config.get("behavior_analysis_qwen", False))
    use_validation_qwen = bool(config.get("validation_planning_qwen", False))
    execute_validation = bool(config.get("execute_validation", False))
    run_directory = Path(config["output_dir"]).resolve()
    run_directory.relative_to(ROOT)
    if run_directory.exists():
        raise FileExistsError(f"Output directory already exists: {run_directory}")
    run_directory.mkdir(parents=True)
    started = time.monotonic()
    source_hashes = {}
    stages = []
    errors = []
    artifacts = {}
    model = {
        "exploration": {"requested": strategy == "agent", "used": False, "accepted": 0, "fallbacks": 0, "calls": 0},
        "behavior_analysis": {"requested": use_analysis_qwen, "used": False, "accepted": 0, "fallbacks": 0, "calls": 0},
        "validation_planning": {"requested": use_validation_qwen, "used": False, "accepted": 0, "fallbacks": 0, "calls": 0}
    }
    pipeline_report_path = run_directory / "pipeline_report.json"
    crawl_path = run_directory / "crawl.json"
    evidence_path = run_directory / "research_evidence.json"
    analysis_path = run_directory / "analysis_annotations.json"
    plans_path = run_directory / "validation_plans.json"
    final_evidence_path = run_directory / "research_evidence_final.json"
    strategy_used = strategy
    llm_remaining = budget["max_llm_calls"]
    try:
        exploration = stage("exploration", "scripts/crawl_journey.py", "existing crawler CLI")
        stages.append(exploration)
        if strategy == "agent":
            if llm_remaining <= 0:
                strategy_used = "bfs"
                exploration["status"] = "fallback"
                exploration["error"] = "global_llm_budget_exhausted"
            else:
                try:
                    load_configuration()
                    strategy_used = "agent"
                except RuntimeError as error:
                    strategy_used = "bfs"
                    exploration["status"] = "fallback"
                    exploration["error"] = "model_configuration_unavailable"
                    exploration["error_detail"] = safe_output_text(str(error))
        expansion_limit = budget["max_expansions"]
        if strategy_used == "agent":
            expansion_limit = min(expansion_limit, llm_remaining)
        exploration_output = run_directory / "crawl_agent_attempt.json" if strategy_used == "agent" else crawl_path
        command = [sys.executable, str(ROOT / "scripts/crawl_journey.py"), "--url", config["target_url"], "--output", str(exploration_output), "--max-depth", str(max_depth), "--max-states", str(budget["max_states"]), "--max-expansions", str(expansion_limit), "--strategy", strategy_used, "--seed", str(int(config.get("seed", 42))), "--navigation-wait", config.get("navigation_wait", "domcontentloaded")]
        if strategy_used == "evidence_feedback":
            feedback_path = config.get("feedback_file")
            if not feedback_path or not Path(feedback_path).is_file():
                strategy_used = "bfs"
                command[command.index("evidence_feedback")] = "bfs"
                exploration["status"] = "fallback"
                exploration["error"] = "feedback_source_missing"
            else:
                command.extend(["--evidence-feedback", str(Path(feedback_path).resolve())])
        remaining = elapsed_budget(started, budget["wall_clock_seconds"])
        completed = run_subprocess(command, remaining)
        if completed.returncode != 0 or not exploration_output.is_file():
            raise RuntimeError(f"exploration_failed:{completed.returncode}")
        crawl = load_json(exploration_output)
        if strategy_used == "agent" and (crawl.get("agent_summary", {}).get("failed_calls", 0) or crawl.get("summary", {}).get("stop_reason") == "agent_error"):
            failed_calls = crawl.get("agent_summary", {}).get("failed_calls", 0)
            fallback_command = [sys.executable, str(ROOT / "scripts/crawl_journey.py"), "--url", config["target_url"], "--output", str(crawl_path), "--max-depth", str(max_depth), "--max-states", str(budget["max_states"]), "--max-expansions", str(budget["max_expansions"]), "--strategy", "bfs", "--seed", str(int(config.get("seed", 42))), "--navigation-wait", config.get("navigation_wait", "domcontentloaded")]
            completed = run_subprocess(fallback_command, elapsed_budget(started, budget["wall_clock_seconds"]))
            if completed.returncode != 0 or not crawl_path.is_file():
                raise RuntimeError(f"deterministic_exploration_fallback_failed:{completed.returncode}")
            crawl = load_json(crawl_path)
            exploration.update(status="fallback", error="qwen_exploration_failed", failed_model_calls=failed_calls, attempted_artifact=str(exploration_output.relative_to(ROOT)))
            strategy_used = "bfs_fallback"
            successful_attempt_calls = crawl.get("agent_summary", {}).get("successful_calls", 0)
            model["exploration"].update(used=False, accepted=0, fallbacks=successful_attempt_calls + failed_calls, calls=successful_attempt_calls + failed_calls, model=crawl.get("agent_summary", {}).get("model"))
            llm_remaining = max(0, llm_remaining - successful_attempt_calls - failed_calls)
        elif strategy_used == "agent":
            shutil.copyfile(exploration_output, crawl_path)
            crawl = load_json(crawl_path)
        source_hashes[str(crawl_path)] = file_sha256(crawl_path)
        artifacts["crawl"] = str(crawl_path.relative_to(ROOT))
        action_count = crawl.get("summary", {}).get("transitions_attempted", 0)
        exploration["status"] = "completed" if exploration["status"] == "pending" else exploration["status"]
        exploration["continued"] = True
        exploration["artifact"] = artifacts["crawl"]
        exploration["summary"] = {"states": crawl.get("summary", {}).get("states_discovered", 0), "expansions": crawl.get("summary", {}).get("expansions_attempted", 0), "browser_actions": action_count, "api_events": crawl.get("summary", {}).get("api_events_observed", 0)}
        if strategy_used == "agent":
            decisions = safe_agent_metadata(crawl)
            model["exploration"].update(used=True, accepted=decisions["successful_calls"], fallbacks=decisions["failed_calls"], calls=decisions["successful_calls"] + decisions["failed_calls"], model=decisions["model"], mean_latency_seconds=decisions["mean_latency_seconds"], prompt_tokens=decisions["prompt_tokens"], completion_tokens=decisions["completion_tokens"])
            llm_remaining = max(0, llm_remaining - model["exploration"]["calls"])
        if strategy_used == "evidence_feedback":
            exploration["feedback_decisions"] = crawl.get("evidence_feedback_decisions", [])
    except (subprocess.TimeoutExpired, OSError, ValueError, RuntimeError, json.JSONDecodeError) as error:
        exploration["status"] = "failed"
        exploration["continued"] = True
        exploration["error"] = safe_output_text(str(error))
        errors.append({"stage": "exploration", "category": type(error).__name__, "message": safe_output_text(str(error))})
        crawl = None

    evidence = None
    analysis = None
    plans = None
    validation_reports = []
    if crawl is not None:
        try:
            builder = stage("evidence_construction", "scripts/build_research_evidence.py", "existing evidence builder")
            stages.append(builder)
            evidence = build_evidence(crawl, source_reference(crawl_path), [])
            write_new(evidence_path, evidence)
            source_hashes[str(evidence_path)] = file_sha256(evidence_path)
            artifacts["research_evidence"] = str(evidence_path.relative_to(ROOT))
            builder.update(status="completed", continued=True, artifact=artifacts["research_evidence"], summary={"findings": len(evidence.get("findings", []))})

            analysis_stage = stage("behavior_analysis", "agents.behavior_analysis_baseline", "deterministic baseline")
            stages.append(analysis_stage)
            analysis_timeout = 15.0
            try:
                analysis_timeout = load_configuration()["timeout"]
            except RuntimeError:
                pass
            analysis_call_limit = min(llm_remaining, budget["max_findings"], max(0, int(elapsed_budget(started, budget["wall_clock_seconds"]) // analysis_timeout))) if use_analysis_qwen else 0
            analysis = analysis_report(evidence, use_analysis_qwen, analysis_call_limit, started, budget["wall_clock_seconds"])
            write_new(analysis_path, analysis)
            artifacts["analysis"] = str(analysis_path.relative_to(ROOT))
            analysis_stage.update(status="completed", continued=True, artifact=artifacts["analysis"], producer="qwen_with_guard_and_fallback" if use_analysis_qwen else "deterministic_baseline", summary=analysis["summary"])
            model["behavior_analysis"].update(used=analysis["summary"]["llm_calls"] > 0, accepted=analysis["summary"]["accepted_llm_annotations"], fallbacks=analysis["summary"]["fallback_annotations"] if use_analysis_qwen else 0, calls=analysis["summary"]["llm_calls"], model=analysis.get("model"), mean_latency_seconds=analysis["summary"].get("mean_latency_seconds"), prompt_tokens=analysis["summary"].get("prompt_tokens", 0), completion_tokens=analysis["summary"].get("completion_tokens", 0))
            llm_remaining = max(0, llm_remaining - model["behavior_analysis"]["calls"])

            plan_stage = stage("validation_planning", "agents.validation_agent", "existing validation planner with deterministic default")
            stages.append(plan_stage)
            depth_limit = max_depth
            remaining_actions = max(0, budget["max_browser_actions"] - action_count)
            worst_case_validation_actions = 5 * max(1, 2 * depth_limit - 1)
            action_bounded_validations = remaining_actions // worst_case_validation_actions if execute_validation else 0
            remaining_seconds = elapsed_budget(started, budget["wall_clock_seconds"])
            validation_limit = min(budget["max_validations"], action_bounded_validations, int(remaining_seconds // 300)) if execute_validation else 0
            validation_timeout = 15.0
            try:
                validation_timeout = load_configuration()["timeout"]
            except RuntimeError:
                pass
            validation_calls = min(llm_remaining, budget["max_findings"], int(remaining_seconds // validation_timeout)) if use_validation_qwen else 0
            planning_input = {**evidence, "findings": evidence.get("findings", [])[:budget["max_findings"]]}
            input_path = write_new(run_directory / "validation_input.json", planning_input)
            source_hashes[str(input_path)] = file_sha256(input_path)
            planner_args = SimpleNamespace(
                input=str(input_path), output=str(plans_path), analysis=str(analysis_path),
                max_findings=len(planning_input["findings"]), max_model_calls=validation_calls,
                max_validations=validation_limit, max_repetitions=5,
                execute=execute_validation, authorized_origin=None, confirm_authorization=False,
                allow_link_prefix=[], navigation_wait=config.get("navigation_wait", "domcontentloaded")
            )
            planner_config = None
            if validation_calls:
                try:
                    planner_config = load_configuration()
                except RuntimeError:
                    planner_config = None
            plans = plan_validations(planning_input, planner_config, planner_args, {}, file_sha256(input_path))
            write_new(plans_path, plans)
            artifacts["validation_plans"] = str(plans_path.relative_to(ROOT))
            for plan in plans.get("plans", []):
                execution = plan.get("deterministic_execution", {})
                validator_report_path = execution.get("validator_report")
                if validator_report_path and Path(validator_report_path).is_file():
                    try:
                        validator_report = load_json(validator_report_path)
                        if validator_report.get("target_api") == plan.get("plan", {}).get("target_api"):
                            validation_reports.append(validator_report_path)
                    except (OSError, json.JSONDecodeError):
                        pass
            actual_validation_calls = plans.get("summary", {}).get("model_calls_attempted", 0)
            plan_producer = "qwen_with_contract_guard_and_fallback" if actual_validation_calls else "deterministic_fallback" if plans.get("summary", {}).get("fallback_plans", 0) else "deterministic_baseline"
            plan_stage.update(status="completed", continued=True, artifact=artifacts["validation_plans"], producer=plan_producer, summary=plans.get("summary", {}), validation_action_budget={"remaining_before_validation": remaining_actions, "worst_case_actions_per_validation": worst_case_validation_actions, "reserved_validation_count": validation_limit})
            model["validation_planning"].update(used=plans.get("summary", {}).get("successful_model_plans", 0) > 0, accepted=plans.get("summary", {}).get("successful_model_plans", 0), fallbacks=plans.get("summary", {}).get("fallback_plans", 0) if validation_calls else 0, calls=plans.get("summary", {}).get("model_calls_attempted", 0), model=plans.get("model"), mean_latency_seconds=plans.get("summary", {}).get("mean_model_latency_seconds"), token_usage=plans.get("summary", {}).get("token_usage"))
            llm_remaining = max(0, llm_remaining - model["validation_planning"]["calls"])

            final_stage = stage("final_evidence_linking", "scripts/build_research_evidence.py", "existing evidence builder with validator report references")
            stages.append(final_stage)
            validation_values = [{"reference": source_reference(path), "report": read_json(path)} for path in validation_reports]
            final_evidence = build_evidence(crawl, source_reference(crawl_path), validation_values)
            write_new(final_evidence_path, final_evidence)
            artifacts["final_research_evidence"] = str(final_evidence_path.relative_to(ROOT))
            final_stage.update(status="completed", continued=True, artifact=artifacts["final_research_evidence"])
        except (OSError, ValueError, RuntimeError, TypeError, json.JSONDecodeError, subprocess.TimeoutExpired) as error:
            failed_stage = stages[-1] if stages else None
            if failed_stage:
                failed_stage.update(status="failed", continued=True, error=safe_output_text(str(error)))
            errors.append({"stage": failed_stage["name"] if failed_stage else "pipeline", "category": type(error).__name__, "message": safe_output_text(str(error))})
    else:
        for name in ["evidence_construction", "behavior_analysis", "validation_planning", "final_evidence_linking"]:
            item = stage(name, "not_run", "upstream exploration unavailable")
            item.update(status="skipped", continued=True, error="exploration_unavailable")
            stages.append(item)

    final_findings = []
    final_evidence = None
    if final_evidence_path.is_file():
        final_evidence = load_json(final_evidence_path)
        final_findings = linked_findings(final_evidence, analysis or {"annotations": []}, plans or {"plans": []})
    browser_actions = action_count if crawl is not None else 0
    validation_repetitions = 0
    validation_condition_trials = 0
    validation_action_count = 0
    validation_procedures_started = 0
    for item in (plans or {}).get("plans", []):
        execution = item.get("deterministic_execution", {})
        if item.get("plan", {}).get("decision") != "run_standard_validation" or execution.get("status") in {"not_requested", "not_scheduled", "rejected"}:
            continue
        validation_procedures_started += 1
        report_path = execution.get("validator_report")
        if not report_path or not Path(report_path).is_file():
            continue
        try:
            validator_report = load_json(report_path)
        except (OSError, json.JSONDecodeError):
            continue
        trials = validator_report.get("trials", [])
        validation_repetitions += len(trials)
        validation_condition_trials += len(trials) * 3
        for trial in trials:
            for condition_name in ["full_path", "prefix_control"]:
                condition = trial.get(condition_name, {}) if isinstance(trial, dict) else {}
                validation_action_count += len(condition.get("action_trace", [])) if isinstance(condition, dict) else 0
    report = {
        "pipeline_version": PIPELINE_VERSION,
        "run_id": run_directory.name,
        "status": "completed" if final_evidence is not None else "partial_failure",
        "configuration": {"target_url": safe_output_text(config["target_url"]), "exploration_strategy": strategy, "strategy_used": strategy_used, "max_depth": max_depth, "budgets": budget, "optional_agents": {"behavior_analysis_qwen": use_analysis_qwen, "validation_planning_qwen": use_validation_qwen}, "validation_execution_enabled": execute_validation},
        "artifacts": artifacts,
        "source_hashes": source_hashes,
        "elapsed_seconds": time.monotonic() - started,
        "stages": stages,
        "exploration_summary": stages[0].get("summary") if stages else None,
        "findings": final_findings,
        "model_usage": model,
        "global_usage": {"browser_actions": browser_actions + validation_action_count, "exploration_actions": browser_actions, "validation_action_clicks": validation_action_count, "validation_repetitions": validation_repetitions, "validation_condition_trials": validation_condition_trials, "llm_calls": sum(value["calls"] for value in model.values()), "llm_call_budget": budget["max_llm_calls"], "remaining_llm_calls": llm_remaining, "validation_count": validation_procedures_started, "validation_budget": budget["max_validations"], "source_evidence_unchanged": all(file_sha256(path) == digest for path, digest in source_hashes.items())},
        "errors": errors,
        "limitations": ["Browser observations do not establish purpose.", "Validation action association does not establish fingerprinting intent.", "Optional AI decisions are proposals and guarded fallbacks remain deterministic decisions."]
    }
    write_new(pipeline_report_path, report)
    return report


def make_feedback(evidence, plans, crawl):
    explored = crawl.get("exploration_order", [])
    validated = []
    plan_lookup = {item.get("finding_id"): item for item in plans.get("plans", []) if isinstance(item, dict)}
    for finding in evidence.get("findings", []):
        item = plan_lookup.get(finding.get("finding_id"), {})
        execution = item.get("deterministic_execution", {}) if isinstance(item, dict) else {}
        if execution.get("status") == "completed" and execution.get("assessment") == "reproducible_action_associated":
            validated.append({"finding_id": finding.get("finding_id"), "interaction_path": finding.get("interaction_path"), "validation_status": "completed", "assessment": "reproducible_action_associated"})
    return {"feedback_schema_version": "1.0", "previously_explored_paths": explored, "validated_associations": validated}
