# pCrawler

pCrawler measures browser API activity during interactions with controlled websites. It explores pages, records selected Canvas and WebGL calls, and tests whether eligible observations recur after a specific interaction path. Its research goals are to compare exploration strategies under fixed budgets and to measure when guarded local language models contribute to behavior analysis or validation planning.

## Project structure

- `fixtures/` contains the controlled websites and their ground truth.
- `instrumentation/` records selected browser API calls. `scripts/` runs the crawler, replay, reports, and evaluations.
- `agents/` contains optional Qwen exploration, behavior analysis, and validation planning. Analysis and planning have deterministic defaults and fallbacks.
- `web/` contains the React dashboard. `web_backend/` provides the authenticated Flask API and a separate worker that runs one experiment at a time.
- `data/benchmarks/` contains benchmark definitions. `data/evaluation/` contains the published evaluation exports.

An API observation records a call. A behavior interpretation estimates its possible purpose. A reproducible action association shows that an observation recurred under the controlled replay conditions. The fixtures provide known labels for evaluation, and the findings apply to those conditions.

## Installation

The documented setup uses Python 3.14, Playwright Chromium, and Bash on Linux or WSL. The dashboard also requires npm and Node.js 20.19+ or 22.12+ on a supported release line.

```bash
python3.14 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m playwright install chromium
(cd web && npm ci)
```

## Run the crawler and dashboard

Start the fixture server with `python fixtures/app.py`. In a second terminal, activate the environment and run `python scripts/run_pcrawler_pipeline.py` for a deterministic Dynamic Panels crawl. Run `python scripts/run_pcrawler_pipeline.py --help` to see the supported options.

For the dashboard, create a local administrator. The second command prompts for a password.

```bash
python scripts/manage_web_user.py init-db
python scripts/manage_web_user.py create-user --username researcher --role admin
```

Keep the fixture running. In separate terminals, start the API and worker with the Python environment activated, then start the frontend.

```bash
python -m web_backend.app
python -m web_backend.worker
npm --prefix web run dev
```

Sign in at `http://127.0.0.1:5173/`. Keep the services on loopback. Accounts, sessions, and live experiment artifacts are stored in the Git-ignored `data/web_platform/` directory.

To demonstrate controlled replay, choose **New experiment**, select **Dynamic Panels replay**, and submit. Open the experiment to follow its progress, then review the findings and download the HTML report. The replay compares full-path, prefix-only, and no-action trials. The Research-store and Feedback-benchmark presets demonstrate exploration on the two evaluation fixtures.

## Optional local Qwen

With Ollama running on loopback and the selected model installed, set these variables in both the API and worker terminals before starting them. For CLI inference, set them in the crawler terminal.

```bash
export PCRAWLER_LLM_BASE_URL=http://127.0.0.1:11434/v1
export PCRAWLER_LLM_MODEL=qwen2.5:7b
export PCRAWLER_LLM_TIMEOUT=60
```

Use `qwen2.5:3b` to select the smaller model. Select Qwen exploration or enable behavior analysis and validation planning in the experiment form. A configured endpoint enables the controls. Contracts and evidence guards still govern model proposals.

## Evaluation and academic material

The dashboard **Overview** shows the archived exploration and model evaluations. The exploration study contains 90 completed crawls across five strategies, two fixtures, three seeds, and three expansion caps. The model study contains 80 held-out requests across behavior analysis and validation planning. The dashboard reports both mean recall per crawl and pooled recall across target opportunities. Live runs remain in **Experiments**.

Run `python scripts/check_web_research_archive.py` to check the published aggregates without rerunning the experiments. See the [reproduction guide](docs/reproducibility.md) for benchmark settings, the measurement protocol, and the published export sources.

- [Final research paper](docs/paper/pCrawler_paper_houda_nour_aya.pdf)
- [Final presentation](docs/slides/slides.pdf)
