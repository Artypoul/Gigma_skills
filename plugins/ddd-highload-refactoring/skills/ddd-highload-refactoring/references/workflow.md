# Brownfield architecture refactoring workflow

## G0 — scope and immutable snapshot
Identify repository, branch and head SHA, source of project policy, versions from lockfiles/runtime, actual deployment shape, DB/queue/cache/proxy dependencies, migration history, public clients, traffic/SLO sources, and permissions. Record mode (audit, plan, implement), allowed writes and excluded changes. Record explicit decisions that must not drift: route paths, event versions, data ownership, tenancy, auth, billing, ordering, external API behavior and rollback obligations. Unknowns are not assumptions. Do not change production traffic or data during discovery.

## G1 — reconstruct behavior before proposing folders
Inventory routes, workers, schedulers, handlers, streaming paths, models, SQL, caches, third-party calls and callers. Trace at least every changed/high-risk entrypoint end-to-end: authentication/tenant identity -> command/query -> transaction -> state transition -> message/outbox -> consumer -> observable result. Identify implicit guarantees (retry, ordering, timeouts, cancellation, duplicate prevention, visibility). Collect actual schema and constraints if authorized; migrations in Git are intent, not live truth.
Map context boundaries, dependency graph including data, synchronous call chains and fan-out. Record owner of every mutable entity and aggregate invariant. Distinguish shared libraries from shared domain state and physical deployment. Identify sync and async bottlenecks with actual metrics or label hypotheses.
Capture baseline: characterization tests for observable responses, side effects, errors, streaming event order, tenant isolation; query and resource measurements on representative workload. A missing baseline blocks performance improvement claims, not necessarily safe code-only analysis.

## G2 — findings and alternatives
For each finding: ID, severity, file:line and trace, business impact, evidence vs hypothesis, reproducibility, proposed options, validation and risks. Rank correctness/data/security ahead of throughput optimization. Separate duplicate business logic from intentional duplication across bounded contexts.
Consider: local simplification, explicit ports, modular monolith, vertical slices, queueing/offload, read model, separate deployment. For each compare consistency, call count, latency, scaling unit, deploy coupling, data migration, operational burden, failure modes, ownership and measurable benefit. Prefer least costly solution that satisfies requirements. Record rejected options and conditions to revisit.
Choose explicit ADR; do not turn every dependency into an interface or use generic repository abstractions over SQL without need.

## G3 — dependency-aware plan
Create functional slices including producer/consumer integration, migration compatibility, tests and verification. Avoid task division solely by layer/file count. Every slice states dependencies, scope, expected behavior, data write ownership before/after, acceptance, negative tests, failure/recovery and evidence. Freeze agreed product contracts; track exceptions separately. Use expand/migrate/contract and a single writer when ownership changes. Identify irreversible changes as explicit owner decisions.
Use the manifest DAG: ready = pending plus all prerequisite tasks confirmed at compatible revisions. Blocked branch does not stop independent safe branches. Mark skipped only when owner cancels or scope excludes it. Do not mark done merely because code exists. Persist plan and evidence after each material change.

## G4–G6 — implement and review in vertical slices
Add characterization/contract tests first where feasible. Make a change in a single reversible slice; use real database/broker integration when relevant; run targeted and impacted regression checks. Preserve external behavior unless change is explicitly approved. Move callers, remove obsolete implementation only after compatibility window and verification; avoid permanent wrappers or dual sources of truth. Keep changes and receipts in the same branch; no merge/deploy by implication.
After each slice, compare planned versus actual files, trace actual consumers, record revision and check outcomes. On failure, isolate root cause, fix or roll back only own change, preserve evidence and continue unrelated safe tasks. On head drift re-read changed contracts and invalidate dependent evidence.
Review final diff in architectural, domain/data, async/capacity, security and operations roles. An independent reviewer requires actual separate execution, not a label. If unavailable, explicitly perform self-review with those lenses. Fix verified defects, rerun affected checks after the last edit.

## G7 — handoff
State deliverables, data migration state, ownership, compatibility windows, current revision, baseline vs final results (with conditions), blocked/unverified checks and exact next actions. No production-ready claim without actual owner decision and required gates. If no runtime is available, distinguish code/plan completion from live behavior, capacity and cutover readiness.
