# Deferred host / UM6P Toubkal execution plan

No HPC login, scheduler, internet, GPU or installation rights are assumed. No job has been submitted. The local execution sandbox denies loopback sockets and has no Playwright. A CPU host with working loopback and provisioned Chromium can run A, B and deterministic D/E. Stronger-model inference needs a separately verified local serving process and measured memory fit.

Transfer this exported repository and existing supplementary session intact through your authorized channel. Do not transfer unrelated credentials or account/session directories. Verify `preservation_snapshot.json` and benchmark digests on the destination. Do not initialize a fake Git revision. Keep the export provenance explicit. Fresh-host environment values must not replace the initial session's environment; resume records a new preflight. A new session is required to select models.

Ask the cluster operator for the supported scheduler, CPU/RAM allocation, node-local scratch, local loopback/server policy, wall-time limits, GPU type and supported serving environment. Use an allocated compute node for browsers and inference. The supplied runner is scheduler-neutral; do not submit speculative Slurm/PBS directives. Obtain an authorized offline wheelhouse/browser cache if the node has no internet. Install the original pinned requirements only in a user-owned environment where permitted, and provision the matching Playwright Chromium through the approved cluster process. No `sudo` or system changes are needed by this code.

Run these commands on the execution host with its provisioned Python:

```bash
python -B -m unittest discover -s experiments/additional_evaluation/checks -v
python -B experiments/additional_evaluation/run_all.py --plan-only
```

Copy the printed session path into a task-specific variable. Inspect the raw environment/protocol and run small deterministic work **before** the full schedule:

```bash
export PCRAWLER_ADDITIONAL_SESSION=data/raw/additional_evaluation/<printed_session>
python -B experiments/additional_evaluation/audit_environment.py --session "$PCRAWLER_ADDITIONAL_SESSION"
python -B experiments/additional_evaluation/resource_estimates.py --session "$PCRAWLER_ADDITIONAL_SESSION"
python -B experiments/additional_evaluation/run_all.py --resume "$PCRAWLER_ADDITIONAL_SESSION" --phases A --max-jobs 3 --seconds 300
```

The first three registered A jobs are genuine depth-zero runs. Inspect their zero actual-click counters, browser version, failures and latency; next run a bounded A batch including A1/A2 before forecasting interaction work. Refine runtime using real attempt records, never Flask test-client timings. If Chromium or scope smoke fails, preserve outputs and repair the host environment without altering frozen source.

Then continue one phase at a time, reissuing the same command after each allocation; successful jobs are skipped:

```bash
python -B experiments/additional_evaluation/run_all.py --resume "$PCRAWLER_ADDITIONAL_SESSION" --phases A --seconds 5400
python -B experiments/additional_evaluation/run_all.py --resume "$PCRAWLER_ADDITIONAL_SESSION" --phases B --seconds 5400
python -B experiments/additional_evaluation/run_all.py --resume "$PCRAWLER_ADDITIONAL_SESSION" --phases C --seconds 5400
python -B experiments/additional_evaluation/run_all.py --resume "$PCRAWLER_ADDITIONAL_SESSION" --phases D --seconds 5400
python -B experiments/additional_evaluation/run_all.py --resume "$PCRAWLER_ADDITIONAL_SESSION" --phases E --seconds 5400
python -B experiments/additional_evaluation/aggregate_results.py --session "$PCRAWLER_ADDITIONAL_SESSION"
```

Without model tags, C runs only deterministic baselines and E only E0. All blocked model jobs remain pending. For a model-enabled session, use the README's new-session `--models` command **after** discovering installed tags and verifying model memory fit. Run C, D_llm and E serially so that endpoint contention does not confound latency. Use matched C/D/E deterministic arms from that new session. Never choose configurations using held-out labels. Maintain temperature 0.1 and 60-second request timeout. No remote API or download is authorized by this plan.

Exact registered workload with two models: A has 90 crawls; B 16 path observations plus 14 replay procedures / 210 conditions; C 240 held-out requests plus 28 development requests; D 400 independent capped deterministic crawls; D_llm 18 stronger-model crawls; E 36 pipelines with at most one procedure each. E can create additional fallback crawls. Action reservations and request maxima are generated from the plan. Memory is unknown until a genuine browser/model smoke can measure it; host RAM alone does not determine model fit. Record serving-model quantization/context, accelerator and actual resident memory before proceeding.

C's 240 requests alone have a 14,400-second envelope at 60 seconds each; that is a timeout ceiling, not an expected runtime. Historical document-reported browser runs were seconds to tens of seconds and model requests tens of seconds, but these are not measured latency on the destination. The complete workload can exceed two hours, so budget allocations in chunks and stop at resumable boundaries. No unmeasured per-phase runtime or model memory is represented as a result.

If an allocation ends during work, partial artifacts remain. After inspecting the attempt, use `--retry-failed` to create a new attempt. Stale `running` events require the same flag and retain the previous attempt. Do not erase or overwrite them. The runner serializes a session; independent sessions must use separate fixture ports/hosts, so this plan does not run sessions concurrently on the same node.

Final checks: aggregate into a fresh derived directory; verify `integrity.json`; preserve completed, failed and pending manifests; review actual counts, missing metrics, unsupported cases and captions. Pending and failed phases must be listed in the paper supplement. Five-to-seven-paper-figure selection waits for actual measurements; baseline-only figures do not substitute for the requested comparisons.
