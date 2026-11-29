# pCrawler local demonstration

## Objectives and prerequisites

Use the local dashboard and the standalone CLI to observe the same browser API on the controlled Dynamic panels fixture, execute the deterministic replay protocol, and inspect an offline HTML report. Each route produces a separate demonstration run. The CLI requires only the fixture and the Python environment.

Use WSL Ubuntu with Bash and run the commands from the repository root unless a step changes directories. The verified environment used Python 3.14.4, Flask 3.1.3, Playwright 1.65.2 and Playwright Chromium. The repository pins Python packages and documents this tested interpreter. It declares no project-wide minimum Python version. Use Python 3.14.4 to reproduce the verified setup. Compatibility with other Python versions remains unverified.

The dashboard used Node.js 24.21.0 and npm 11.19.0. The lockfile's Vite requirement allows Node 20.19+ on the 20.x line or Node 22.12+. Ensure the selected compatible Node and npm are on `PATH` in each WSL terminal that runs frontend commands. Check with `node --version` and `npm --version`. Keep the frontend and backend in the same WSL environment. The fixture, API and frontend require loopback ports 8000, 8765 and 5173, respectively.

## Environment and dependency setup

Use the existing `.venv` and installed browser when available. For a fresh checkout, ensure that `python3.14 --version` reports Python 3.14.4, then create the environment with that interpreter, install the pinned packages and provision Chromium. If the executable has a different name, invoke the verified Python 3.14.4 binary explicitly. Prepare the dashboard dependencies from the checked-in lockfile.

```bash
# Fresh Python environment only, from the repository root
python3.14 -m venv .venv
./.venv/bin/python -m pip install -r requirements.txt
./.venv/bin/python -m playwright install chromium

# Dashboard frontend only, with the selected Node and npm on PATH
(cd web && npm ci)
```

Python dependencies are listed in [requirements.txt](../requirements.txt). The [dashboard setup guide](web_platform_local_setup.md) documents the loopback defaults and optional local model configuration. The demonstrated configuration requires zero model calls.

## Dashboard setup and secure operation

Initialize the local database once and create an administrator if an account has yet to be provisioned. Substitute a local account name of your choice. The CLI prompts for a password of at least 14 characters and its confirmation.

```bash
./.venv/bin/python -B scripts/manage_web_user.py init-db
./.venv/bin/python -B scripts/manage_web_user.py create-user --username demo-admin --role admin
```

The default data directory is `data/web_platform/`. It holds the SQLite database, session-secret file and generated artifacts and is Git-ignored. Use the same default directory for initialization, the API and the worker. Keep passwords, session secrets, account data and run artifacts private. Use the authenticated dashboard from `http://127.0.0.1:5173/` and keep all services on loopback.

Start the following in four separate WSL Bash terminals. Begin each at the repository root.

| Terminal | Command | Readiness |
| --- | --- | --- |
| Fixture | `./.venv/bin/python -B fixtures/app.py` | The fixture responds on port 8000. |
| API | `./.venv/bin/python -B -m web_backend.app` | The API responds on port 8765. |
| Worker | `./.venv/bin/python -B -m web_backend.worker` | After sign-in, **New experiment** indicates that the worker is available. The idle worker can be silent. |
| Frontend | `cd web`, then `npm run dev -- --port 5173 --strictPort` | Vite prints the loopback URL on port 5173. Its proxy forwards `/api` to port 8765. |

From another shell, check fixture readiness and API availability through the frontend proxy:

```bash
curl -fsS -o /dev/null http://127.0.0.1:8000/dynamic-panels
curl -fsS http://127.0.0.1:5173/api/v1/health
```

Sign in, open **New experiment**, choose **Dynamic panels** and **BFS**, and use the configuration below. Leave all optional model modes disabled. Explicitly enable deterministic validation before submitting. Follow the job to its terminal status. Open the finding and inspect the API observation, behavior annotation and replay outcome separately. The account menu provides **Sign out**.

The **Local Qwen is not configured** message applies to optional model modes. Deterministic execution remains available with those modes disabled and a zero model-call budget.

## Deterministic configuration

| Parameter | Verified setting |
| --- | --- |
| Target and strategy | `http://127.0.0.1:8000/dynamic-panels`, breadth-first search (BFS) |
| Seed and maximum depth | 42 and 2 |
| Maximum states, expansions and findings | 20, 6 and 1 |
| Maximum browser actions and model calls | 27 and 0 |
| Validation | Explicitly enabled, at most 1 procedure, 5 repetitions |
| Wall-clock limit | 600 seconds |

The dashboard worker supplies seed 42, depth 2 and the wall-clock limit. Enabling validation adds one replay slot. The pipeline sets the five-repetition limit internally. The settings are caps. The actual work is reported below. [Job configuration](../web_backend/jobs.py) · [Pipeline orchestration](../agents/orchestrator.py)

## Standalone CLI execution

Use two WSL Bash terminals at the repository root. Start only the fixture in terminal 1:

```bash
./.venv/bin/python -B fixtures/app.py
```

In terminal 2, verify readiness and proceed after the check succeeds. Choose a new output directory under the ignored demonstration tree. The pipeline creates the run directory and requires a fresh path.

```bash
curl -fsS -o /dev/null http://127.0.0.1:8000/dynamic-panels
out="data/web_platform/cli_demonstrations/dynamic_panels_$(date -u +%Y%m%dT%H%M%SZ)"
./.venv/bin/python -B scripts/run_pcrawler_pipeline.py \
  --target-url http://127.0.0.1:8000/dynamic-panels --output-dir "$out" \
  --strategy bfs --seed 42 --max-depth 2 --max-states 20 --max-expansions 6 \
  --max-findings 1 --max-browser-actions 27 --max-llm-calls 0 \
  --max-validations 1 --wall-clock-seconds 600 --execute-validation
```

