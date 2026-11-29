# Quick start

## Supported setup

The verified research environment is WSL2 Ubuntu with Python 3.14.4, a project virtual environment, Flask, Playwright, and Playwright Chromium. Other Linux versions may work but have not been validated in the Phase 30 smoke run. Deterministic use does not require Ollama.

## Install

From the project directory in WSL Ubuntu:

```bash
python3 -m venv .venv
./.venv/bin/python -m pip install --upgrade pip
./.venv/bin/python -m pip install -r requirements.txt
./.venv/bin/python -m playwright install chromium
```

The project uses a pinned minimal `requirements.txt`: Flask serves controlled fixtures and Playwright provides Chromium automation. The AI agents use Python's standard library for their local OpenAI-compatible HTTP client. There is no paid API dependency.

## Start the controlled fixture

In one terminal:

```bash
./.venv/bin/python fixtures/app.py
```

Keep this service bound to its existing loopback interface. Stop it with Ctrl-C after the experiment. Do not expose it on a public interface.

## Run deterministic exploration and analysis

In another terminal:

```bash
./.venv/bin/python scripts/run_pcrawler_pipeline.py \
  --target-url http://127.0.0.1:8000/dynamic-panels \
  --strategy bfs \
  --max-depth 2 \
  --max-expansions 10 \
  --max-states 20 \
  --max-findings 10
```

The output directory defaults to a unique timestamped path under `data/raw/`. This run uses the deterministic Behavior Analysis and Validation Planning defaults. It does not execute validation.

## Execute controlled validation explicitly

Only use the local fixture and a finding whose full source path is available. The pipeline's execution setting permits the existing loopback-only validator; it does not permit a model to issue browser commands.

```bash
./.venv/bin/python scripts/run_pcrawler_pipeline.py \
  --strategy bfs \
  --max-depth 2 \
  --max-expansions 10 \
  --max-validations 1 \
  --max-browser-actions 120 \
  --execute-validation
```

Validation may be skipped if no finding is eligible or the global budget cannot reserve the full three-condition experiment. The report records the outcome. Never reinterpret a skipped or incomplete run as a negative result.

## Generate the HTML report

Use the `pipeline_report.json` path printed by the CLI:

```bash
./.venv/bin/python scripts/generate_research_report.py \
  --input data/raw/<run-id>/pipeline_report.json \
  --output data/raw/<run-id>/report.html
```

The report generator refuses to overwrite an existing file, escapes dynamic content, removes URL query strings, and does not load external resources. Reviewed, tracked Phase 30 HTML examples are in `data/reports/phase30_20261128/`: completed controlled validation, Qwen fallback, incomplete exploration, and a clean-environment reproduction.

## Optional local Qwen

The deterministic path works without a model. For optional model-assisted exploration, analysis, or planning, use an already running local Ollama instance with `qwen2.5:3b`. Do not launch another server if Ollama is already available.

```bash
export PCRAWLER_LLM_BASE_URL=http://127.0.0.1:11434/v1
export PCRAWLER_LLM_MODEL=qwen2.5:3b
export PCRAWLER_LLM_TIMEOUT=60
```

Then explicitly enable a Qwen component, for example:

```bash
./.venv/bin/python scripts/run_pcrawler_pipeline.py \
  --strategy agent \
  --max-llm-calls 8 \
  --max-expansions 8
```

Qwen output is a proposal. Existing contracts and deterministic fallback behavior remain in force. Accepted decisions, rejected proposals, and fallback counts are reported separately. Do not put API keys or credentials in a command line or report.

## Outputs and shutdown

Pipeline artifacts are written into a new `data/raw/<run-id>/` directory. Evaluation artifacts remain under `data/raw/research_evaluation/`. Keep newly generated HTML in its run directory under `data/raw/`, which Git ignores. The reviewed HTML examples under `data/reports/phase30_20261128/` are tracked.

Stop the local fixture with Ctrl-C. Playwright contexts are closed by their owning crawler/validator processes when they exit normally or are interrupted. The CLI terminates only subprocesses it started; it does not stop Ollama or other services.
