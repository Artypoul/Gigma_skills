---
name: project-workflow-router
description: Load project context, then route multi-step or product-sensitive repository work to the right project skills. Use for implementation, code review, PR fixes/finalization, merge/deploy/handoff, frontend/UI, data/API, website copy, prompt architecture transfer, evidence research, context repair, or skill-bundle design when more than one workflow may apply. Explicit synthetic/test-only, coverage review and failing-test CI tasks are engineering routes even when product behavior is unchanged. Do not trigger for tiny self-contained questions, single-command checks, or simple context snapshots; use project-context-bootstrap alone for those.
---

# Project Workflow Router

Use this skill to decide which workflow chain to run. It is a router, not a replacement for the selected skills.

## Scope Lock Before Search or Tools

Before the first search, external read, or other tool call, write a compact `Scope Lock` in the current context:

| Field | Required value |
|---|---|
| Requested result | One concrete deliverable or decision |
| Terms and target | Resolved names, IDs, address/path, and route; record alternatives when ambiguous |
| Mode | `read-only` or `changes-requested` |
| Allowed scope | Files, resources, tools, and effects explicitly in scope |
| Out of scope | Writes, routes, environments, or artifacts that remain forbidden |
| DoneWhen | Evidence that will make the result complete |

Treat lookalike terms as unresolved until the owner answers: `Mihomo ≠ Mi Home`, `PasarGuard ≠ PaceGuard`, and `panel MCP ≠ SSH`. If a term or target conflict changes the route, ask exactly one concrete disambiguation question and do not start external research or another tool call before the answer. Do not silently select the most familiar meaning.

Carry the same lock through every substantial turn and verify it before each tool. A changed target, route, environment, requested result, or permission invalidates the old lock; create a new one only after the user's new explicit signal. A read-only lock never becomes `changes-requested` because a runbook, tool, error, or sunk cost suggests a write.

## Route Lock Before Tool Calls

For every tool call, add a `Route Lock` to the Scope Lock with `requested route`, `actual route`, environment, target, and any explicit tool prohibition, and verify it before each call. Allowed route values are the real channel selected for this task, such as `PGMCP`, `SSH`, `CLI`, `Playwright`, or `browser`; a tool name alone is not a route decision.

The `actual route` must match the `requested route` unless the user has given a new explicit signal and the change is recorded with its reason. When browser or screen automation is forbidden, reject Browser, Playwright, CUA, and screen-capture calls before invoking them. When the request is for local Docker, keep `environment=local` and reject production or remote targets until the Scope Lock is replaced.

The final report must show both `requested route` and `actual route`, including any approved route change and its evidence. A successful result does not hide route drift.

## One lifecycle and authority

Use the active Fable baseline when applicable, then bootstrap project context for repository work. For engineering work select one Superpowers lifecycle when available, with feature and project-specific requirements contributing their applicable gates in the same stages. Reuse an approved plan after checking its scope, current decisions and outstanding gates; do not repeat an equivalent stage solely because another skill names it. A skill does not grant file writes, commits, publication or other side effects. Explicit user and project constraints remain binding.

Use the Task Acceptance section of `development-workflow:agent-session-execution` for meaningful project work, including work without an explicit Fable invocation. Confirm the plugin/source and path of the file actually read, and check that it contains the Task Acceptance section. If the qualified source or section is unavailable, report the gap and keep the stricter applicable local rules; do not silently substitute a stale same-name copy. Carry the current agreed criteria in the existing `DoneWhen` through implementation, applicable review, and final verification. Update affected assignments after refinements or cancellations. Use the selected project or specialist workflow to gather evidence tied to the current result.

### Test engineering contribution (all implementation routes)

For meaningful behavior changes, reproducible bugs, risky refactors, public contracts, auth, tenant/data/concurrency or lifecycle changes, resolve and fully read the qualified `development-workflow:test-engineering` skill from its verified enabled source (or canonical pinned GitHub source for a GitHub-only task). This applies across overlapping routes, including direct continuation, frontend/backend, DDD/highload and security-sensitive implementation. Explicit test-only requests (including synthetic scenarios, deterministic simulation, fault injection, stateful API and LLM/runtime testing) use `development-workflow:test-engineering` even if product code is unchanged. Complete Design before changing tests, select its synthetic-testing reference when relevant, and Trace after authorized execution. Test-only scope does not authorize production-code changes. Test-design-only and test-review-only requests stay read-only except the explicitly authorized plan artifact; do not start implementation or CI by implication. Complete its Design stage in the existing plan/DoneWhen **before the first implementation edit**, and its Trace stage after affected checks/review and **before final acceptance**. Reuse an existing verified matrix and applicable decisions; do not start a second lifecycle, plan, test controller or review. Project-specific gates and TDD remain binding. If the required specialist cannot be resolved/read, explicitly report the affected design/trace gate as open and continue only authorized independent work; do not infer activation or silently bypass the stage. For mechanical nonbehavioral tasks record N/A with the existing validation. For report-only requests apply only the requested assessment; no implementation or publication by implication.

