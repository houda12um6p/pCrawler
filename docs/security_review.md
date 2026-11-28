# Security and reliability review

## Scope and threat model

The review covers controlled research runs against local fixtures. Assets include source crawl evidence, derived findings, local browser state, model configuration, run outputs, and the host environment. Untrusted inputs include target URLs, fixture-controlled labels and page content, imported evidence and feedback JSON, model responses, report strings, and output paths.

The intended trust boundary is a loopback-only browser experiment. This review does not certify hostile-site containment or the system as a production sandbox.

## Verified controls

- The pipeline accepts HTTP loopback targets only, rejects URL credentials, queries and fragments, and confines output directories to the project tree.
- The validator checks exact origin authorization and is restricted to HTTP `127.0.0.1` in the current implementation. It resolves actions through supported IDs and link allowlists rather than arbitrary model-supplied commands.
- Playwright contexts block service workers; network routing allows only GET/HEAD to the configured origin, rejects redirects, and blocks additional popups.
- The research orchestrator uses fresh contexts per crawl or validation and preserves source evidence hashes in its report.
- LLM clients validate response structure and candidate/plan contracts. LLMs do not control origins or construct arbitrary selectors or scripts. Remote model use is opt-in in the existing agent configuration and is not part of the documented setup.
- HTML reports are static, self-contained, use escaped dynamic text, include a restrictive CSP, omit URL query/fragment data, and load no remote assets or scripts.
- New pipeline and HTML report outputs are created without overwriting existing files.
- The CLI budgets bound expansions, states, findings, model calls, validations, browser actions, and elapsed time.

## Boundaries and residual risk

Playwright request routing is not a complete operating-system network sandbox. This review does not independently establish containment of DNS resolution, WebSockets, WebRTC, browser-internal requests, extensions, downloads, or all system-level traffic. Browser routing should not be treated as a substitute for an isolated VM/container network policy when evaluating untrusted applications.

The fixture and crawler subprocesses execute under the current user account. A hostile browser exploit could exceed application-level controls. Browser binaries and Python packages remain supply-chain dependencies. The validator's restriction of action semantics does not prevent every browser or OS vulnerability.

Raw crawler and validator JSON may contain full URLs, page-controlled labels, detailed traces, and machine paths. `.gitignore` excludes `data/raw`, but this does not sanitize existing artifacts. Review each raw file before sharing or publishing. Do not publish browser profiles, session files, credentials, local model secrets, or unreviewed traces.

The output path is confined for the pipeline. The standalone report generator is intended for trusted local file destinations; choose a new output path in a controlled directory. HTML text is escaped, and report inputs do not become executable page markup.

## Reliability review

The pipeline uses unique output directories and records partial/interrupted runs separately. Its subprocess wrapper terminates only the child it launched after interruption or timeout. Existing browser contexts use `finally` cleanup. This behavior has been exercised by the local regression suite and a small controlled repeated run; it is not a general reliability guarantee.

## Recommended research environment

Use a disposable WSL2/VM environment, local controlled fixtures, loopback-only service binding, no personal browser profile, no real credentials, and reviewed output directories. Keep OS-level egress disabled or constrained when testing untrusted fixture code. Preserve raw evidence privately and distribute reviewed derived artifacts only.
