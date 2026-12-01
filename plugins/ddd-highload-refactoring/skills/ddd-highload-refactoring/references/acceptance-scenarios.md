# Acceptance scenarios (manual agent evaluations)

These are test prompts and required observations, not results from an executed model benchmark.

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
