# OWASP Juice Shop Compatibility Pilot

## Objective

This was a local compatibility and measurement-quality pilot against an independently developed web application. It was not a public-web study, vulnerability assessment, authentication test, challenge attempt, or fingerprinting finding.

## Application and scope

- Container: `pcrawler-juice-shop`
- Image: `bkimminich/juice-shop@sha256:adaf6a6ca50f772dff7d2fe56972c659e81a61e0dbbe607c2b39fefd436e6153`
- Origin: `http://127.0.0.1:3000`
- Network policy: exact origin only, GET and HEAD only, service workers blocked, redirects and popups restricted
- No authentication, form submission, purchases, account changes, challenge solving, or AI-agent exploration

## Exploration configuration

`./.venv/bin/python scripts/crawl_journey.py --url http://127.0.0.1:3000/ --authorized-origin http://127.0.0.1:3000 --confirm-authorization --strategy bfs --max-depth 2 --max-states 10 --max-expansions 5 --output data/raw/realistic_pilot/juice_shop_bfs_02.json`

## Observed results

- The container responded with HTTP 200 to a local header request.
- The crawler recorded one expansion at the empty path and zero discovered states.
- No browser action was executed and no replay path was attempted.
- The run stopped with `frontier_empty` after a `Page.goto` timeout while waiting for `networkidle`.
- The evidence recorded 54 blocked same-origin POST requests to `/socket.io/` with reason `method_not_allowed`.
- No Canvas or WebGL API observation was recorded. This does not establish absence of fingerprinting-related behavior.

## Compatibility inspection

A separate bounded, non-interacting inspection using the same origin policy and `domcontentloaded` showed the public page title and visible public controls. Visible controls included account and language buttons, generic menu/search controls, and repeated product basket controls. This indicates the initial document rendered even though the crawler did not reach state discovery.

The evidence supports the interpretation that repeated Socket.IO POST retries kept the page from becoming network-idle after the safety policy blocked those POST requests. The crawler currently treats that as a page-load failure. This is a compatibility limitation of the current loading condition, not evidence of unsafe behavior by the application.

## Network and attribution results

- Blocked requests: 54
- Block reason: `method_not_allowed`
- Blocked endpoint: same-origin `/socket.io/`
- Browser API observations: 0
- Raw replay observations: 0
- Navigation-load observations: 0
- Independent validation: not performed; the validator remains local-fixture-only

## Supported and unsupported functionality

The exact-origin and method restrictions operated as configured. The application did not reach normal crawler state discovery because initial navigation did not settle. The evidence cannot determine which controls would later be skipped because of unsupported interaction types, ambiguous locators, or safety rules. No interaction compatibility claim is made beyond the bounded DOM inspection.

## Comparison with Flask fixtures

The Flask fixtures settle quickly, use deterministic same-document or controlled navigation, and do not depend on recurring blocked background POST activity. Juice Shop is a long-running JavaScript application whose blocked Socket.IO activity prevents the crawler's current `networkidle` wait from completing. The fixture results therefore do not predict compatibility with this application.

## Recommended next engineering priorities

1. Make page readiness configurable or use a bounded document-ready condition plus the existing observation interval when background traffic prevents network idle.
2. Record readiness failures and persistent background-request patterns as structured evidence rather than only a generic navigation timeout.
3. Add conservative diagnostics for supported versus skipped visible controls after a page reaches the selected readiness condition.

Any later change must preserve exact-origin scope, the GET/HEAD restriction, interaction-safety rules, and clear attribution limits.

## Page-readiness follow-up

The initial result used `networkidle`. A follow-up used the bounded `domcontentloaded` readiness policy:

`./.venv/bin/python scripts/crawl_journey.py --url http://127.0.0.1:3000/ --authorized-origin http://127.0.0.1:3000 --confirm-authorization --navigation-wait domcontentloaded --strategy bfs --max-depth 2 --max-states 10 --max-expansions 5 --output data/raw/realistic_pilot/juice_shop_bfs_04.json`

The follow-up reached document readiness in approximately 1.09 seconds and collected a supported-action snapshot after approximately 0.69 seconds. It discovered one state, `Welcome to OWASP Juice Shop`, and two ID-based buttons: `navbarAccount` and `navbarLanguageButton`. This confirms that the prior zero-state outcome was caused by the strict network-idle milestone rather than a failure to render the initial document.

The two queued action paths both failed during replay. Playwright reported that a visible Angular CDK overlay backdrop intercepted pointer events before either button could be clicked. The evidence records these as `interaction_replay_failure`, separate from navigation readiness. The run reached `frontier_empty` after three expansion attempts, zero executed transitions, 118 blocked same-origin Socket.IO POST requests, and zero monitored Canvas or WebGL observations.

