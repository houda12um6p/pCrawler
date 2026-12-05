# Reproducibility guide

## Verify the published results

Run from the repository root with Python available:

```bash
python scripts/check_web_research_archive.py
```

This check reads the submitted [evaluation exports](../data/evaluation/) and verifies the headline results from the [paper](paper/pCrawler_paper_houda_nour_aya.pdf). It uses saved records and makes no browser or model requests. The exploration export contains 90 completed crawls on Research-store and Feedback-benchmark, with five strategies, seeds 42–44, and caps 4, 8, and 16. Mean recall averages per-crawl recall. Pooled recall divides total matches by total target opportunities. The model exports contain 24 behavior cases and 16 planning cases per model, for 80 held-out requests. Raw and guarded views share those requests. Fallback decisions are counted separately from accepted model proposals.

## Reproduce the paper experiments

A fresh measurement needs the original study archive, including the prior artifacts and exact source files verified by the frozen runner. The runner and setup instructions are recorded at Git revision `e675d77395db9055c7b3be1d9350d100c5e08f21` under `experiments/additional_evaluation/local_reduced/`. A checkout of that revision supplies the runner. The study archive supplies the original bytes and prior run records required by its artifact-hash checks.

Follow `MACOS_TERMINAL.md` in that study source to set up the fixture wrapper and dedicated loopback Ollama server. Register a new session with `run_local.py init`, then follow its phase commands for `C`, `D`, and `D_llm`. Keep the original archive and its artifact hashes intact. Save new measurements in the newly registered session. The [recorded protocol](../data/evaluation/protocol_reduced_m3_v1.json) specifies inputs, model settings, phases and limits.

## Run the controlled fixtures

Follow the [quick start](quickstart.md) for a standalone Dynamic Panels crawl and explicit replay. The replay compares full-path, prefix-only, and no-action runs. The [controlled benchmark protocol](research_evaluation_protocol.md) documents the separate benchmark runner and scorer. The [behavior benchmark](behavior_analysis_benchmark.md) and [planning benchmark](validation_agent_benchmark.md) describe each agent's cases and scoring.

## Interpret the evidence

- The labels come from authored cases and controlled fixture code. They do not support estimates of public-web behavior or performance on unseen websites. Earlier benchmark versions had scenario exposure and class-correlated identifiers.
- The exact scorer requires matching API, path and context. An earlier crawl observed the expected Canvas API after an extra dialog dismissal and therefore missed the frozen path label. An earlier development score corrected the handling of a saved initial-load observation.
- Earlier planning summaries corrected two deferral decisions, changing baseline and guarded correctness from 14/16 to 16/16 with the same model requests. Equal-budget selection costs are simulated unless an actual replay is recorded. Reconstructed, crawl-only, wrapper and pipeline timings cover different intervals.
- Some earlier records lack exact source-state or environment attestation, complete rejected responses, or stage timings. Separate local replay demonstrations reproduced a controlled action association. These runs establish reproducibility for that fixture and do not establish purpose or independent replication.

Qwen was used in the reported experiments. Codex assisted with research reconciliation and drafting.
