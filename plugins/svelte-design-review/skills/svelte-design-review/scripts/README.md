# Local diagnostic probes

See ../references/browser-verification.md for isolated fixture, explicit app readiness, immutable evidence paths and exit/status contract. Never run on production or with credentials. Node 20+ and existing authorized Playwright with context.routeWebSocket required for browser use.

    node --test scripts/tests/*.test.mjs

Run real browser tests explicitly from an isolated fixture project with installed pinned Playwright and Chromium (resolved relative to current directory):

    RUN_BROWSER_TESTS=1 node --test /absolute/path/to/skill/scripts/tests/probe.test.mjs

On PowerShell set $env:RUN_BROWSER_TESTS='1'. Without opt-in browser tests are skipped, not passed. CI must opt in and fail on missing browser. The geometry probe does not run interaction/a11y/technical checks. Validate the shared session separately with scripts/review-contract.mjs.