Check the printed status and retain the output path. Inspect `pipeline_report.json` for completion, stage errors and resource usage. Once that file is present, generate the offline report at a new path:

```bash
./.venv/bin/python -B scripts/generate_research_report.py \
  --input "$out/pipeline_report.json" --output "$out/report.html"
```

The CLI and report arguments are documented in the [quickstart](quickstart.md) and defined in the [pipeline CLI](../scripts/run_pcrawler_pipeline.py) and [HTML generator](../scripts/generate_research_report.py).

## Generated artifacts and report access

Dashboard outputs are written below `data/web_platform/runs/`. Use the experiment details or **Reports** to download available HTML while authenticated. The standalone CLI writes below `data/web_platform/cli_demonstrations/` with the command above. Open the generated `report.html` locally. Saved dashboard and CLI demonstration artifacts are local and Git-ignored. The tracked repository does not distribute these run artifacts. Collaborators can generate their own with the documented commands.

Both run directories contain a crawl record, initial and final research evidence, behavior annotations, validation input and plan, the per-finding validator report, and the pipeline summary. The final evidence links the recorded observation to replay. Use the pipeline summary for total resources and the validator report for condition outcomes and replay clicks. Keep generated artifacts separate from the historical evaluation and review local references before sharing any report.

## Verified results and resource accounting

One saved dashboard run and one saved standalone CLI run completed under the configuration above. The table uses the pipeline's `elapsed_seconds` field in both cases.

| Measure | Dashboard | Standalone CLI |
| --- | ---: | ---: |
| Pipeline status | Completed | Completed |
| Pipeline elapsed time (s) | `34.846823066996876` | `33.87685181898996` |
| States / expansions | 4 / 6 | 4 / 6 |
| Attempted exploration actions | 8 | 8 |
| Validation replay clicks | 15 | 15 |
| Total browser actions | 23 | 23 |
| API observations / distinct findings | 1 / 1 | 1 / 1 |
| Model calls / validation procedures | 0 / 1 | 0 / 1 |
| Completed / requested repetitions | 5 / 5 | 5 / 5 |
| Completed / incomplete conditions | 15 / 0 | 15 / 0 |
| Target positives, full path | 5/5 | 5/5 |
| Target positives, prefix-only | 0/5 | 0/5 |
| Target positives, no action | 0/5 | 0/5 |

Both runs observed `HTMLCanvasElement.prototype.toDataURL` after `tab:Specifications` then `details:Technical Information`, attributed to the final action in the same fixture document. Both validators recorded `reproducible_action_associated`. Both deterministic behavior annotations remained `insufficient_evidence`. The CLI and its report generator returned exit code 0.

Each repetition uses a full-path case, a prefix-only control and a no-action control. The five full-path cases account for 10 clicks and the five prefix-only cases for 5 clicks. The no-action cases contribute zero clicks and still count as completed conditions. Thus, 8 attempted exploration actions plus 15 replay clicks account for 23 of the 27 allowed browser actions. Both runs stayed within their configured caps.

## Troubleshooting and shutdown

| Symptom | Check |
| --- | --- |
| Fixture URL fails | Confirm that the fixture terminal is listening on port 8000 and repeat the readiness check. A port conflict should be resolved by identifying its owner. Stop only processes you own. |
| npm reports `ENOENT` for `package.json` | From the repository root, change into `web/` before running `npm ci` or `npm run dev`. Check Node and npm versions in that shell. |
| Dashboard fails to load or sign in | Use the exact frontend URL above, verify the API health endpoint through Vite, and confirm that the account and API use the same local data directory. Keep development cookies and origin settings consistent with local HTTP. |
| Job submission is unavailable or stays queued | Confirm the worker is running and uses the same local database as the API. A second worker can be refused while the lease is held. |
| Browser executable is missing | Check the Python environment and whether its Playwright Chromium installation is available. Use the preparation command above if needed and check the browser's system libraries. |
| CLI rejects the output path | Choose a new project-relative path under the ignored demonstration directory. The pipeline and report generator preserve existing outputs. |
| Validation is skipped or incomplete | Check the execution opt-in, eligibility, source path, and remaining action and time budgets. Inspect the saved stage and condition records before interpreting the result. |
| No HTML download appears | Check the job's status and report availability. A pipeline summary can exist even when an HTML artifact is unavailable. |

Wait for a terminal job status and sign out. For the dashboard, stop Vite, worker, API and fixture with **Ctrl+C** in their own terminals, in that order. For the CLI, wait for execution and report generation to end, then press **Ctrl+C** in the fixture terminal. Keep interrupted outputs for diagnosis. Verify that listeners on the demonstration ports have closed.

## Scientific and security limitations

- Controlled replay supports an action association on the selected fixture. The observed API and replay result do not establish fingerprinting intent, public-web detection accuracy or general AI superiority.
- The timings come from one run per interface. They describe these demonstrations and support no interface speed or efficiency ranking.
- **Target origin** may display **Not recorded** because the pipeline summary redacts the configured URL. The observation evidence retains the fixture context. The behavior annotation can also retain an analysis-stage missing-validation-context note after later replay completes. Read the final evidence and validator record for the later result.
- Loopback binding, authentication, scoped browser actions and request routing provide application-level safeguards. Full operating-system network containment remains unverified. Keep the fixture, API and frontend local.
