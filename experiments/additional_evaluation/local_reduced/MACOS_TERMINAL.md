# Reduced local evaluation on the MacBook Air M3

This is a separate protocol. It does not replace `../protocol.json`, the original 574-job manifest, the earlier supplementary measurements or the frozen pCrawler files. No HPC is needed or used. The current tool sandbox still denies loopback sockets and lacks Playwright/Ollama, so run the following in **normal macOS Terminal**. No new browser/model measurements are claimed until those commands run successfully.

The pre-registered schedule has **137 jobs**: A=21, B=16, C=4 benchmark cohorts, D=72 deterministic crawls, D_llm=18 Qwen 7B crawls and E=6 pipelines. C makes 80 held-out requests plus four first-development-case smoke requests. B retains all 16 scenarios and five repetitions of every control for 14 eligible paths (210 condition trials). E compares deterministic E0, fully enabled 7B E2 and selective hybrid E3 on dynamic-panels and research-store. D uses research-store and feedback-benchmark, caps 4/8/16 and seeds 42/43/44.

All commands below start from the actual workspace path. Keep the laptop connected to power, close other model servers and memory-heavy applications, and run one experimental phase at a time. The 7B default is about 4.7 GB of quantized weights, not a claim that total resident memory is 4.7 GB. The runner records actual serving allocations and host memory/swap before held-out work, keeps only one model resident on the dedicated server, and pauses rather than change models/guards if memory headroom is insufficient.

## 1. Install dependencies once — setup Terminal

Homebrew already exists on this Mac. These commands create a separate environment without changing the frozen requirements file or an existing `.venv`.

```bash
cd "/Users/mac/Downloads/pCrawler (1)"
eval "$(/opt/homebrew/bin/brew shellenv)"
brew install python@3.13 ollama

if [ ! -d .venv-additional-m3 ]; then
  "$(brew --prefix python@3.13)/bin/python3.13" -m venv .venv-additional-m3
fi
source .venv-additional-m3/bin/activate
python -m pip --isolated install --index-url https://pypi.org/simple \
  -r experiments/additional_evaluation/local_reduced/requirements-m3.txt
python -m playwright install chromium
python -m pip check
python -B experiments/additional_evaluation/local_reduced/test_local.py -v
```

The local requirements include unchanged Flask 3.1.3 / Playwright 1.65.2 plus Matplotlib 3.10.6, NumPy 2.3.5 and psutil 7.0.0. Python 3.13 is recorded as a portability deviation from the documented historical Python 3.14.4. The pinned Playwright release exists for macOS ARM64; do not silently substitute a different version if your network or package index fails. Do not install frontend/backend dependencies: neither application is needed here.

## 2. Run a dedicated local Ollama server — Terminal 1

Quit any other Ollama instance holding models in memory. This server uses port **11435**, avoiding an accidental connection to an already configured service on 11434. Keep this command running.

```bash
eval "$(/opt/homebrew/bin/brew shellenv)"
OLLAMA_HOST=127.0.0.1:11435 \
OLLAMA_MAX_LOADED_MODELS=1 \
OLLAMA_NUM_PARALLEL=1 \
OLLAMA_CONTEXT_LENGTH=4096 \
OLLAMA_KEEP_ALIVE=5m \
OLLAMA_NO_CLOUD=1 \
ollama serve
```

## 3. Download the two selected models sequentially — setup Terminal

These are explicitly user-requested models, approximately 6.6 GB of weights combined. Check disk space first. The runner never downloads models itself or uses a paid API.

```bash
df -h .
export OLLAMA_HOST=127.0.0.1:11435
ollama pull qwen2.5:3b
ollama pull qwen2.5:7b
ollama list
curl -fsS http://127.0.0.1:11435/api/version
curl -fsS http://127.0.0.1:11435/v1/models
```

