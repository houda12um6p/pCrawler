# Web platform security review

## Scope and threat model

This review covers the local/private React and Flask research application, its SQLite metadata store and the single browser worker. It considers unauthenticated callers, authenticated researchers, malicious or malformed form/API input, untrusted page labels and model-generated proposals, accidental artifact exposure, job races and process failures. The application is intended for a small trusted research team on a controlled host. It is not approved for unrestricted public access.

Protected assets include account password hashes, session identifiers, private job metadata, crawl and validation evidence, browser-derived values, generated reports, local browser processes and the host's unrelated services. The fixture site and all text observed from it are untrusted data. The Flask API, its operator configuration, the local worker and the existing pCrawler CLI are trusted components within this design.

## Verified controls

### Authentication and authorization

- No public registration endpoint exists. `scripts/manage_web_user.py` creates accounts through a trusted local terminal and prompts for passwords without placing them in command arguments.
- Passwords use Werkzeug's scrypt password-hashing implementation. The database does not store plaintext passwords.
- Session identifiers are generated with the standard library's cryptographic random source. Only a SHA-256 hash of each session identifier is stored server-side. Sessions expire after eight hours and logout deletes the server record.
- The session cookie is HttpOnly, SameSite Strict and scoped to `/api/v1`; HTTPS deployments can enable the Secure flag with `PCRAWLER_COOKIE_SECURE=1`. Local HTTP development leaves Secure disabled.
- All research, fixture, report and job endpoints require authentication. Researchers share access to the current team workspace and can cancel only their own jobs; administrators can cancel any job. Role checks are server-side. This is a shared workspace, not tenant isolation.
- Login failures use generic messages, a dummy password hash for unknown users and a bounded per-username/address failure window.

### Request integrity and configuration

- State-changing requests require a configured exact Origin and a server-validated CSRF token. Login uses a short-lived pre-auth double-submit token; authenticated writes use an HMAC token derived from the server-side session secret.
- Request JSON is size-limited and checked against a strict key and type allowlist. A fixture ID maps to a source-controlled loopback URL. User input cannot set an arbitrary origin, output path, executable, environment variable, browser action, command-line argument or model prompt.
- The only initial fixture is `dynamic_panels`. Strategies and resource settings are bounded again in Flask and the worker. The worker builds an argv list and calls `Popen` without `shell=True`.
- There is one worker lease, one active browser job, at most four queued jobs, and limits on states, expansions, findings, browser actions, LLM calls and wall-clock duration.

### Browser execution and process handling

- The browser API is never invoked directly in a request handler. Authenticated requests create metadata-only jobs; only the trusted worker starts the existing CLI.
- The existing orchestrator and validator retain loopback and exact-origin restrictions, safe action resolution and GET/HEAD-only routing. Validation remains an explicit request and uses the established full-path, prefix-only and no-action controls.
- The worker starts an isolated process group for its pipeline. Cancellation signals only that job's process; graceful interruption is attempted before group escalation. It does not search for or terminate unrelated Chromium, Ollama or fixture processes.
- Stale jobs are marked interrupted and partial evidence is preserved. They are not automatically rerun.

### Evidence and report access

- The frontend serves no raw research directory. Reviewed example data and reports are held server-side rather than in Vite's public assets.
- Historical reports use a fixed allowlist. Live reports must exist at the fixed path under the job's generated run directory. Report IDs are mapped to those paths; client filenames are never used as filesystem paths. Canonical path and symlink checks reject traversal and escapes.
- Reports are authenticated attachments with an inert content type, `nosniff`, restrictive response policy and no external resource loading. The existing report renderer escapes untrusted values.
- The normalized API omits cookies, browser profiles, full page source, raw crawler JSON, process logs, arbitrary paths and session secrets. User-controlled text is rendered by React as text.
- The platform data directory is ignored by Git and created with restrictive POSIX permissions. Historical raw files should still be reviewed individually before publication.

## Residual risks and unverified assumptions

- **No OS-level sandbox:** Playwright request routing and application-level origin checks are not comprehensive network isolation. DNS, WebSockets, browser-internal traffic, other browser protocols and host-level networking have not been proven contained. The worker and browser run with the local user's privileges.
- **No container boundary:** the API, worker, fixture and browser are local processes. They share the host and Python environment. Process groups improve scoped cancellation but do not provide a security boundary against a compromised browser or kernel.
- **Development server only:** `python -m web_backend.app` starts Flask's development server on loopback. It is not a production WSGI configuration. Vite's development server is also for local use.
- **Persistent app secret:** the generated `.session_secret` is local and permission-restricted. Backups and host access controls are an operator responsibility. Rotating it invalidates CSRF tokens but existing sessions should also be invalidated by clearing the sessions table.
- **Shared-team permissions:** all authenticated researchers can read shared research artifacts. There is no per-project or per-tenant isolation, external identity provider, MFA or account recovery workflow.
- **Abuse controls:** login throttling is per username/address bucket. This is a lightweight private-workspace defense, not a distributed denial-of-service control.
- **Artifact content:** attachments are downloaded, not rendered inside the application. Users should still treat any downloaded report or raw pipeline output as research data and inspect it before redistribution.
- **Availability:** a local fixture may be unavailable and jobs may fail; an API heartbeat does not prove the fixture is healthy. Time limits and queue bounds reduce but do not eliminate resource exhaustion.

## Before any hosted deployment

Do not expose the current Flask or Vite development servers to a network. Phase 32.6 must establish a reverse-proxy-only private service topology, HTTPS and Secure cookies, production WSGI serving, secret management, firewall policy, worker/container isolation, resource quotas, persistent storage and backup permissions, audit logging, dependency/update review, deployment-specific CSRF/origin settings and external security testing. Any remote target capability would require a separate authorization design and is outside this platform's current scope.
