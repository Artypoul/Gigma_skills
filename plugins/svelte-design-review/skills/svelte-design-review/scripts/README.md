# Local diagnostic probes

Use only on an authorized fixture; no dependencies installed or application code modified. See ../references/browser-verification.md for options, limitations and evidence workflow.

Run parser/unit tests with Node 18+:
    node --test scripts/tests/probe.test.mjs

Run the browser fixture explicitly from a project with an installed Playwright and Chromium (the probe resolves Playwright relative to current working directory):
    RUN_BROWSER_TESTS=1 node --test /absolute/path/to/skill/scripts/tests/probe.test.mjs

On PowerShell set $env:RUN_BROWSER_TESTS='1' before the command. The fixture starts a local ephemeral server and verifies that a POST is blocked. Without opt-in the browser test is skipped, not passed. These checks do not run the target Svelte app or certify visual quality.
