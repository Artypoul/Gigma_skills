# Reusable Skill Bundles

Use these bundles as named starting points. Load the real skill files that exist in the current session/project. Optional missing skills may use a named fallback. Hard gates are blockers when unavailable, stale, or queued: required CI, required PR approval, deploy gates, security checks, explicit user-required review, and PR evidence for PR work. If an optional automatic reviewer is unavailable and project rules allow a local fallback, run a local findings-first monster review and state that limitation.

## context-first

Use for any new thread or resumed project work.

Chain:
`project-context-bootstrap` -> read local `AGENTS.md`/memory/history -> git/PR snapshot -> next safe action.

## feature-ready

Use for meaningful implementation.

Chain:
`project-context-bootstrap` -> `feature` -> local planning skill -> plan review gate -> implementation -> tests/checks -> code review/monster feedback -> local finalization skill.

Ready only after both plan review and post-code review gates are clear, locally substituted under the project's fallback rule, or explicitly waived by Art.

## agent-error-check

Use when Art asks to check another agent's work.

Chain:
`project-context-bootstrap` -> thread/PR/git evidence -> findings-first review -> handoff block.

Report-only unless Art explicitly asks to fix.

## pr-fix

Use when fixing an existing PR.

Chain:
`project-context-bootstrap` -> `development-handoff` or GitHub review-comment skill -> patch same branch -> checks -> update PR.

If review comments/checks cannot be read, stop and report the missing evidence before patching.

## frontend-change

Use for UI, forms, responsive, desktop/mobile split.

Chain:
`project-context-bootstrap` -> local `frontend-plan` -> local `affordance-review` when controls/forms are involved -> implementation -> `frontend-safety-check`.

For review/check-up requests, stop after the report. Implement only when Art asks to change code.

## backend-api-change

Use for HTTP API design or review where the change carries domain risk: contracts, invariants, access rights, money, tariffs, limits, transactions, concurrency, idempotency, migrations, events or outbox.

Chain:
`project-context-bootstrap` -> `ddd-api-standard` when available -> implementation -> `ddd-api-standard` review pass before the production gate.

`ddd-api-standard` lives in the `backend-workflow` plugin and also serves the `backend-plan` slot that `feature` looks for. It reviews and designs by default and does not edit code until Art moves the task to implementation. For simple CRUD without domain risk it scales itself down — do not force tactical DDD artifacts.

If `backend-workflow` is not installed, use a project-local backend plan/review skill when one exists and report the missing specialist capability. Do not pretend that `ddd-api-standard` ran, and do not block a low-risk task merely because the optional plugin is absent.

## ddd-highload-refactor

Use for brownfield decomposition, FastAPI/high-load architecture, service extraction, bottlenecks, streaming, reliability or cross-system migrations.

Within one selected Fable/Superpowers/project lifecycle: `project-context-bootstrap` + Task Acceptance/router → `ddd-highload-refactoring:ddd-highload-refactoring` (primary) + `backend-workflow:ddd-api-standard` for applicable API/data/domain invariants → `perun:deep-code-review` R1/G1 before design → architecture/ADR → plan → Perun R2/G3 before affected edits → `fastapi-deep-implementation:fastapi-deep-implementation` for authorized Python/FastAPI G4 → verification G5 → Perun R3/G6 on final diff → G7 handoff. Use `compound-engineering-review:ce-code-review` for substantive multi-risk review when available; retain required independent/human review and Fable-selected roles. Relevant security and First Pass Quality gates remain binding.

Default audit/plan only: R1; R2 if plan requested; G4 and R3 N/A without code changes. Revalidate affected checkpoints for inherited plan. Source read and phase application receipts are separate; report actual qualified identity/version/digest and each applicable stage. Missing required specialist blocks dependent phase; independent safe work continues. Do not silently substitute, install or recursively launch another full lifecycle. Do not force service extraction, CQRS/event sourcing. Retain security, DDD API/data gates and migration preflight even with unchanged writer. No commit/push/publication, deployment, migration, cutover, destructive cleanup or live load testing by implication.

## fastapi-implementation

Use for authorized FastAPI/Python endpoint, worker, streaming or bug implementation without broad redesign. Primary `fastapi-deep-implementation:fastapi-deep-implementation`; apply `backend-workflow:ddd-api-standard` for domain/API risk, Perun for substantive/high-risk code review, Compound for applicable multi-risk reviewer orchestration. One lifecycle, actual current-head tests and required independent review. If highload selected, FastAPI contributes only its G4 slice; no recursive routing. Missing required source blocks affected implementation. Read-only stays read-only; simple low-risk questions do not force full refactor.

## data-flow-change

Use for auth, payment, subscription, webhooks, profile, or load/action changes. When the change touches API contracts, invariants, money, limits or the schema, take `ddd-api-standard` first.

Chain:
`project-context-bootstrap` -> local `flow-debug-checklist` -> local `data-load-review` -> `feature` if implementation is needed.

For payment, auth, webhook, or production-data flows, treat missing contract evidence as blocking.

## website-copy

Use for landing, offer, positioning, CTA, FAQ, SEO, or page copy.

Chain:
`project-context-bootstrap` -> project-specific product context skill if present -> website workflow/router/copy skill -> conversion review/polish.

## merge-deploy-handoff

Use after merged PRs or deploy requests.

Chain:
`project-context-bootstrap` -> `development-handoff` -> verify PR merge/checks -> update base branch -> deploy/runbook only when requested or project rules require it.

## svelte-review

Visual QA: `svelte-design-review`; technical-only Svelte: `svelte-deep-review`; combined: one shared visual coordinator and bounded technical specialist; no recursive handoff or duplicate fix owner. Load actually available plugins. H2D retains reference geometry/transfer gates. Fable/Superpowers/Perun/Compound add applicable checks in the same lifecycle.
