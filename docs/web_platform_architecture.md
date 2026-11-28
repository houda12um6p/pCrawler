# pCrawler web platform architecture

## Components

- **React and Vite frontend:** presents the researcher workspace, login, experiment form, job status, findings and authenticated report links. The frontend calls same-origin `/api/v1` endpoints. It does not contain a browser-launch interface or raw research files.
- **Flask API:** `web_backend/app.py` exposes versioned, normalized research and job APIs. Local development binds to `127.0.0.1:8765`; Vite proxies requests from `127.0.0.1:5173`.
- **SQLite metadata:** `web_backend/storage.py` stores user accounts, hashed server-side sessions, login throttles, job configuration/status and a worker lease. Source crawl evidence remains in per-job files rather than being duplicated into the database.
- **Single worker:** `web_backend/worker.py` claims one queued job atomically and invokes the existing `scripts/run_pcrawler_pipeline.py` with a fixed executable, trusted script path and validated argument list. It does not use a shell.
- **Existing crawler and validator:** the pipeline retains its safe action resolution, loopback target restriction, network routing policy and full-path/prefix-only/no-action validation protocol.

## Evidence flow

An authenticated researcher submits a fixture identifier and bounded settings. Flask maps the identifier through the server-maintained fixture table; the request cannot supply a URL, output directory, environment, executable or browser command. The job queue stores normalized settings and a generated job ID. The worker creates a private run directory and starts the existing CLI. The CLI creates its normal pipeline evidence. The backend reads only selected fields for its API representation and uses the existing offline report renderer for a downloadable report.

Historical reviewed examples use IDs prefixed with `history-`; submitted jobs use IDs prefixed with `job-`. Finding IDs for live runs are namespaced by job so they cannot collide with the historical sample. The historical sample and live jobs have separate overview metrics. Missing measurements remain absent or show as not recorded.

The supported initial target list contains the controlled `dynamic_panels` fixture at `http://127.0.0.1:8000/dynamic-panels`. The existing pipeline enforces loopback HTTP targets. The web form never accepts an arbitrary origin. Adding a fixture requires a source-controlled server-side mapping and an explicit review of its route and validation support.

## Authentication and permissions

There is no public registration. User records have `admin` or `researcher` roles. A trusted local CLI creates accounts. Passwords are hashed with Werkzeug scrypt. The server stores only hashes of random session identifiers; sessions expire after eight hours and are invalidated on logout. Session identifiers are in HttpOnly, SameSite Strict cookies. Production HTTPS requires `PCRAWLER_COOKIE_SECURE=1`.

All research, fixture, job and report endpoints require a session. Researchers share read access to the initial workspace and may cancel only their own jobs. Administrators may cancel any job. Both roles can submit bounded research jobs. Role checks are performed by Flask. Mutating requests require an exact configured Origin and a CSRF token. There is no tenant isolation.

## Job lifecycle and budgets

`queued → starting → running → completed | failed | canceled | interrupted`

The queue allows at most four queued jobs and one active browser job. SQLite `BEGIN IMMEDIATE` transactions serialize job claims; an in-memory lock is not used for cross-process coordination. The worker heartbeat lease prevents a second worker from claiming work concurrently. On restart, stale active jobs become `interrupted`; the worker does not silently rerun them.

Each submission is bounded by server-side maxima: 20 states, 12 expansions, 10 findings, 120 browser actions, eight local model calls and 600 seconds. The initial form defaults to BFS, deterministic analysis/planning and no validation. Validation is opt-in and calls only the existing validator. Optional AI modes are separately enabled and preserve accepted/rejected/fallback provenance.

Queued cancellation prevents execution. Active cancellation signals only the worker-owned pipeline process. The worker requests graceful interruption first, then escalates only within that process group if needed. The worker does not terminate Ollama or unrelated browsers/services. Partial output is retained, and incomplete work is not labeled complete.

## Artifact access

The API serves an explicit allowlist of reviewed historical report files and reports generated in a job's fixed private run directory. Report IDs are opaque mappings, not filenames. Canonical path checks reject traversal and symlink escapes. Downloads are authenticated attachments with an inert content type and restrictive policy. Raw data directories and browser profiles are never registered as static assets.

The default data root is `data/web_platform/`. `PCRAWLER_PLATFORM_DATA_DIR` may select another directory inside this repository because the existing CLI requires project-relative output references. The root and run directories are private on POSIX systems. A deployment should mount private persistent storage at a project-relative path or deliberately adapt the CLI/output contract in a separately reviewed change.

## Local versus hosted boundary

The backend's built-in Flask server is for loopback development only. The worker is a separate process but currently shares the host and Python environment. Playwright routing and loopback checks are application controls, not a complete OS or container network sandbox. Phase 32.6 must add private service networking, HTTPS, production WSGI serving, container/process isolation, persistent storage policy, backups and deployment-specific security tests before any network exposure.
