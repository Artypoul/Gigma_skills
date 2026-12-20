---
name: development-pipeline
description: "Carry a code fix through focused testing, build, review and verification of the delivered revision. Use for multi-step fixes, «дочини и проверь», «пушь в этот PR», «продолжай после прерывания», «всё закоммичено?» and «можно мерджить?». Reconcile partial results and distinguish local trial, merge and release readiness. Keep status-only requests read-only."
---

# Development Pipeline

Work inside the project's existing lifecycle, plan and acceptance criteria. Use the existing handoff, test-engineering, review and finalization rules. Do not start a parallel controller or create a new state file. Keep project constraints on archives, services, published artifacts and supported launchers.

## Recover the exact task

1. Read the latest user objective, accepted decisions, boundaries and outstanding actions. Separate diagnosis, fixes, local execution, commit, push, PR creation, merge and release. A status question does not authorize the next operation. Preserve previously granted authority within its scope.
2. Check the actual working tree including untracked paths, current branch, base, remote head, PR state, review threads, required checks and active jobs before editing. For an existing PR, confirm its branch before applying the fix. Keep unrelated changes intact. Identify blockers already reported in review while planning the first change.
3. Reconcile after interruption, compaction, branch movement or a follow-up question. Record the last confirmed step, local changes or commit, verified remote SHA, active run IDs and next pending action in the existing task record. Inspect remote state before repeating an ambiguous push or dispatch. If the branch moved, review the new diff and invalidate affected evidence. Do not assume an interrupted operation failed.
4. Keep a side investigation separate from accepted work. If the user still wants a verified change delivered and has authorized the next step, finish it before exploring alternatives unless the new request changes safety, correctness or priority. State which action remains pending if interrupted.

## Keep the feedback loop short

- Find the first failing step. Use ci-infrastructure for blocked jobs, runner setup or contention. For behavior and test changes, perform test-engineering Design and Trace within the existing plan. Reproduce the smallest observable failure, repair the cause and rerun that case plus affected neighbors. Check a targeted filter actually selected and ran the intended case.
- For timing issues, compare the base and candidate on the same runner, input, cache state, worker count and measurement boundaries. Alternate versions for repeated samples when needed. Report first attempts, spread, units, thresholds and retries. A failing base alone does not exclude additional regression. Separate application startup, first visible response, main-thread work and total duration.
- Reuse compatible build outputs during iteration. Check source and generated inputs, lockfile, toolchain, profile, platform and configuration. Rebuild stale dependencies, isolate parallel worktrees and reserve clean builds for required verification or uncertain inputs. A cached build does not certify a later candidate.
- Run the smallest useful check during diagnosis. Preserve required full phases, platform coverage, hooks, benchmarks and snapshots for acceptance. Avoid repeating a passing check on identical inputs without a project requirement or new reason. Do not weaken assertions, change thresholds or hide failures with retries.

## Verify the delivered result

Before any authorized publication, inspect the complete outgoing diff and stage only intended paths. Confirm checks, current reviews and documentation. After a push, verify the remote SHA and PR head, re-read new comments and match each required result to its event, actual source checkout and attempt. Distinguish a tested merge revision from the branch tip. A local patch, a previous green SHA or an unrelated successful workflow is insufficient evidence for the current PR.

For the requested decision, use the relevant rows below. Keep unknown, pending, skipped, cancelled and failed outcomes distinct. Reuse the project's required handoff format.

| Decision | Evidence to state |
| --- | --- |
| Local trial | Identify the tested build, platform, startup and relevant smoke scenario. Mention missing runtime verification. |
| Merge | Confirm the current candidate, required checks, mandatory reviews, branch policy and unresolved blockers. |
| Release | Verify the actual release artifact, platform checks, signing and delivery prerequisites required by the project. Separate readiness from authorization to publish. |

Answer briefly in the user's language. Lead with the decision, then give local versus remote state, checks actually run, first failure and remaining action. Give run links reachable from the operator's environment where possible. Continue authorized work unless blocked. Never turn a readiness question into a merge or deployment.
