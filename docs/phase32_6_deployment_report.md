# Phase 32.6 deployment result

## Implemented

- A multi-stage React production build served by non-root Nginx.
- A non-root Flask API served by one Gunicorn `gthread` worker.
- A separate non-root Playwright worker using the exact Playwright 1.65.2 browser image.
- A separate controlled fixture service, served by Gunicorn and bound to `127.0.0.1:8000` inside its namespace.
- A host-facing Nginx port bound to loopback by default, with a separate internal network between Nginx and API. The API has only internal networks and no published port.
- A worker sharing the fixture's `network_mode: none` namespace, preserving the existing approved loopback URL without adding a host route, bridge interface, or external target permission.
- Separate persistent SQLite metadata and run-artifact volumes. The API's artifact mount is read-only; the worker writes artifacts. Historical reviewed reports remain in the allowlisted application bundle.
- A separate HTTPS Compose overlay that selects only the TLS proxy, sets an exact configured origin, and enables Secure cookies. No domain or certificate is configured; HTTPS is not active by default.
- Build-context exclusions for virtual environments, frontend dependencies, local secrets, SQLite files, benchmarks, raw research output, and persistent platform data.
- Resource limits, read-only root filesystems, dropped Linux capabilities, `no-new-privileges`, and non-root execution for services.

## Runtime verification

`./.venv/bin/python scripts/check_container_deployment.py` built and started an isolated Compose project on this Docker host. The test used only `dynamic_panels`; it did not access an external research target. It created a temporary test account and isolated volume, then removed its containers and volumes after recording the sanitized result.

The completed test run observed:

- Status: `completed`; 4 states visited and 27 browser actions.
- One API event and one finding: `HTMLCanvasElement.prototype.toDataURL`.
- Behavior classification: `insufficient_evidence`.
- Full path: 5 completed trials, target event in 5/5.
- Prefix control: 5 completed trials, target event in 0/5.
- No-action control: 5 completed trials, target event in 0/5.
- Validator assessment: `reproducible_action_associated`.
- Report generated and retrieved while authenticated; report and findings endpoints returned 401 after logout.
- An experiment queued behind the active run was canceled before start.
- A worker interruption followed by worker restart was recorded as `interrupted`.
- An authenticated account session remained valid after restarting the API container.
- The worker namespace had only loopback and no routes; the fixture was reachable at `127.0.0.1:8000`.
- API and fixture/worker ports were unpublished; the web listener was bound to loopback. API network attachments were internal.
- HTTPS Compose configuration selected only the TLS service, bound to loopback, and enabled `PCRAWLER_COOKIE_SECURE=1`; no TLS certificate was used for a live HTTPS test.

The run summary is `data/raw/container_deployment/deployment_check_20261129T125409Z_0cbd40b7.json`. This is a newly generated container integration result and does not replace historical Phase 28–30 or Phase 29 benchmark artifacts.

## Interpretation

The container run reproduced an action-associated Canvas API observation under the existing deterministic control protocol. The result does not establish fingerprinting, tracking, transmission, or application purpose. The purpose classification correctly remained `insufficient_evidence`.

No Qwen component was enabled. The worker has no external network and does not connect to host Ollama; deterministic analysis and planning remain the deployment defaults.

## Limits before hosting

- No real hostname, certificate issuance, HTTPS session-cookie runtime test, private ingress, or firewall configuration was performed.
- Nginx needs a normal bridge to publish the loopback web port and can technically initiate egress. The browser worker has no egress. A private hosted deployment needs a separately enforced and verified proxy egress policy.
- Docker daemon administrators and the host kernel remain trusted; this is not a VM boundary or an OS-level sandbox proof.
- SQLite and a single worker are intended for the initial small research team, not multi-host scale or tenant isolation.
- Backup and restore commands are documented but were not exercised as part of this run.
- No public website or external scan was run. Phase 32.7's separately authorized mode remains out of scope.
