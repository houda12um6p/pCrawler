# pCrawler

**What if a website only starts collecting browser information after you click something?**

That is the question behind **pCrawler**, a student cybersecurity research project I'm building to explore interactive websites and study browser fingerprinting-related behavior.

Most basic crawlers visit a page, collect what is visible, and move on. But websites are not static. A button can open a new view, a menu can reveal another feature, and some browser API calls may only happen after a sequence of interactions.

pCrawler tries to follow those paths, record what happens, and check whether an observation can be reproduced.

> **Important:** Seeing a Canvas or WebGL API call does **not** mean a website is fingerprinting or tracking someone. These APIs also have normal uses. pCrawler records technical observations, not automatic accusations.

## A small example

Imagine this path through a website:

```text
Home
  └── Studio
       └── Editor
            └── Export
```

Nothing interesting may happen on the homepage. But opening **Studio** could trigger a Canvas operation, while **Export** could call a WebGL method.

pCrawler keeps the interaction path and the API observations together so they can be studied later. It can also replay paths in fresh browser contexts to test whether an event is associated with a particular action.

## What works so far

- **Interactive crawling:** explores supported buttons and website states with Playwright, including multi-step paths.
- **Browser monitoring:** records selected Canvas and WebGL API calls.
- **Action-level evidence:** separates observations seen after an interaction from earlier events, within the current measurement limits.
- **Replay validation:** compares full paths, shorter control paths, and no-action controls.
- **Multiple exploration strategies:** BFS, Random, Novelty, FP-Guided, and an LLM Exploration Agent.
- **Controlled experiments:** local Flask websites with known behaviors, including a 17-state feedback benchmark.
- **JSON evidence:** saves discovered states, selected paths, API observations, and agent decisions.

The crawler also handles some full-document navigation and reload cases. Attribution across document changes is still conservative, and some results are explicitly marked inconclusive.

## The AI part

pCrawler now includes its first AI agent: the **Exploration Agent**.

Instead of giving the model complete control of the browser, pCrawler discovers the available actions and sends the model a small, structured list of candidates. The model chooses one candidate, and the crawler checks that choice before executing it.

The model sees information such as action labels, paths, depth, and previously observed API methods. It does **not** need full HTML, cookies, credentials, or raw browser data to make this decision.

The current integration works with an OpenAI-compatible Chat Completions API. For local experiments, I use **Ollama with Qwen2.5 3B**.

### First real-model result

On the local feedback benchmark, one completed Qwen2.5 3B run produced:

| Metric | Result |
| --- | ---: |
| LLM decisions | 8 successful, 0 failed |
| Website states discovered | 7 |
| Newly attributed API observations | 2 |
| Total model-request latency | 43.32 seconds |
| Stop reason | Exploration budget reached |

The observed operations were Canvas `toDataURL` after opening Studio and WebGL `getParameter` along a Studio → Editor → Export path.

This is a **working integration result**, not proof that an LLM explores better than existing crawling strategies. That comparison is part of the research still to come.

## Try the local benchmark

These commands assume the project's Python environment and Playwright browser dependencies are already installed.

**1. Start the local test website** in one terminal:

```bash
./.venv/bin/python fixtures/app.py
```

**2. Run a regular crawl** in another terminal:

```bash
./.venv/bin/python scripts/crawl_journey.py \
  --url http://127.0.0.1:8000/feedback-benchmark \
  --strategy bfs \
  --max-depth 3 \
  --max-states 30 \
  --max-expansions 8 \
  --output data/raw/bfs_feedback.json
```

**3. Run the AI strategy** (optional):

Start a local Ollama server and make sure the model is available:

```bash
ollama pull qwen2.5:3b
```

Then configure the agent in the same terminal where you will run pCrawler:

```bash
export PCRAWLER_LLM_BASE_URL=http://127.0.0.1:11434/v1
export PCRAWLER_LLM_MODEL=qwen2.5:3b
```

```bash
./.venv/bin/python scripts/crawl_journey.py \
  --url http://127.0.0.1:8000/feedback-benchmark \
  --strategy agent \
  --max-depth 3 \
  --max-states 30 \
  --max-expansions 8 \
  --output data/raw/agent_feedback.json
```

The agent does not silently switch to a heuristic if the LLM is missing or returns an invalid selection.

**Only crawl websites you own or are authorized to test.** The current experiments are designed around local fixtures. Real-site support and its safety controls are still being developed.

## Project structure

```text
pCrawler/
├── agents/             # LLM Exploration Agent
├── instrumentation/    # Browser API monitoring
├── fixtures/           # Local Flask sites and benchmark ground truth
├── scripts/            # Crawling, comparisons, validation, checks
└── data/raw/           # Local experiment output (not for GitHub)
```

A few useful files:

- `scripts/crawl_journey.py` — main crawler and exploration strategies
- `agents/exploration_agent.py` — LLM-based frontier selection
- `instrumentation/monitor.js` — Canvas and WebGL observations
- `scripts/validate_trigger.py` — controlled replay validation
- `scripts/check_exploration_agent.py` — agent integration tests

## What I want to investigate next

1. **Does the AI really make better choices?** Test whether its decisions change when the same candidate actions are reordered, then compare against BFS, Random, Novelty, and FP-Guided.
2. **Can pCrawler handle real websites?** Support more interaction types, better state recognition, and more reliable navigation and timing.
3. **Can it understand the evidence?** Add a Behavior Analysis Agent to distinguish normal graphics operations from potentially relevant patterns without overclaiming.
4. **Can it validate findings intelligently?** Add a Validation Agent that chooses appropriate replay and control experiments using the existing deterministic validator.
5. **Does the full system actually help?** Evaluate the agents independently and together, using controlled benchmarks, authorized real-world tests, fair budgets, and reproducible results.

The long-term goal is a research tool with three cooperating agents: **Exploration, Behavior Analysis, and Validation**. Only the Exploration Agent is implemented today.

## A note on research and privacy

This project is for defensive security research. Its focus is **observable browser behavior and reproducible evidence**, not identifying users or collecting their personal data.

Raw crawl reports, browser sessions, credentials, and API keys should stay out of the public repository. Findings should be described carefully: an observed API call, an action-associated event, and an actual fingerprinting conclusion are three different things.

---

*Work in progress. Built as a student Information Security research project, one experiment at a time.*
