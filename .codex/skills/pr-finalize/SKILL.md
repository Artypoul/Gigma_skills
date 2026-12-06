---
name: pr-finalize
description: "Finalize a frontend or web-app pull request once the implementation is ready. Use when the user asks to prepare a PR, verify checks, update required history or changelog docs, or assemble a clean Summary and Test plan before push or PR creation. Read repo rules first, run the strongest relevant checks the repo actually defines, and do not merge without explicit user approval."
---

# Pr Finalize

Use this only when the implementation is genuinely ready for PR work. This skill may run checks and prepare PR metadata, but it must not merge without explicit user approval.

## Preflight

1. Read repository rules first:
   - base branch
   - required docs such as history or changelog updates
   - CI or review gates
   - dirty worktree rules
2. Inspect git state, changed files, and current branch.
3. Read `package.json` or project docs to discover the strongest relevant verification commands the repository actually defines.
4. Identify the exact candidate revision and existing plan/DoneWhen. Preserve the authorized route: GitHub-only means inspect actual check jobs and checkout logs via the connector, not CLI or local commands by implication. Read-only readiness review does not authorize execution or writes.
5. For applicable Gigma engineering, resolve the verified qualified `development-workflow:test-engineering` source and reuse its existing requirement/scenario IDs. If a necessary source or Design receipt is missing, keep the affected gate open and do not invent it during finalization. For unrelated projects, preserve their applicable acceptance rules without forcing Gigma-specific plugins.

## Verification

When execution is authorized, run the closest relevant checks that exist for the repo; otherwise inspect existing evidence through the selected route and disclose missing results:

- `git diff --check`
- lint
- type-check
- unit tests
- build
- e2e or smoke tests when the affected flow is critical and the repo supports it

Do not silently downgrade from a stronger check to a weaker one unless the repository documents that fallback or the user explicitly accepts it.

## Requirement-to-evidence gate

Before claiming readiness, complete applicable Test Engineering Trace on the existing matrix: every active mandatory criterion must have all required scenarios evidenced on the agreed exact candidate revision. Verify actual test execution/checkout, assertions and forbidden effects; green build or line coverage alone cannot prove an omitted requirement. Missing, stale, queued, skipped or contradictory evidence remains open. Do not start a duplicate plan or use a structural checker as proof of execution. If a required specialist or independent review is unavailable, report the blocker. An explicit owner exception must be scoped and reported separately; N/A/WAIVED are not PASSED, and an exception cannot bypass required repository protection or other mandatory gates.

If checks fail:

- stop
- report the failing command
- summarize the important error
- do not claim the PR is ready while a mandatory criterion, CI or required review gate is open; an explicitly accepted optional residual risk is distinct from a passing mandatory check

## History And Docs

If the repository requires release notes, `history.md`, changelog entries, migration notes, or rollout notes, update them before finalizing the PR. Summarize the real user or developer impact instead of narrating the coding process.

## PR Assembly

- stage only in-scope files
- respect the repository base branch rule, or use the default branch when the repo is silent
- if a PR already exists for the branch, return that URL instead of creating a duplicate
- use the repository's expected PR body format; when no format is documented, include at least:
  - `## Summary`
  - `## Test plan`

## Safety

- do not merge without explicit user approval; approval to merge does not itself close missing evidence or override repository-required checks
- do not force-push a protected or default branch
- do not hide incomplete verification
- do not fold unrelated cleanup into the PR at the last moment

## Final Report

Return:

- branch name
- checks run and actual tested revision
- applicable requirement-to-test Trace status and open mandatory criteria
- remaining blockers or accepted risks
- docs updated
- PR URL if one was created
