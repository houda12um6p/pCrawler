# Containerized local deployment

This profile runs the existing pCrawler pipeline behind an authenticated React and Flask application. It is a private, loopback-only deployment for controlled fixtures. It does not enable arbitrary URLs or public crawling.

## Topology

```text
Researcher browser
        |
        | 127.0.0.1:8080 only
        v
  Nginx static UI + reverse proxy
        |                         \\
        | host-facing bridge       \\ Compose internal frontend network
        | (only published port)     \\
                                    v
  Gunicorn API -------- private metadata volume (SQLite)
        |
        | reads reviewed run artifacts (read-only mount)
        v
  private artifact volume <--------- Playwright worker
                                        |
                                        | shared network namespace, loopback only
                                        v
                                  Flask fixture :8000
```

The API, UI proxy and fixture have separate containers. Nginx binds a host-facing bridge port only to `127.0.0.1`; it also joins a separate internal network shared with the API. The API has no non-internal network. The worker uses the fixture service's network namespace; the fixture itself uses `network_mode: none`. Thus the existing CLI URL `http://127.0.0.1:8000/dynamic-panels` still resolves to the controlled fixture, while the worker has no `eth0`, default route, host-gateway mapping, or external network. Compose documents `network_mode: none` and `network_mode: service:<name>` as supported network modes ([Docker Compose networking](https://docs.docker.com/compose/how-tos/networking/)). The Nginx container has a normal bridge for host port publication, so host firewalling remains part of any later deployment review; it is not used for browser execution.

The API and worker share the SQLite metadata volume because both update queue, lease, session, and account records. The worker has read/write access to the artifacts volume. The API mounts the artifacts volume read-only and has write access only to metadata. Neither volume is copied into the image. The host-held session secret is mounted only into the API and one-off account-management container; it is not mounted into the browser worker.