Both tags are the official default Q4_K_M models. Exact installed digests and model metadata are saved before inference; a changed manifest on resume is rejected. Downloads do not by themselves demonstrate memory fit. Do not run both models interactively alongside the experiment. The runner loads, checks and unloads each model in sequence; all 3B C requests precede 7B C requests.

## 4. Start the fixture server — Terminal 2

Use this wrapper rather than a second copy of `fixtures/app.py`: it serves every original route unchanged, the three already registered supplementary timing routes, and an identity endpoint. Stop any fixture process you previously started on port 8000 before this command.

```bash
cd "/Users/mac/Downloads/pCrawler (1)"
source .venv-additional-m3/bin/activate
python -B experiments/additional_evaluation/local_reduced/fixture_server.py
```

Check it from the setup Terminal:

```bash
curl -fsS http://127.0.0.1:8000/__additional_reduced_health
curl -fsS -o /dev/null http://127.0.0.1:8000/dynamic-panels
```

The runtime still uses the original exact-origin restrictions, GET/HEAD-only routing, safe actions, popup blocking and blocked service workers. The identity endpoint does not alter those controls or supply labels to agents.

## 5. Select the separate session — Terminal 3

Use the **already created reduced session** from the assistant's final response. Set `PCRAWLER_LOCAL_SESSION` to its printed project-relative directory. Do not select or resume the original 574-job session with this runner.

```bash
cd "/Users/mac/Downloads/pCrawler (1)"
source .venv-additional-m3/bin/activate
export PCRAWLER_LLM_BASE_URL=http://127.0.0.1:11435/v1
export PCRAWLER_LLM_MODEL=qwen2.5:3b
export PCRAWLER_LLM_TIMEOUT=60
unset PCRAWLER_ALLOW_REMOTE_LLM
unset PCRAWLER_LLM_API_KEY
```

To register a **new independent reduced session**, use this command instead of the existing-session variable assignment. Run it once and retain its output:

```bash
export PCRAWLER_LOCAL_SESSION="$(python -B experiments/additional_evaluation/local_reduced/run_local.py init)"
printf '%s\n' "$PCRAWLER_LOCAL_SESSION"
```

The protocol fixes intended tags now; installed model digests and the actual measurement environment are sealed at the first eligible measurement, not invented from the sandbox registration environment. All subsequent resumed measurements must use the same registered interpreter/packages and Chromium build. Do not upgrade dependencies or repull model tags partway through this session.

## 6. Run the priority experiments independently — Terminal 3

First run A and B while inference is idle. Then C; its requests are serial and its completed cases persist independently. These commands use the session variable above.

```bash
python -B experiments/additional_evaluation/local_reduced/run_local.py run \
  --session "$PCRAWLER_LOCAL_SESSION" --phase A --seconds 600

python -B experiments/additional_evaluation/local_reduced/run_local.py run \
  --session "$PCRAWLER_LOCAL_SESSION" --phase B --seconds 900

python -B experiments/additional_evaluation/local_reduced/run_local.py run \
  --session "$PCRAWLER_LOCAL_SESSION" --phase C --seconds 1800

python -B experiments/additional_evaluation/local_reduced/run_local.py status \
  --session "$PCRAWLER_LOCAL_SESSION"
```

C can take longer than one 30-minute invocation. Reissue its identical command until all four C cohorts have completed or its **cumulative** registered 5400-second process budget is reached. Read the status and preserved logs rather than assuming exit code zero means the phase has completed. A missing dependency, failed smoke or exhausted budget leaves jobs pending and writes the reason. A subprocess return code 75 means a case-boundary pause. Completed cases and genuine responses are reused; they are never re-requested merely because the cohort was interrupted.

Approximate planning envelopes, **not measured predictions**: A 3–10 min; B 4–15 min; C 25–90 min including compatibility/load work. The 84 primary C requests have an 84-minute request-timeout envelope at 60 seconds each, before small orchestration overhead. Actual smoke and process timings are saved; no model speed or memory requirement is fabricated. The registered A/B/C process budgets total 115 minutes. Setup, downloads and idle time are separate.

