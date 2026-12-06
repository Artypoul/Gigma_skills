# Reusable Skill Bundles

Use these bundles as named starting points. Load the real skill files that exist in the current session/project. Optional missing skills may use a named fallback. Hard gates are blockers when unavailable, stale, or queued: required CI, required PR approval, deploy gates, security checks, explicit user-required review, and PR evidence for PR work. If an optional automatic reviewer is unavailable and project rules allow a local fallback, run a local findings-first monster review and state that limitation.

## context-first

Use for any new thread or resumed project work.

Chain:
`project-context-bootstrap` -> read local `AGENTS.md`/memory/history -> git/PR snapshot -> next safe action.

## feature-ready

Use for meaningful implementation.

Chain:
`project-context-bootstrap` -> one selected lifecycle with `feature` and local planning skill -> `development-workflow:test-engineering` Design in the same plan/DoneWhen -> plan review gate -> implementation/TDD -> tests/checks -> code review/monster feedback -> test-engineering Trace -> local finalization skill.

This Design/Trace contribution also applies to meaningful implementation using the other bundles below (including security, frontend, backend, and highload), without a second plan or review. Reuse already verified applicable stages; for mechanical nonbehavioral work record N/A and the existing validator. If the specialist is required but unavailable, keep the affected stage open rather than silently bypassing it.

Ready only after both plan review and post-code review gates are clear, locally substituted under the project's fallback rule, or explicitly waived by Art.

## synthetic-test-design

Use for explicit synthetic scenarios, test-only implementation, deterministic simulation, stateful API, fault injection and LLM/runtime fixtures, including existing behavior. Explicit test-only requests (including synthetic scenarios, deterministic simulation, fault injection, stateful API and LLM/runtime testing) use `development-workflow:test-engineering` even if product code is unchanged.

Chain: `project-context-bootstrap` -> qualified Test Engineering Design and applicable synthetic-testing reference -> existing authorized test implementation/checks and review -> Trace in the same DoneWhen. Test-design-only and test-review-only remain read-only except an explicitly authorized plan artifact. Existing behavior tests do not authorize changing product code. Reuse feature-ready and other bundles' gates if they apply; do not create a second plan, runner or gate.

## test-evidence-review

Use for coverage/quality review, existing test audit, or verification of acceptance based on test/CI evidence. `project-context-bootstrap` -> `development-workflow:test-engineering` (applicable Design assessment and Trace of existing evidence) -> relevant review lenses -> report. No new tests, commands, CI or writes by implication. If the owner authorizes a repair, retain the same criterion IDs and reopen only affected Design/Trace obligations.

## agent-error-check

Use when Art asks to check another agent's work.

Chain:
`project-context-bootstrap` -> thread/PR/git evidence -> findings-first review -> handoff block.

Report-only unless Art explicitly asks to fix.

## pr-fix

Use when fixing an existing PR.

Chain:
`project-context-bootstrap` -> `development-handoff` or GitHub review-comment/check skill -> classify failures using actual checkout/log evidence -> `development-workflow:test-engineering` for affected test, behavior, coverage or acceptance-evidence obligations (Design before edits, Trace after checks) -> authorized patch same branch -> checks -> update PR. A proven infrastructure-only failure may be N/A for the repair, but not a pass for tests that did not execute.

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

Use for brownfield domain decomposition, FastAPI/high-load architecture, service extraction, performance bottlenecks, streaming, reliability or cross-system migrations.

Chain:
`project-context-bootstrap` -> `ddd-highload-refactoring` when available (composes `ddd-api-standard` for API/data invariants) -> one selected implementation lifecycle if authorized -> actual correctness/capacity/recovery evidence -> `deep-code-review` (Perun) when available -> handoff.

Default audit/plan only. Do not force service extraction, CQRS or event sourcing; keep runtime/CI checks unverified when unavailable. For overlapping auth, tenant, payment or migration tasks retain security-sensitive execution and DDD API/data gates inside this lifecycle; see the highload specialist's lifecycle-composition reference when installed. Preflight is mandatory before any data-affecting operation, even under an unchanged writer. No commit/push/publication, deployment, migration, cutover, destructive cleanup or live load testing by implication.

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