The recurring Socket.IO POST requests remained blocked by the GET/HEAD-only policy. This was intentional and was not relaxed. The absence of observed browser API calls in this bounded run does not establish the absence of fingerprinting-related behavior.

## Updated engineering priorities

1. Add conservative detection and handling of active, interaction-blocking application overlays without bypassing browser click safety.
2. Improve diagnostics for supported controls that are visible but blocked by application UI state.
3. Evaluate replay compatibility only after a reviewed, harmless path can be reached without weakening exact-origin or request-method restrictions.

## Overlay-handling follow-up

The local diagnostic found two distinct foreground structures. The welcome layer was a visible Angular CDK dialog above a full-viewport pointer-intercepting backdrop. Its element reported `role="dialog"` and `aria-modal="false"`, had no computed accessible dialog name, and contained a visible primary title, `Welcome to OWASP Juice Shop!`, plus a visible `Close Welcome Banner` button. The title was used only as a stable foreground-dialog label after verifying that the dialog was displayed above the blocker. The crawler did not remove the backdrop or force a click.

The page also exposed a separate `cookieconsent` role-dialog banner. It was not a full-page modal and had no approved dismissal action. It remained recorded as a visible nonmodal dialog. Its position covered the paginator's `Next page` button, so the crawler excluded that physically obstructed button rather than retrying it or interacting with the consent banner.

The latest run used the same authorization and request policy with `domcontentloaded` readiness:

`./.venv/bin/python scripts/crawl_journey.py --url http://127.0.0.1:3000/ --authorized-origin http://127.0.0.1:3000 --confirm-authorization --navigation-wait domcontentloaded --strategy bfs --max-depth 2 --max-states 10 --max-expansions 5 --output data/raw/realistic_pilot/juice_shop_bfs_08.json`

It safely executed `button-name:Close Welcome Banner`, then reached a background state exposing `navbarAccount` and `navbarLanguageButton`. It discovered three states over four expansions, executed five replay transitions, recorded no crawler errors, and stopped with `frontier_empty`. Selecting the account control produced an unknown blocking overlay with no supported foreground action; the crawler recorded that obstruction and did not bypass it. The same-origin Socket.IO POST attempts remained blocked by policy, with ten blocked requests in this run. No Canvas or WebGL API observation was recorded.

This improved compatibility and reduced elapsed time compared with the earlier background-click failures, but it does not establish any fingerprinting-related behavior or absence of such behavior.

## Current limitations

1. A visible heading is used as a conservative fallback label only for a role-dialog that is demonstrably above a full-page blocker. Dialogs without a reliable label remain unsupported.
2. Nonmodal banners without an approved dismissal remain visible in evidence and can prevent individual covered controls from being explored.
3. The account action revealed an unknown blocking overlay without a safely identifiable foreground action, so exploration stops at that state rather than guessing or bypassing it.

## Accessible-menu follow-up

The account trigger was inspected after the approved welcome dismissal. It exposed standard menu semantics: `aria-haspopup="menu"`, `aria-expanded="true"`, and `aria-controls="mat-menu-panel-0"`. The controlled panel was visible with `role="menu"` and contained one visible `role="menuitem"`, `Go to login page`. Because that entry is authentication-related, it was recorded but not made explorable.

Menu recognition now requires a visible trigger with `aria-haspopup="menu"`, `aria-expanded="true"`, and an explicit `aria-controls` reference to one visible menu containing menu items. The trigger's unique accessible name becomes the stable state marker. Menu discovery is scoped to that menu. Safe menu links still require the existing same-origin and link-authorization rules. Non-link menu buttons require an explicit safe-menu action marker in controlled fixtures and are still screened for sensitive names.

The latest local run was:

`./.venv/bin/python scripts/crawl_journey.py --url http://127.0.0.1:3000/ --authorized-origin http://127.0.0.1:3000 --confirm-authorization --navigation-wait domcontentloaded --strategy bfs --max-depth 3 --max-states 10 --max-expansions 6 --output data/raw/realistic_pilot/juice_shop_bfs_09.json`

It discovered four states over four expansions and executed five replay transitions with no crawler errors. The account-menu state was recorded as `active_menus: ["Show/hide account menu"]` with zero safe candidates. The language trigger still produced an unknown blocking overlay, so no action was taken there. Sixteen same-origin Socket.IO POST requests were blocked by the unchanged GET/HEAD policy. No monitored Canvas or WebGL API observation occurred.

The menu result is a compatibility observation, not a finding about fingerprinting-related behavior. The remaining barrier is conservative support for other well-structured, non-sensitive popup types; unknown language and preference overlays remain intentionally unsupported.
