# Local pCrawler web platform setup

These steps run the private research UI and existing pCrawler engine on loopback in WSL Ubuntu. Use separate terminals for the fixture, API, worker and Vite. The application does not support arbitrary target URLs.

## Prerequisites

- WSL Ubuntu with the project checkout and its existing `.venv`.
- Python dependencies in `requirements.txt` and the installed Playwright Chromium browser.
- Node.js 20.19+ or 22.12+ and npm; the verified environment used Node 24.19.0 and npm 11.17.0.
- No Ollama service is required for the deterministic workflow.

From the project root, install Python requirements if needed, initialize the platform database, and create the first administrator. The account command prompts for the password twice and never accepts it as a command-line argument.

```bash
./.venv/bin/python -m pip install -r requirements.txt
./.venv/bin/python scripts/manage_web_user.py init-db
./.venv/bin/python scripts/manage_web_user.py create-user --username researcher --role admin
```

The database and generated session secret are created beneath `data/web_platform/`. The secret file is permission-restricted on POSIX systems. Do not commit either file. An active administrator can add researcher accounts with the same trusted local command:

```bash
./.venv/bin/python scripts/manage_web_user.py create-user --username teammate --role researcher
```

There is no public registration or browser-based account creation.

## Start the controlled fixture

Terminal 1, from the project root:

```bash
./.venv/bin/python fixtures/app.py
```

The fixture listens on `http://127.0.0.1:8000`. The currently enabled web target is `/dynamic-panels`.

## Start the Flask API

Terminal 2, from the project root:

```bash
./.venv/bin/python -m web_backend.app
```

The API binds to `http://127.0.0.1:8765`. The default data directory is `data/web_platform/`. To use another repository-local path, set `PCRAWLER_PLATFORM_DATA_DIR` identically for account management, API and worker processes. Set `PCRAWLER_ALLOWED_ORIGINS` only to exact trusted frontend/API origins. Do not bind the development server to a public interface.

## Start the single browser worker

Terminal 3, from the project root:

```bash
./.venv/bin/python -m web_backend.worker
```

The worker claims a maximum of one job at a time. It must use the same `PCRAWLER_PLATFORM_DATA_DIR` as the API. It does not need the API session secret. Keep it on the trusted local host; it has browser-execution capability.

## Start the React frontend

Terminal 4:

```bash
cd web
npm ci
npm run dev
```

Open `http://127.0.0.1:5173/` and sign in with the account created above. Vite proxies `/api` to the loopback Flask API. Do not browse from a different origin unless that exact origin is configured on the server.

## Submit a controlled experiment

Choose **New experiment**, select the approved **Dynamic panels** fixture and **BFS**, then choose bounded state, expansion, finding and browser-action limits. Deterministic Behavior Analysis and Validation Planning are the defaults. Keep optional Qwen agents unchecked unless local Ollama is configured. Validation is disabled by default; selecting its checkbox explicitly requests the existing full-path, prefix-only and no-action protocol.

The worker writes each run under `data/web_platform/runs/<generated-job-id>/`. Pipeline JSON and the generated offline report remain private. Completed reports are available as authenticated downloads from the experiment details or Reports page. A failed or interrupted job stays visible with its actual status.

## Optional local Qwen

Configure the existing local endpoint variables only when Ollama is already running:

```text
PCRAWLER_LLM_BASE_URL=http://127.0.0.1:11434/v1
PCRAWLER_LLM_MODEL=qwen2.5:3b
PCRAWLER_LLM_TIMEOUT=...
```

Set them in the environment of both API and worker. The API offers AI controls only when the local endpoint and model are configured. Local model availability does not make a proposal accepted; existing contracts and safety guards remain authoritative. Do not put credentials in the repository or send data to paid APIs.

## Stop services

Press Ctrl-C in each terminal. Stop only the processes started for this session. The worker handles shutdown by stopping its owned pipeline, recording an interrupted status when work is incomplete and retaining partial artifacts. It does not terminate unrelated services.

## Development checks

From the project root:

```bash
./.venv/bin/python scripts/check_web_backend.py
./.venv/bin/python scripts/check_web_jobs.py
./.venv/bin/python scripts/check_web_auth.py
```

From `web/`:

```bash
npm run check:examples
npm run build
```

The historical-example check (`npm run check:examples`) compares the reviewed examples with their original records. It requires the corresponding local evidence under Git-ignored `data/raw/`, which a fresh clone does not contain. The frontend build and the backend, job, and authentication checks above do not require that historical evidence.

The local app is not a production hosting configuration. See [the web platform security review](web_platform_security_review.md) before changing its scope.
