# Execution modes

## Native tooling
Use existing project scripts first (package manager from lockfile; inspect package scripts). If already available and authorized, use official Svelte MCP documentation tools and svelte-autofixer for the installed version, svelte-check/typecheck, lint, unit/integration and browser tests. Inspect diagnostics, not only exit codes. Do not auto-download or execute untrusted packages from upstream examples, blindly autofix, or claim the analyzer covers auth/races/architecture. Prefer existing pinned dependencies; ask before adding dependencies if not authorized. Keep secrets/private code in approved environments.

## GitHub connector, no CLI
1. Fetch PR metadata and changed filenames; pin head/base SHAs. Fetch actual full files at those refs (diff may be truncated). Read relevant repo instructions and package/lock/config.
2. Follow imports, route conventions, handlers and consumers through repository tree and file reads; inspect exact version documentation where accessible. Search is a discovery aid, not proof.
3. Fetch existing reviews/threads and CI run/check details for the exact head; read relevant failure logs, distinguish stale base/head and pending/missing jobs. Never say tests executed locally. Manual evidence-based analysis remains possible without CLI.
4. If asked to fix, use authorized branch writes with current head/expected SHA, avoid unrelated edits, verify resulting tree and diff, inspect resulting CI and review threads. Do not merge unless explicitly requested. Keep review-only work read-only.
5. No MCP, autofixer, terminal, browser or independent reviewer? Record each unavailable capability separately and continue static passes; no simulated tool output. If evidence is insufficient, list a specific reproduction/test to run, not a fabricated finding.

## Handoff
Record revision, scope, resolved versions (or unknown), reference selection, checked paths, diagnostics/CI links, test status, findings, verification gaps and remaining review gate. A missing runtime check cannot be reported as passed. External peer review requires explicit authorization of recipient and scope; local sequential passes are self-review.
