# pCrawler web platform

The React application is the private researcher interface for the Flask API and the separate pCrawler worker. It uses the existing pipeline and exposes only reviewed historical examples and normalized live job data. The browser execution endpoint is authenticated and accepts server-approved fixture identifiers, not URLs or commands.

## Requirements

- Node.js 20.19+ or 22.12+; the verified environment used Node 24.19.0.
- npm 11.17.0 in the verified environment.
- The Flask API running on `127.0.0.1:8765`.
- An initialized platform database and an account created with the trusted account-management command.

## Install and run locally

From the project root, install the pinned Python requirements and initialize the private platform database:

```bash
./.venv/bin/pip install -r requirements.txt
./.venv/bin/python scripts/manage_web_user.py init-db
```

Create the first administrator interactively. The command prompts for a password and confirmation; it does not accept a password argument:

```bash
./.venv/bin/python scripts/manage_web_user.py create-user --username researcher --role admin
```

Start the local fixture, API, worker and frontend in separate terminals. The fixture is a research target; the Flask API is a separate application.

```bash
./.venv/bin/python fixtures/app.py
```

```bash
./.venv/bin/python -m web_backend.app
```

```bash
./.venv/bin/python -m web_backend.worker
```

```bash
cd web
npm ci
npm run dev
```

Open `http://127.0.0.1:5173/`. Vite forwards same-origin `/api` requests to the loopback API at port 8765. The frontend does not enable permissive CORS. Stop each process with Ctrl-C; the worker records active interrupted jobs and preserves partial artifacts.

The deterministic workflow does not require Ollama. AI choices are optional and are accepted only if the existing model contracts allow them. The web API recognizes only a locally configured Ollama-compatible HTTP endpoint. Validation is off by default and must be explicitly selected in the experiment form.

## Build and checks

```bash
cd web
npm run build
npm run check:examples
```

The application build contains no research reports or raw evidence. Authentication and report access are enforced by Flask, not by the React routes.

## Structure

- `src/App.jsx` contains the authenticated application shell, forms and research views.
- `src/styles.css` contains the responsive plain CSS design.
- `src/data/researchAdapter.js` maps versioned Flask API responses into frontend records.
- `scripts/check_historical_examples.mjs` checks the separately stored reviewed sample against its original pipeline artifacts.
- `vite.config.js` binds the development server to loopback and proxies `/api` to the local backend.

Reviewed historical examples are stored in `web_backend/historical_examples.json`; selected HTML report downloads are held in a server-side allowlist under `web_backend/reports/`. They are not copied into Vite's `public/` directory. New job evidence and generated reports are held under the private `PCRAWLER_PLATFORM_DATA_DIR` directory.

## Flask integration

Components use the normalized endpoints exposed by `web_backend/app.py`. `researchAdapter.js` owns request and response handling, keeping React views independent from raw crawler JSON fields. Step 32.6 can replace the development proxy with a private HTTPS reverse proxy without serving the worker or raw research directory to clients.