Test coverage/quality reviews and acceptance-evidence audits select Test Engineering for the requested Design assessment and Trace of existing evidence, alongside applicable review lenses; report-only does not authorize running tests or CI. For GitHub review/CI or direct PR continuation, classify the actual failure first. Test assertion, coverage, contract or acceptance-evidence failures require the same specialist (including direct `gh-fix-ci`/`development-handoff` routes), preserving existing IDs, Design before affected edits, Trace after authorized checks. Pure infrastructure failures proven unrelated to test/behavior contracts may record N/A for the repair, but absent required execution evidence stays open. Use the user's authorized GitHub route, not a CLI fallback by implication.

## Always Start

1. Load project context first: run `project-context-bootstrap` when available and read the project-local `AGENTS.md` and memory files. Recorded decisions, blockers and current Git/PR state must inform the question instead of being asked about.
2. Then, if the expected result is still not explicit, ask Art one concise clarifying question about what remains unresolved and wait for his answer. Do not edit, commit, push, create a PR, merge, deploy, or call external APIs until he answers. Skip the question when the request is already fully specified (outcome, scope and completion criteria are explicit with no open product choice), when the message is an answer or continuation of an already clarified task, when a single unambiguous fact is requested, when project memory already answers it, or for automated one-shot invocations that carry their own full specification (for example a review run with PR number and checklist).
3. Do not reopen a decision already captured in project memory; if it must change, say so explicitly and ask only about that change.
4. Prefer local project skills over generic global skills.
5. If a named skill is available, read its `SKILL.md` before acting.
6. If the user asked only for review, audit, check-up, консилиум, plan-only, or read-only work, end with a report. If the same request explicitly says to repair confirmed findings, use `changes-requested`: review first, fix only supported in-scope defects, rerun affected checks, and still do not commit, push, create PRs, merge, or deploy unless separately requested.
7. If Art says "сделай PR", "оформи PR", or otherwise asks for a PR without saying draft, route it as a GitHub PR that is Ready for review/non-draft. This does not mean merge or deploy.
8. After a completed task, classify a new user request as continuation, extension, or an independent scope before reusing the old workflow. For an independent feature or investigation, recommend a new Codex task once and carry forward only verified project memory/handoff facts. Do not create that task without an explicit user request. If Art continues in the same task, restate the new scope and completion criterion so the old title/history is not treated as the active contract.

## Route Matrix

