# Phase 30 completion report

## Researcher workflow

The existing pipeline CLI now has an informative help screen, validated loopback targets, project-confined unique output directories, positive bounded budgets, an automatic unique output directory, and a concise stage summary. BFS, deterministic analysis/planning, no model calls, and no validation execution remain the defaults. `--execute-validation` is the explicit opt-in. Ctrl-C terminates only the orchestrator-owned subprocess group, preserves partial artifacts, and writes an `interrupted` pipeline report.

## Offline reports

`scripts/generate_research_report.py` turns a finalized pipeline JSON into a self-contained HTML report. It escapes dynamic text, strips URL credentials/query/fragment data, uses a restrictive CSP, loads no external assets, and refuses to overwrite its input or an existing output file. Tests include script-injection strings, malicious labels, query secrets, fallback state, sparse reports, and source immutability.

Reviewed examples:

- `data/reports/phase30_20261128/complete_controlled.html`
- `data/reports/phase30_20261128/deterministic_fallback.html`
- `data/reports/phase30_20261128/incomplete_run.html`
- `data/reports/phase30_20261128/reproduction.html`
- `data/reports/phase30_20261128/clean_environment_reproduction.html`

## Installation and environment

`requirements.txt` pins only Flask 3.1.3 and Playwright 1.65.2, matching the verified WSL environment. `docs/quickstart.md` explains virtualenv setup, Chromium installation, fixture startup, deterministic commands, explicit replay, report generation, and optional local Qwen. No distributable Python package was published or declared; researchers run from the source checkout.

An isolated temporary environment installed these pinned dependencies and Playwright Chromium successfully. The CLI help and report checks passed there. A second isolated environment ran the full local `dynamic-panels` pipeline with validation explicitly enabled. It completed one Canvas finding and 15 condition trials in 37.02 seconds: full path 5/5, prefix 0/5, no-action 0/5. Behavior Analysis remained `insufficient_evidence`; the deterministic validator assessment was `reproducible_action_associated`; source integrity was true. The generated run is `data/raw/phase30_clean_reproduction_20261128T134956Z/`.

A matching run from the project environment completed in 37.08 seconds at `data/raw/phase30_reproduction_20261128T134735Z/`. Timings are host-dependent and are not a performance benchmark.

## Security and verification

The review is documented in `docs/security_review.md`. Loopback, exact-origin, GET/HEAD, redirect, popup, service-worker, action-resolution and LLM contract boundaries were inspected. Playwright routing is not OS-level network isolation; WebSocket, DNS and browser/system channels are not claimed to be fully contained. Raw evidence still needs per-file review before sharing.

All 40 Phase 29 `check_*.py` scripts and the two already-added Phase 30 report/release checks passed in the fixture-enabled 42-script regression sweep. The subsequently added CLI-specific check also passed. Python compilation, JSON parsing and JavaScript syntax checks are included in the final verification. Regression-generated changes to historical `data/raw` files were reverted from a byte-preserving snapshot before the two new Phase 30 reproduction directories were created. No Git commits were made.

## Scientific scope

Phase 29 measurements and conclusions were preserved. The HTML report describes observations, validation conditions and behavior annotations separately. The controlled reproduction confirms a fixture-specific action association; it does not establish fingerprinting purpose or public-site behavior. No superiority or detection-accuracy claim is added.
