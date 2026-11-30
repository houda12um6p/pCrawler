# Supplementary pCrawler evaluation

All added code is isolated here. The frozen source, prompts, safety guards, fixtures, labels, historical documents and figures remain unchanged. `preservation_snapshot.json` records all 187 supplied files. This workspace is an export without `.git`, so no current revision or tracked status can be established. Historical `data/raw/` was absent initially. The documented revision is explicitly unattested.

`protocol.json` is the registration template. Every session creates its own immutable protocol with source, prompt/request and benchmark hashes, environment, model configurations and planned jobs **before main experiments**. The script never downloads models or uses remote APIs. Exact tags must come from the local runtime; no stronger tag has been selected in the blocked local environment.

Run from the repository root using the available Python. The frozen installation instructions and `requirements.txt` remain authoritative. Python 3.13.9 / Flask 3.1.2 are available here; the documented historical interpreter and pinned package setup differ. No system software was installed. Matplotlib is already available. Browser execution requires the pinned Playwright package, its compatible Chromium and permission to bind/connect to loopback. A system Chrome installation alone is not substituted for Playwright Chromium.

```bash
python -B -m unittest discover -s experiments/additional_evaluation/checks -v
python -B experiments/additional_evaluation/run_all.py
```

The command prints the unique session directory under `data/raw/additional_evaluation/`. Browser preflight failures leave jobs pending, while affordable offline baselines still run. All six phases are registered even if models are unselected. Phase counts are A=90, B=16, C=14 (two deterministic plus twelve model repetitions), D=400, D_llm=18, E=36: **574 jobs**. Pending jobs are never counted as failed scientific trials.

```bash
python -B experiments/additional_evaluation/run_all.py --resume data/raw/additional_evaluation/<session>
python -B experiments/additional_evaluation/aggregate_results.py --session data/raw/additional_evaluation/<session>
```

Use `--phases A`, `--phases B`, `--phases C`, `--phases D`, `--phases D_llm`, or `--phases E` for phase-specific execution; this replaces redundant wrapper scripts. `--max-jobs` and `--seconds` stop at a resumable boundary. `--plan-only` registers work without execution. Failed, timed-out, incomplete or interrupted jobs need explicit `--retry-failed`; every retry gets a fresh attempt directory. Completed jobs are never rerun. Append-only event files preserve all transitions, commands, output, partial evidence and process resources. `run_manifest.csv` and `attempt_history.csv` are derived views. An advisory file lock prevents simultaneous execution of a session.

The fixture server is owned by this runner and includes the original Flask routes unchanged plus three supplementary constructed timing routes. The runner refuses an existing listener on port 8000. Stop an existing fixture yourself before browser execution. The browser safety policy remains exact-origin, GET/HEAD-only, popup/service-worker blocking and restricted original action resolution.

A and D call the original crawler through an observational adapter, counting click attempts and returned clicks and recording every expansion. No frontier, action, wait or scoring rule is changed. Homepage-only uses native `--max-depth 0`. B passes registered paths through the original `explore_path` and validator functions. It counts negative diagnostic replay separately from finding-triggered validation. No scenario label reaches runtime inputs. Replay windows retain the original asymmetries. B2 negative temporal windows are negative observations; positive temporal windows require conclusive original replay. Inconclusive/unsupported cases are unresolved, never true negatives.

The pure Agent 3 evaluator indirectly imports Playwright through two path helpers. When Playwright is absent, `offline_imports.py` supplies an **import-only guard whose browser entry point raises immediately**. It supplies no browser observations, agent decisions or model responses. The original planner, evaluator, contracts and request functions still run. This adapter and its hash are disclosed in each session protocol; it permits real offline deterministic planning evaluation without pretending to run a browser.

Before any held-out model comparison, inspect `/models` through your existing local OpenAI-compatible endpoint, exact installed tags, RAM, accelerator and model quantization. Keep `PCRAWLER_LLM_BASE_URL`, `PCRAWLER_LLM_MODEL`, optional key and timeout private. This suite records only variable names, model IDs and timeout; it never prints key values. Set `PCRAWLER_LLM_TIMEOUT=60` for the registered comparison. No `response_format` or output-token limit is added to the original requests.

Once exact compatible tags are known, create a **new model protocol**, for example using environment variables holding the discovered IDs:

```bash
python -B experiments/additional_evaluation/run_all.py \
  --models "$PCRAWLER_ORIGINAL_TAG,$PCRAWLER_STRONGER_TAG" \
  --model-rationale "Already installed larger instruction model selected by capability and resource fit before held-out runs" \
  --phases C,D_llm,E --seconds 5400
```

The original tag must be the discovered `qwen2.5:3b`. The larger tag is not guessed or downloaded. Both downstream agents first run their complete development splits (28 requests for two models). Parsing failures are preserved; at least one parseable response per downstream agent is required before that model's held-out evaluation. Full contract acceptance remains an experimental outcome, not a compatibility-selection score. Models are fixed on resume. If no appropriate larger model is installed, leave the model comparison blocked.

New derived output is created under `docs/additional_evaluation/<session>_<unique_UTC_id>/` on every aggregation. Existing outputs are never overwritten. Figures use measured rows only and have vector PDFs, PNG previews and captions. No main-experiment plot is generated for a blocked phase. Empty CSV metrics remain blank. Scientific summaries distinguish unavailable measurements from observed zeros. `numerical_results.json` and every table retain raw artifact links.

Run `audit_environment.py --session <session>` for actual server/browser launch diagnostics and all-route in-process Flask smoke checks; these are explicitly separate from scientific browser results. Run `resource_estimates.py --session <session>` once for exact planned work and qualified timeout envelopes. See `HPC_EXECUTION_PLAN.md` for the outstanding expensive workload. `run_model_comparison.py` reuses the frozen evaluators, safely captures genuine rejected proposals, and adds all-case coverage with undefined selective accuracy at zero predictions. No synthetic response enters scientific outputs.

Current software checks include exact scoring versus invocation counts, context distinction, attribution confusion/inconclusive handling, coverage, acceptance/fallback, caps, censored discovery times, repeated/missing outcomes, resume and same-chain pipeline success. A synthetic frontier test verifies the **software** depth-zero/depth-one control flow; it is not evidence that Chromium executed here. Browser experiments still require real smoke tests on an execution-capable host.
