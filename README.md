# pCrawler

pCrawler is an interaction-aware browser API observation and validation research system. It explores controlled web interfaces, records selected Canvas and WebGL API observations with interaction context, builds traceable evidence, and can replay eligible paths using a deterministic control protocol.

An API call is not proof of fingerprinting, tracking, or malicious intent. The system reports observations and reproducibility separately from behavior-purpose hypotheses.

## Research workflow

1. **Exploration:** Playwright explores safe UI actions using BFS, Random, Novelty, FP-Guided, optional local Qwen selection, or experimental evidence feedback.
2. **Evidence construction:** crawler observations become stable, privacy-conscious research findings.
3. **Behavior Analysis:** a deterministic abstaining baseline is the default; optional local Qwen annotations pass existing contract and sufficiency guards.
4. **Validation planning:** the deterministic planner is the default. Optional Qwen proposals cannot create browser commands or change authorization.
5. **Controlled validation:** only when explicitly enabled, the existing validator compares full-path, prefix-only, and no-action trials in isolated contexts.
6. **Reporting:** JSON evidence remains the machine-readable record; a local generator can produce a self-contained offline HTML report.

The agents have separate roles: Exploration chooses among discovered actions, Behavior Analysis annotates evidence conservatively, and Validation Planning requests an existing bounded protocol. Deterministic validation—not a model—executes browser replays.

## Safety and scope

The integrated pipeline defaults to a loopback fixture, BFS, deterministic analysis and planning, no Qwen calls, and no validation execution. The orchestrator accepts only loopback HTTP targets. The validator requires explicit authorization and enforces its exact-origin and GET/HEAD request restrictions, safe action resolution, popup blocking, and service-worker blocking. Browser routing is not an operating-system network sandbox; it does not prove containment of every browser-internal or system-level network channel.

Use controlled fixtures for experiments. Do not infer that missing observations mean a site is benign or has no fingerprinting behavior. Do not treat validation of an action association as evidence of purpose.

## Installation and quick start

See [the quick-start guide](docs/quickstart.md) for supported WSL Ubuntu setup and verified commands. The deterministic pipeline does not require Ollama.

The private local research workspace connects the React dashboard to a Flask API and a separate single-job worker. It supports approved fixture selection, bounded pipeline jobs, optional local Qwen proposals, explicit deterministic validation, live status, authenticated findings and report downloads. See the [web platform setup](docs/web_platform_local_setup.md), [architecture](docs/web_platform_architecture.md), and [security review](docs/web_platform_security_review.md). The current platform remains loopback-only and is not configured for public hosting.

The containerized profile builds a production UI and Gunicorn API, with the Playwright worker isolated to the controlled fixture's loopback network namespace. It publishes only the Nginx entry point on `127.0.0.1:8080` by default. See [containerized deployment](docs/containerized_deployment.md) and the [container security checklist](docs/container_security_checklist.md). HTTPS is prepared as an overlay but requires operator-provided certificates and an exact origin; it is not enabled by default.

```bash
./.venv/bin/python scripts/run_pcrawler_pipeline.py --help
./.venv/bin/python scripts/run_pcrawler_pipeline.py
```

The second command uses `http://127.0.0.1:8000/dynamic-panels`; start the local fixture first. It creates a unique run directory under `data/raw/` and does not execute validation unless `--execute-validation` is supplied.

For the web platform, initialize its private database and create an administrator with the trusted local command (the password is prompted securely):

```bash
./.venv/bin/python scripts/manage_web_user.py init-db
./.venv/bin/python scripts/manage_web_user.py create-user --username researcher --role admin
```

Then start the fixture (`./.venv/bin/python fixtures/app.py`), API (`./.venv/bin/python -m web_backend.app`), worker (`./.venv/bin/python -m web_backend.worker`) and frontend (`cd web && npm ci && npm run dev`) in separate terminals. Open `http://127.0.0.1:5173/`. The complete instructions are in [docs/web_platform_local_setup.md](docs/web_platform_local_setup.md).

## Evidence and reports

- Unified evidence schema: [research evidence schema](docs/research_evidence_schema.md)
- Architecture: [multi-agent architecture](docs/multi_agent_architecture.md)
- Evaluation protocol and results: [protocol](docs/research_evaluation_protocol.md), [scientific report](docs/scientific_evaluation_report.md)
- Security posture: [security review](docs/security_review.md)
- Reproduction steps: [reproducibility guide](docs/reproducibility.md)
- Pipeline outputs: `data/raw/<run-id>/`
- Evaluation outputs: `data/raw/research_evaluation/`

Generate an offline report from a completed pipeline report:

```bash
./.venv/bin/python scripts/generate_research_report.py \
  --input data/raw/<run-id>/pipeline_report.json \
  --output data/reports/<run-id>.html
```

Generated reports are self-contained and do not load external assets.

## Scientific results and limits

The Phase 29 benchmark included ten controlled fixture routes: three development and seven held-out. In a one-run-per-route held-out comparison, BFS found 10/14 specified targets, Random 11/14, Novelty 10/14, and FP-Guided 10/14. Qwen and BFS each found 1/5 targets in one matched-budget comparison, while Qwen took 49.64 seconds versus 7.02 seconds. Feedback reordered candidates without improving yield in its tested scenario. Behavior Analysis and Validation Planning accepted no Qwen decisions in the controlled orchestrator ablation. These small constructed results establish no general superiority or real-world detection accuracy.

Reproduce the documented benchmark with [the evaluation protocol](docs/research_evaluation_protocol.md). Ground truth is fixture-defined; it is not independent expert labeling and does not establish real-site purpose.

## Project contents

- `agents/`    exploration, analysis, validation planning, and orchestration.
- `instrumentation/`    selected Canvas and WebGL call monitoring.
- `fixtures/`    local controlled Flask pages and test behaviors.
- `scripts/`    crawling, evidence, validation, evaluation, report, and check tools.
- `docs/`    architecture, research methods, reports, security, and reproduction.
- `data/benchmarks/`    controlled benchmark manifests and separate evaluation labels.
- `web/`    authenticated research dashboard frontend.
- `web_backend/`    Flask API, account/session handling, SQLite queue, normalized research views, and worker.
- `data/web_platform/`    private account metadata, live pipeline output and generated reports; ignored by Git.

Raw evidence under `data/raw/` and browser session data are ignored by Git by default. Reviewed Phase 30 HTML examples are retained under `data/reports/phase30_20261128/`. Review every report before sharing; derived report sanitization does not make every raw artifact suitable for public release.
