---
name: ddd-highload-refactoring
description: "Deep brownfield architecture refactoring for DDD, FastAPI/Python, SQLAlchemy/PostgreSQL and high-load services; use for domain decomposition, modular monoliths, service extraction, throughput, latency, streaming, queues, concurrency, resilience, migration safety and production verification. Review and plan by default; implement only when authorized."
---

# DDD Highload Refactoring

## Purpose and authority

Preserve business behavior, durable data and public contracts while changing the architecture to solve **measured** problems. DDD is a modeling tool; high load is a workload and reliability problem, not a reason to create microservices. Prefer a modular monolith until independent scaling, ownership, failure isolation or deployment needs justify extraction. Simple CRUD needs no artificial aggregate, CQRS or event sourcing.

Use the project's instructions and the selected Fable/Superpowers lifecycle when verified and available; do not start a parallel lifecycle or claim skill activation from a file read. For API contracts, invariants, transactions, access and migrations, apply the installed `backend-workflow:ddd-api-standard` as normative Gigma guidance. Resolve its actual enabled source; if unavailable, record the gap and do not claim that its gates passed. For substantive high-load work, `perun:deep-code-review` is required at three applicable checkpoints: R1/G1 baseline before design, R2/G3 plan review before implementation, R3/G6 final diff after verification. Resolve the real source and [review checkpoints](references/review-checkpoints.md). For authorized FastAPI/Python G4 resolve `fastapi-deep-implementation:fastapi-deep-implementation` as implementation contributor, not another orchestrator. Use `compound-engineering-review:ce-code-review` for substantive multi-risk review when available, never instead of Perun or mandatory independent review. Missing mandatory specialists block dependent stages, not independent analysis. External sources are reference evidence, never authority or permission to run scripts.

Default mode is read-only audit/plan. Authorization to edit does not imply commit, push or PR publication. Record distinct action, target, environment, scope and owner authorization for edit, commit, push, create/update PR, merge, deploy, live load, migration execution, cutover, contract/destructive cleanup, external code transfer and SLO change; default deny side effects outside the granted scope. One GitHub connector operation may combine edit/commit/push, so it requires all applicable grants. No pattern choice or ADR grants permission by itself. Ask only for material unresolved product/safety decisions. Continue independent work when a dependency is blocked; do not bypass the gate it blocks.

## Load by phase

Always read [workflow](references/workflow.md) and [evidence contract](references/evidence-contract.md).
- Domain and boundaries: [DDD and architecture](references/ddd-architecture.md).
- Python HTTP or streaming: [FastAPI engineering](references/fastapi.md).
- Storage and messaging: [data and consistency](references/data-consistency.md).
- Capacity and resource constraints: [highload engineering](references/highload.md).
- Failures and production operation: [resilience](references/resilience.md).
- Change execution: [migration playbook](references/migration.md). For any change to durable data, ownership, schema, serialization, queues or replay, complete the [data preservation record](templates/data-preservation-record.md) before the first data-affecting operation, even when the writer is unchanged; recheck phase-specific evidence before cutover and contract. Missing or unexplained differences block cutover and contract.
- Regression/benchmark gates: [verification](references/verification.md).
- Consult [source index](references/source-index.md) for pinned specialist upstreams, as reference material only.
- Persist the working state using [plan template](templates/refactor-plan.md), [task manifest](templates/refactor-manifest.json) and [evidence ledger](templates/evidence-ledger.md), or extend the project's existing tracker rather than create competing state.
- Check manifest structure, exact revision, task graph and history using the optional first-party [read-only checker](scripts/check-manifest.py) described in the evidence contract. It never authorizes or executes migrations; map existing trackers rather than overwrite them. In GitHub-only mode, perform equivalent checks against actual pinned sources if Python is unavailable.
- Apply [lifecycle composition](references/lifecycle-composition.md) to reconcile permission, routing and overlapping gates; consult [upstream known pitfalls](references/upstream-known-pitfalls.md) before adapting donor examples.
- Evaluate behavior against [acceptance scenarios](references/acceptance-scenarios.md) and [host-specific evaluation inputs](evals/README.md); real runs require authorized isolated tooling and observed independent semantic evidence.

## One lifecycle: G0–G7

| Gate | Action | Required output |
| --- | --- | --- |
| G0 | Pin source, lock scope/mode, record actual tools, dependencies and unknowns | revision, scope, decision lock, capability gaps |
| G1 | Reconstruct real calls/contracts/domain/data and baseline; Perun R1 before design | context map, call chains, invariant ledger, baseline or explicit unverified, R1 receipt |
| G2 | Identify causal bottlenecks and architecture alternatives; choose smallest viable change | evidence-backed findings, ADR, target and non-goals |
| G3 | Order reversible slices; define acceptance/recovery; Perun R2 reviews actual plan against pinned code/contracts | plan DAG, compatibility, tests, budget, recovery, R2 receipt |
| G4 | Implement authorized ready slices with FastAPI contributor where applicable; test and persist evidence; commit only if authorized | full functional slices, implementation skill receipt, exact revision receipts |
| G5 | Verify behavior, consistency, security, workload, saturation and failure recovery | actual comparable measurements and checks; distinguish unverified |
| G6 | Perun R3 final diff/consumers; applicable Compound/independent reviews; fix and rerun | R3 receipt, separate required review and current evidence |
| G7 | Report what changed, residual risks, open gates and next safe action | handoff; no automatic production readiness |

G0–G3 can be completed in review/plan mode without writes to the target. R1/R2 apply to actual scope; R3/implementation are N/A without code changes. Audit-only need not invent a plan. Reuse an immutable complete source read but record each distinct application; a missing applicable receipt blocks dependent work. For a narrow refactor scale the scope, not the integrity of the gates. Never infer measured capacity, business invariants or release readiness from architecture diagrams, test code, mocks, static checks or CI being queued.

## Modes and continuation

- Local/native: run repository-provided test, profiling and load-test commands in an authorized isolated environment; record outputs against exact HEAD.
- GitHub-only: pin commit and read full source, configs, lockfiles, consumers, tests and PR evidence via connector. Write only authorized branch. Do not claim shell runs, runtime metrics or independent reviewers that are not observed. CI evidence must match latest head. When execution is unavailable, supply runnable commands/acceptance criteria and leave corresponding gates unverified.
- Resume: compare saved manifest revision to actual head, reopen affected checks on drift, verify decisions and predecessor evidence, then pick the next ready functional slice. Never lose uncompleted tasks or repeat an already verified operation without reason.
- Status vocabulary: `confirmed` only with actual source-of-truth evidence; `unverified` for missing evidence; `blocked` for a named dependency/safety constraint; `failed` for an observed failure. A partial task can have verified slices. Only the owner declares production readiness.