The Playwright worker image is pinned to the exact Playwright release used by `requirements.txt`. Playwright requires the package and browser binaries to match ([Playwright Docker guidance](https://playwright.dev/python/docs/docker)). Images use pinned version tags and manifest digests. The frontend is built with `npm ci` and served by Nginx; Flask's development server and Vite's development server are not used in this profile.

## Local setup

Requirements: Docker Engine with Docker Compose, WSL2 Ubuntu, and enough disk space for the version-matched Chromium image. The optional HTTPS overlay uses Compose's `!override` merge tag; check the installed Compose parser with the configuration command below before using that profile. The first worker image download is large. No host Python virtual environment, Ollama, Node installation, or fixture process is needed at runtime.

From the repository root:

```bash
cp .env.example .env
install -d -m 700 "$HOME/.config/pcrawler"
if [ ! -e "$HOME/.config/pcrawler/platform_session_secret" ]; then umask 077; openssl rand -hex 48 > "$HOME/.config/pcrawler/platform_session_secret"; fi
chmod 444 "$HOME/.config/pcrawler/platform_session_secret"
docker compose config --quiet
docker compose build
docker compose up -d
docker compose ps
curl --fail http://127.0.0.1:8080/api/v1/health
```

Set `PCRAWLER_SESSION_SECRET_FILE` in `.env` to the WSL Linux path shown above. The file is mounted read-only and is readable by the non-root API process. Its parent directory remains mode `0700`, so other local accounts cannot traverse to the file. Keep secrets under the WSL Linux filesystem, not `/mnt/c`: DrvFS may not preserve the Unix permissions used here. Do not copy the secret contents into `.env`, the repository, or an image.

Create the first administrator interactively. The account command prompts for and confirms the password rather than taking it as an argument:

```bash
docker compose run --rm --no-deps api python scripts/manage_web_user.py create-user --username researcher --role admin
```

Open `http://127.0.0.1:8080/`. The default port can be changed in `.env`; keep `PCRAWLER_WEB_BIND=127.0.0.1` and set `PCRAWLER_ALLOWED_ORIGINS` to the exact resulting origin. The application has no public registration. Create later researcher accounts with the same trusted command and `--role researcher`.

Choose **New experiment**, select **Dynamic panels** and **BFS**, keep the bounded defaults, and explicitly check validation only when the deterministic full-path, prefix-only and no-action protocol is requested. The server accepts only its fixture IDs and bounded settings; it does not accept target URLs, shell arguments or output paths.

## Operations

Inspect service logs and health:

```bash
docker compose logs --tail=100 web api worker fixture
docker compose ps
```

Stop services without deleting evidence:

```bash
docker compose stop
```

Start them again with the stored accounts and artifacts:

```bash
docker compose start
```

Rebuild after a source update:

```bash
docker compose build --pull
docker compose up -d --force-recreate
```

`docker compose down` removes containers and networks but keeps named volumes. Do not add `--volumes` unless permanently deleting the platform database and run artifacts.

## Backup and restore

Stop the API and worker first so SQLite and run artifacts are quiescent. Preserve the host secret separately. Backups contain private accounts, session hashes, research evidence, and reports; store them encrypted with restrictive access.

```bash
backup_dir="$HOME/.local/share/pcrawler-backups"
install -d -m 700 "$backup_dir"
docker compose stop web api worker
docker run --rm --network none --user 0:0 -v pcrawler_platform_data:/source:ro -v "$backup_dir:/backup" pcrawler-api python -c "import tarfile; tarfile.open('/backup/pcrawler-artifacts.tar.gz', 'w:gz').add('/source', arcname='.')"
docker run --rm --network none --user 0:0 -v pcrawler_platform_metadata:/source:ro -v "$backup_dir:/backup" pcrawler-api python -c "import tarfile; tarfile.open('/backup/pcrawler-metadata.tar.gz', 'w:gz').add('/source', arcname='.')"
cp "$HOME/.config/pcrawler/platform_session_secret" "$backup_dir/platform_session_secret"
chmod 600 "$backup_dir/platform_session_secret"
docker compose start
```

Restore only into volumes after stopping the platform. Review the archive before extracting; use a trusted backup made by this procedure.

```bash
backup_dir="$HOME/.local/share/pcrawler-backups"
docker compose stop web api worker
docker run --rm --network none --user 0:0 -v pcrawler_platform_data:/destination -v "$backup_dir:/backup:ro" pcrawler-api python -c "import tarfile; tarfile.open('/backup/pcrawler-artifacts.tar.gz').extractall('/destination', filter='data')"
docker run --rm --network none --user 0:0 -v pcrawler_platform_metadata:/destination -v "$backup_dir:/backup:ro" pcrawler-api python -c "import tarfile; tarfile.open('/backup/pcrawler-metadata.tar.gz').extractall('/destination', filter='data')"
cp "$backup_dir/platform_session_secret" "$HOME/.config/pcrawler/platform_session_secret"
chmod 444 "$HOME/.config/pcrawler/platform_session_secret"
docker compose start
```

If the Compose project name is changed, volume names use that prefix; check `docker volume ls` and substitute the actual names. If the session secret is rotated, stop the platform, replace the secret, and delete rows from the `sessions` table in the metadata database before restarting so all prior sessions are invalidated. Preserve the database and artifact backups together.

## HTTPS preparation

`compose.https.yaml` is a separate Nginx TLS overlay. It requires real certificate and private-key files, an exact `PCRAWLER_HTTPS_ORIGIN`, and an intentional port configuration. It sets `PCRAWLER_COOKIE_SECURE=1`. It has not been configured with a domain or issued certificate in this repository and HTTPS is not operational by default.

For a local certificate test, place a test certificate and key under a protected directory such as `$HOME/.config/pcrawler/tls/`, set `PCRAWLER_TLS_CERT_FILE`, `PCRAWLER_TLS_KEY_FILE`, and `PCRAWLER_HTTPS_ORIGIN` in `.env`, set `PCRAWLER_WEB_PORT=443`, and ensure the cert and key can be read by the Nginx UID through their read-only mounts. Keep the parent directory mode `0700` and mounted files mode `0444`. Then run:

```bash
docker compose -f compose.yaml -f compose.https.yaml --profile https config --quiet
docker compose -f compose.yaml -f compose.https.yaml --profile https up -d --build
```

The HTTPS overlay disables the local HTTP proxy profile. Keep the bind address at `127.0.0.1` unless a later, separately reviewed private deployment configures firewalling, private access, hostname, trusted certificates, and operational monitoring. This phase does not expose a public listener.

## Runtime restrictions and limitations

- Only the Nginx entry point is published, by default on loopback.
- The API is only reachable from the reverse proxy on internal networks.
- The controlled fixture has no Docker network; the worker shares its loopback namespace and has no egress route.
- The worker runs as a non-root UID, with all Linux capabilities dropped, `no-new-privileges`, a read-only root filesystem, bounded `/tmp`, memory, CPU, PID count, and shared memory.
- API, fixture and Nginx run non-root with read-only root filesystems and resource limits.
- Containers are not a substitute for a dedicated host or tested VM/container isolation boundary. Docker daemon administrators remain trusted. Resource limits depend on daemon/cgroup enforcement.
- The existing browser process and research methods are unchanged. This profile does not make a public-site scanning mode and does not enable Ollama connectivity from the isolated worker.
- Browser routing restrictions remain in force, but container policy is an additional boundary; it does not establish general OS-level containment of arbitrary browser workloads.
- Worker restart recovery marks an active run interrupted rather than silently rerunning it. Partial artifacts remain in the private volume.

Run the local deployment integration check with `./.venv/bin/python scripts/check_container_deployment.py`. It builds and starts an isolated, uniquely named Compose project, creates a temporary test account and secret, runs the controlled fixture workflow, and removes only that test project and its volumes when it exits. It does not alter the default `pcrawler` volume.
