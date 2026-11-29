# Container deployment security checklist

## Verified by the local Compose profile

- [x] Only the Nginx web port is published, and the default binding is `127.0.0.1`.
- [x] API, worker, and fixture ports are not published to the host; the sole published Nginx port defaults to loopback.
- [x] The API and worker accept only server-defined fixture IDs and bounded strategy/resource values; requests cannot supply URLs, commands, filesystem paths, or network permissions.
- [x] The fixture listens on loopback in a network-isolated container. The worker shares that network namespace to preserve the approved loopback URL; the worker has no other network interface or default route.
- [x] API and worker share the metadata database; API artifacts are read-only while worker artifacts are writable. The API has only internal network attachments.
- [x] Session secret is mounted only into the API/account-management service and is excluded from image contexts.
- [x] Production API uses Gunicorn; production UI uses compiled static assets and Nginx.
- [x] Services run as non-root, drop Linux capabilities, use `no-new-privileges`, read-only root filesystems where configured, and have CPU, memory, PID and temporary-storage limits.
- [x] Authentication, CSRF, exact-origin checks, role/owner checks, login throttling, and authenticated report retrieval remain enforced by Flask.
- [x] Compose worker concurrency remains one; job queue, browser actions, model calls, findings and wall time remain capped by `web_backend/jobs.py`.
- [x] Container images and Python dependencies use explicit version pins; the frontend uses `npm ci` with the lock file.

The runtime integration check passed on 2026-11-29 with `./.venv/bin/python scripts/check_container_deployment.py`. It inspected the worker namespace and service network attachments, then executed a real controlled fixture run. The sanitized summary is `data/raw/container_deployment/deployment_check_20261129T125409Z_0cbd40b7.json`.

## Residual risks and deployment blockers

- This profile is for localhost-only controlled research, not an Internet-facing deployment.
- The Nginx container has a normal bridge for host port publication and can technically initiate egress. The worker has no egress; any later hosted deployment must apply and verify host firewall or network policy for the proxy.
- Docker daemon/root users and the host kernel remain trusted. No container security profile provides a proven VM boundary here.
- Docker resource caps only apply as configured by the installed Engine and its cgroup environment.
- A compromised Nginx container can reach the API through their shared internal network. It cannot reach the worker or fixture namespace.
- API and worker both write the SQLite metadata volume by design; a compromised worker can alter job/account metadata. The worker does not receive the password-hashing/session secret file, but it shares session records and job state.
- The Playwright worker has no external network and therefore cannot use the host's Ollama endpoint. AI options should be unavailable in this container profile.
- Browser and OS-level side channels, kernel vulnerabilities, resource exhaustion within configured caps, and malicious Docker images remain out of scope.
- The historical raw research directory is excluded from build contexts and is not served. Review any raw artifacts separately before publication.
- HTTPS is only prepared as a Compose overlay; certificates, domain, private ingress, firewall rules, security monitoring, update policy, and backup operations must be reviewed before hosting.
- SQLite is appropriate for this single-worker private deployment only; it is not a multi-host job queue or tenant-isolation mechanism.
