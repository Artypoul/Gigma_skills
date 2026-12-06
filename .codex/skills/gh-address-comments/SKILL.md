---
name: gh-address-comments
description: Help inspect and address review/issue comments on an existing GitHub PR through the authorized GitHub connector or CLI; preserve scope and route test-related fixes through Test Engineering.
metadata:
  short-description: Address comments in a GitHub PR review
---

# PR Comment Handler

## 1) Resolve the authorized route and inspect comments

- Identify the actual open PR, repository, branch and head SHA. Read review threads, comments, checks and current affected source. Include pagination and resolved state; do not assume an old comment still applies.
- For a GitHub-only request, use the authorized GitHub connector. Do not switch to CLI, request CLI installation/authentication or infer permission to run shell commands. If required reads or writes are unavailable, report the exact gap.
- For authorized CLI work only, verify `gh auth status` and use the bundled `scripts/fetch_comments.py` to inspect comments and review threads. Request login only if this route is allowed and authentication is actually missing. Respect the host's approval and network rules.
- Read-only review does not authorize fixes, CI reruns, thread resolution or publication.

## 2) Validate findings and scope

- Summarize actionable comments with the affected code, actual failure or risk, and proposed focused fix. Verify technical validity against the current revision; don't implement a review suggestion blindly.
- If the user already authorized all confirmed findings or named comments, reuse that scope; ask only about unresolved choices or requested scope expansion. Do not force a second approval or plan when the existing authorization covers the fix.
- For a failed/missing/weak test, coverage or acceptance-evidence gap, or behavior/contract change, resolve the verified qualified `development-workflow:test-engineering` source. Reuse the current plan and DoneWhen; complete affected Design before edits and Trace on the exact candidate after authorized checks/review. For test-only scope, do not infer production edits. Missing required source/evidence keeps the affected gate open.
- Preserve the original failure, test discovery, independent oracle and assertions. Never weaken or skip tests merely to satisfy a comment. A proven infrastructure-only failure may be N/A for the repair, but absent required test execution is not PASS.

## 3) Apply authorized fixes and verify

- Fix confirmed, authorized findings on the same PR branch; keep unrelated changes intact. Do not open a second PR or a second lifecycle.
- Obtain current affected checks and review evidence using the selected route. For test-related changes, reconcile all affected requirement IDs through Trace before acceptance. A green unrelated suite, stale run or a reviewer comment alone is not proof.
- Recheck actual PR head and thread state. Reply or resolve only when authorized and supported by current evidence; do not resolve a thread just because a patch was written. Commit, push, merge and other external effects require the applicable authorization.
- If mandatory verification is unavailable, report it as open; never claim an unobserved review or fix succeeded.