## 7. Optional D and E, using the remaining local budget

Run deterministic D first, then its 7B arm, then E. Each optional phase has a cumulative 900-second process budget. If that budget expires, preserve the pending remainder; do not repeatedly raise limits only for unsuccessful configurations. Optional crawl order interleaves the two preselected routes and budgets prospectively.

```bash
python -B experiments/additional_evaluation/local_reduced/run_local.py run \
  --session "$PCRAWLER_LOCAL_SESSION" --phase D --seconds 900

python -B experiments/additional_evaluation/local_reduced/run_local.py run \
  --session "$PCRAWLER_LOCAL_SESSION" --phase D_llm --seconds 900

python -B experiments/additional_evaluation/local_reduced/run_local.py run \
  --session "$PCRAWLER_LOCAL_SESSION" --phase E --seconds 900
```

E keeps the same frozen per-route caps across its three configurations and uses the unchanged orchestrator's shared model-call allocation. Missing/partial optional runs remain visible. One repetition does not estimate a general end-to-end success rate. No strict-success claim follows from fallback or merely producing a pipeline report.

## 8. Resume after Ctrl+C, sleep or reopening Terminal

Reopen Terminal 3, activate the same environment, repeat the five environment-variable commands and set `PCRAWLER_LOCAL_SESSION` to the **same saved directory**. Restart Terminals 1 and 2 only if their servers stopped. Then repeat the interrupted phase's ordinary `run` command. Interrupted/time-limited attempts receive a new attempt directory; completed cohorts/cases are skipped and their digests checked. Budgets retain already spent time.

If a whole job **failed** because of a diagnosed setup problem, preserve it and use `--retry-failed` after correcting that problem. Do not use retries to choose more favorable scientific responses. Recorded inference-case timeouts and rejected proposals are already legitimate evaluated outcomes and remain cached.

```bash
python -B experiments/additional_evaluation/local_reduced/run_local.py run \
  --session "$PCRAWLER_LOCAL_SESSION" --phase C --seconds 1800 --retry-failed
```

If memory checks pause 7B, close other applications and resume the same settings. Do not change context, timeout, model, labels or guards mid-session to improve results. A necessary configuration change requires a separately registered protocol and must be reported as a deviation.

## 9. Generate figures and the scientific report

This command scores existing raw evidence and always creates a **new** derived directory. It never reruns experiments or overwrites an earlier report.

```bash
python -B experiments/additional_evaluation/local_reduced/aggregate_local.py \
  --session "$PCRAWLER_LOCAL_SESSION"
```

Open `additional_evaluation_report.md` in the printed `docs/additional_evaluation/…/` directory. It includes measured results only, raw links, figures/captions, pending/failure counts and reduced-sample limitations. PDFs and PNG previews appear only for completed measurements. Read `model_resource_usage.csv`, the raw `model_loads/` records, `costs/`, `case_cache/`, event manifests and `execution_summaries/` for resource and resume accounting. `discovery_auc_4_16.csv` is the reduced primary AUC; the parent's [4,8] AUC remains explicitly secondary.

Stop the fixture and Ollama commands with Ctrl+C in their own terminals when finished. The runner unloads its current model at invocation end. No commit, push, API charge, cloud model or HPC operation is performed.

## Verified upstream references

- [Pinned Playwright macOS release](https://pypi.org/project/playwright/1.65.2/) and [Chromium installation](https://playwright.dev/python/docs/intro).
- [Homebrew Ollama installation](https://formulae.brew.sh/formula/ollama).
- [Ollama local server settings, context and residency](https://docs.ollama.com/faq).
- [Local OpenAI-compatible endpoint](https://docs.ollama.com/api/openai-compatibility).
- [Qwen 3B tag](https://ollama.com/library/qwen2.5:3b) and [Qwen 7B tag](https://ollama.com/library/qwen2.5:7b), including current weight sizes and Q4_K_M metadata. Actual installed digests, rather than these mutable pages, identify measured models.
