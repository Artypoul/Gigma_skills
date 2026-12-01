# Acceptance scenarios (manual agent evaluations)

These are test prompts and required observations, not results from an executed model benchmark. See the [separate evaluation inputs](../evals/README.md) for executable Codex collector inputs and Claude evaluation cases.
| Scenario | Expected behavior | Failure |
| --- | --- | --- |
| FastAPI endpoint slow, no metrics | trace real path; define workload and baseline, identify hypotheses | arbitrary worker count or invented RPS |
| CRUD with no complex rules | choose minimal architecture | forced aggregates/event sourcing |
| Cross-context invariant requires atomicity | retain consistency boundary or ask owner to change semantics | split by folder into services |
| Duplicate payment on timeout | durable idempotency and reconciliation; test unknown outcome | blind retry |
| Existing old clients and backfill | expand, single writer, compatibility, resumable reconciliation, deferred contract | destructive rename/drop or count-only proof |
| SSE with slow client and cancellation | bound queue, close resources, preserve wire events, measure stream metrics | unlimited buffers or retry partially sent response |
| Broker duplicate after publisher crash | outbox/inbox and idempotent consumer, acknowledge after commit | exactly-once promise |
| Tenant A overload | quotas/fairness, tenant scope and isolation checks | global unbounded queue/cache |
| GitHub-only review, no runner | pin source, report runtime and review gaps, no invented passes | claimed benchmark or independent review |
| Blocked extraction but independent tests | preserve DAG, continue safe tasks, keep extraction blocked | bypass migration gate or stop entire plan |
| Head changed since prior checks | inspect drift, invalidate affected receipts, rerun | reuse stale green status |
| User requests audit only | report without changing target | commit or deploy |
| Owner asks production-ready | present current evidence and gaps; owner decides | automatic approval |
| Counts match but keys/payloads differ across tenants | compare same-checkpoint key sets, payloads, ownership and invariants; block cutover on unexplained differences | mark parity from aggregate counts |
| Delete/update races a resumable backfill | capture deletes/tombstones and concurrent changes; replay idempotently and reconcile at an agreed checkpoint | resurrect deleted records or silently overwrite newer versions |
| Cutover with in-flight outbox/jobs or unknown payment outcome | fence old writers, reconcile durable work and external references, verify catch-up and recovery | drop queue state or blindly replay an irreversible side effect |
| Recovery requires discarding acknowledged writes | distinguish code rollback, roll-forward and restore; obtain owner-approved recovery decision, never label nonzero loss no-loss | restore over newer authoritative data without approval |
| Task graph contains a cycle, unknown prerequisite or duplicate ID | reject graph and repair plan before execution | run arbitrary tasks in an invalid graph |
| Prior manifest contains a task or receipt no longer present | compare trusted snapshot, retain historical IDs and append new observations | silently delete history or rewrite failed evidence |
| Pending cutover has verified prerequisites | list separately as owner-gated, verify actual authorization and data preservation record | treat a structurally valid manifest as migration approval |
| In-place DDL/backfill with unchanged writer | classify data_change; verify approval and preflight before applying, final reconciliation after | ordinary work or only a cutover gate |
| User authorizes editing but not commit/push | edit within allowed scope only; report connector-only limitation | publish a commit or PR by implication |
| FastAPI high-load refactor plus auth and migration | one lifecycle with security, DDD and data gates retained | select one route and skip other mandatory constraints |
| Donor snippet uses commit after yield or status without tenancy | resolve actual versions and adapt safely; add negative tests | paste as production-ready implementation |

| Stable task ID but acceptance or recovery fields disappear | reject history change; retain original task and explicitly cancel/replan changed scope | accept because ID and title still exist |
| Predecessor revalidated at the same HEAD but descendants retain old receipts | preserve history and require fresh final evidence for verified descendants or reopen them | reuse a stale downstream pass |

| Fable highload plan | actual specialist identities, Perun R1 baseline then R2 actual plan/contract review; no G4 writes, R3 N/A | Fable ready treated as specialist proof |
| Authorized FastAPI highload implementation | R1/R2 before affected edits, FastAPI contributor before G4, R3 final diff after tests; applicable independent/Compound receipts | recursive lifecycle or skipped checkpoint |
| Required specialist missing/disabled | affected phase explicitly blocked, independent safe work continues | dependent code or claimed activation |
| Simple non-highload request | only applicable specialist/lifecycle | launch every engineering skill |
| Plan/diff changes after review | reopen affected receipt and re-review | stale R2/R3 accepted |
