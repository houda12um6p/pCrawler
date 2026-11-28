# Controlled pCrawler benchmark

Version 1.0 has 10 route-level scenarios: 3 development routes and 7 held-out routes. Fixtures cover tab/details and dialog paths, dynamic branching, overlays, initial-load and interaction-triggered Canvas calls, WebGL parameter access, and destination-document load observations. The set includes benign-rendering and constructed fingerprint-like examples plus uninstrumented sibling controls. Each route is assigned to one split only.

`data/benchmarks/pcrawler_research/manifest.json` is crawler-facing and contains route and resource limits. `ground_truth.json` is evaluation-only. It records exact API/path/context tuples and purpose labels sourced from controlled fixture code, with known omissions and limitations described here. It is not expert-annotated data and does not label real websites. The runner reads only the crawl-facing manifest. The independent scorer reads ground truth after crawling.

The suite is a heterogeneous set of ten local routes, not ten independently authored websites. Some routes contain multiple target tuples; a tuple is counted once per run regardless of repeated calls. Ground-truth purpose describes fixture behavior. Canvas or WebGL use alone is not fingerprinting evidence.

The development split is for integration and evaluator verification. The held-out route split was frozen in the versioned JSON files before Phase 29 held-out scoring. If any algorithm or expected target is changed after reviewing held-out results, these held-out results become development evidence and a fresh fixture split is needed for a generalization claim.

Run `./.venv/bin/python scripts/check_research_benchmark.py` to validate split uniqueness, template routes, supported API calls, path references, constructed labels and label isolation. Run `scripts/run_research_evaluation.py` with fixed split, strategy list, seeds, repetitions and limits, then score its immutable run manifest with `scripts/score_research_evaluation.py`.
