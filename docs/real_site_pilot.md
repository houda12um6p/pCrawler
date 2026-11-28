# Real-Website Pilot Protocol

Use this protocol only for an application that the researcher owns or has written authorization to test.

1. Record the written authorization, exact authorized origin, permitted paths, testing window, request limits, and project contact.
2. Record prohibited routes and sensitive areas, including authentication, accounts, payments, purchases, deletion, downloads, support workflows, and personal data.
3. Review permitted GET routes because GET requests can have side effects. Do not treat authorization of an origin as authorization for every route.
4. Run `scripts/crawl_journey.py` with `--dry-run`, the exact `--authorized-origin`, and `--confirm-authorization`. Confirm the effective origin, link prefixes, GET/HEAD restriction, third-party blocking, and redirect policy.
5. Start with headless BFS using maximum depth 2, maximum states 10, and maximum expansions 5. Do not use an LLM until this run is reviewed.
6. Retain crawler JSON evidence, blocked-request records, browser errors, replay errors, configuration, and timing data. Restrict access to evidence containing website paths or content.
7. Keep newly attributed browser API observations separate from raw replay events, navigation-load events, and validated findings. An observed Canvas or WebGL call is not confirmed fingerprinting or tracking.
8. Stop immediately if prohibited paths appear, browser errors prevent reliable replay, blocked third-party resources materially change rendering, unexpected state-changing requests are attempted, or the target behaves outside the agreed scope.
9. Do not broaden the origin, path allowlist, bounds, request methods, or interaction support during a run. Obtain a new review before changing scope.
10. Browser-context routing is not a complete network sandbox. WebSockets, DNS, extensions, browser/system traffic, and blocked resources can affect measurements. The local trigger validator does not validate external findings.