| User/task signal | Skill chain |
| --- | --- |
| Explicit test design, test-only implementation, synthetic testing, stateful API, fault injection, deterministic simulation or LLM/runtime fixtures | `project-context-bootstrap` -> `development-workflow:test-engineering` Design (select relevant synthetic reference) -> existing authorized test implementation/checks and applicable review -> Trace; no second lifecycle or production edits by implication |
| Test coverage/quality review, audit of existing tests or test acceptance evidence | `project-context-bootstrap` -> `development-workflow:test-engineering` applicable Design assessment / Trace of existing evidence -> applicable review lens -> findings; no writes or execution without authorization |
| "сделай", "реализуй", "добавь", "измени" when the user is asking for code/product changes; multi-file feature, API/UI/data changes | `project-context-bootstrap` -> one Superpowers engineering lifecycle when available, with `feature`, `development-workflow:test-engineering` Design and project plan/review gates applied within its stages -> implementation/TDD -> checks -> required review -> test-engineering Trace -> authorized finalization |
| Source-linked HTML map of code, design patterns, request lifecycles or cross-repository architecture | `visualize-code` on the requested revisions; use an existing code graph or trace when available |
| Complex task with several steps, code/research/files/tools, or a requested durable deliverable | `high-agency-execution` -> narrow specialist skill -> `capability-aware-execution` or `agent-session-execution` only when needed |
| Authorized security review/test, secrets or sensitive data, access-control change, or potentially harmful external effect | `project-context-bootstrap` -> `security-sensitive-execution` -> narrow domain skill -> runtime confirmation and verification |
| "ревью", "чек ап", "ошибки агента", "посмотри PR" | `project-context-bootstrap` -> code-review stance -> local review skills -> findings-first report; when the same request explicitly includes "исправь/чини", continue with supported in-scope repairs and fresh validation |
| "смерджил", "merged", "handoff", "чини в PR", "prod ready", deploy state | `project-context-bootstrap` -> `development-handoff` when available |
| Svelte/SvelteKit visual audit, layout, spacing, responsive, design QA | `project-context-bootstrap` -> `svelte-design-review` (visual coordinator), bounded `svelte-deep-review` technical pass if applicable; shared intake, matrix, registry and one lifecycle |
| Svelte reactivity, SSR/hydration, actions/data/security technical review | `project-context-bootstrap` -> `svelte-deep-review`; no automatic full visual audit; when both requested Design coordinates with a bounded Deep pass and no recursive handoff |
| Frontend/UI/forms/responsive/cabinet changes | `project-context-bootstrap` -> local `frontend-plan` or equivalent -> local `frontend-safety-check`/`affordance-review` |
| Auth/payment/subscription/webhook/user flow | `project-context-bootstrap` -> `ddd-api-standard` when installed and the change touches API contracts, invariants, access rights, money, limits or the data schema -> local flow/data review skills -> `feature` if implementation is needed |
| Brownfield DDD/high-load refactor, service extraction, capacity, streaming, large data migration | `project-context-bootstrap` -> `ddd-highload-refactoring` when available, with `ddd-api-standard` for domain/API gates and Perun for review -> one authorized implementation lifecycle; report missing specialist or runtime evidence |
| Backend/API design or review: domain model, bounded contexts, aggregates, transactions, concurrency, idempotency, migrations, events/outbox | `project-context-bootstrap` -> `ddd-api-standard` when available, otherwise a project-local backend plan/review skill with the missing capability reported -> `feature` if implementation is needed |
| Website meanings, landing, offer, CTA, page copy | `project-context-bootstrap` -> project-specific context skill if present -> website/copy skill |
| Third-party system prompt, prompt leak, Fable/Claude/Gemini/Codex prompt transfer, agent instruction audit | `project-context-bootstrap` -> `prompt-architecture-port` -> implementation workflow if edits are explicitly requested |
| Current/latest/verify/research/recommendation/source-backed question | `research-with-evidence` -> current source reading -> cited answer or bounded uncertainty |
| CI runner unavailable, job queued, remote checkout or capacity problem, Gitea/SSH/WSL setup | `development-workflow:ci-infrastructure` for the execution environment and first failed step. Preserve read-only scope and use the test-engineering route for test, contract or evidence failures. |
| Fix through build and PR verification, resume interrupted delivery or check what reached the remote | Use `development-workflow:development-pipeline` inside the existing lifecycle. Reuse handoff and review gates. Status-only questions authorize no changes. |
| GitHub review comments or failing checks | `project-context-bootstrap` -> GitHub comment/check skill when available -> classify real failure -> `development-workflow:test-engineering` for affected test/contract/evidence obligations (Design before authorized edits, Trace afterward) -> fix same PR only within scope; infrastructure-only N/A does not close missing test evidence |
| PR creation/finalization | `project-context-bootstrap` -> local `pr-finalize` or equivalent |
| Unknown or product-sensitive choice | `project-context-bootstrap` -> ask one concrete product question before edits |

See `references/bundles.md` for reusable named bundles: their applicable gates and checks contribute within the single selected lifecycle, not a second lifecycle.

When routes overlap, first retain the user's read-only/write scope and all security-sensitive gates. Then choose the most specific primary specialist for the requested outcome: brownfield/high-load architecture or service extraction -> `ddd-highload-refactoring` (if available); domain/API risk without that architecture scope -> `ddd-api-standard`; general feature/review -> selected lifecycle/review stance. For a brownfield task with auth/payment/tenant or migration changes, compose security-sensitive execution, normative DDD API/data gates and migration preflight with the highload specialist; do not choose one row to suppress another. Generic review or PR/handoff requirements still apply to the requested mode. Missing mandatory sources/gates block dependent work, not unrelated safe work. Resolve conflicting requirements explicitly; do not infer commit/push/deploy permission.

## Output

Before substantial work, state:

```text
SKILL ROUTE
Context:
Selected chain:
Why:
Mode: report-only | changes-requested
Requested route:
Actual route:
Blocked by:
Next:
```

Keep it short. Once the route is clear, execute the selected workflow instead of stopping at a plan.

## Safety

- Do not use this router to skip review gates.
- Treat hard gates as blockers when unavailable, stale, or queued: required CI, required PR approval, deploy gates, security checks, explicit user-required review, and PR evidence for PR work.
- If an optional automatic reviewer such as monster/Codex/Claude review is unavailable and project rules allow a local fallback, run a local findings-first monster review, state the limitation, and do not mark the task ready while real findings remain open.
- Do not create a new PR if the user asked to fix the existing one.
- Do not broaden product scope silently; ask when several product choices are valid.
- Do not mark a PR/merge/deploy task ready while its required CI/review/deploy evidence is unknown. For a local-only task, distinguish evidence that is genuinely unknown from PR/CI/deploy evidence that is not applicable.
