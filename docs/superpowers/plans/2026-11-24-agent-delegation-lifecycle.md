# Agent delegation lifecycle

## Scope

Fix the First-Pass controller and its contract tests in the canonical plugin source. Keep existing explicit authorization, scope checks and parent verification. The installed plugin, Codex settings, mirrors, and existing changes in the shared profile are outside this work.

## Procedure before implementation

1. Identify coding owners and required independent reviewers before the first edit. Agree on the roles and their permitted files or read-only scopes in one bounded approval.
2. Start approved independent assignments together when their write scopes are disjoint and their checks are independent. A shared interface or review dependency sets the order for the affected work.
3. Keep implementation and its fixes with the same owner. Review the resulting diff and verify each required result before dependent work closes.

## First-Pass controller

- [x] Add a failing contract test for two named assignments in one approval. Cover reverse completion, a launch acknowledgment without completion, a failed or unrelated event, duplicate completion, and a parent read that preceded completion. Check that a parent can stop an identified running helper and that a partial task status preserves tracking while a helper is still running.
- [x] Keep the existing one-assignment interface and synchronous Agent verification. Track native asynchronous assignments by launch call and child ID, with a fresh positive completion record and a subsequent parent check for each.
- [x] Use the observed Codex Desktop V2 parent rollout format. A completed item with kind started uses the launch call ID. A separate completed item with kind completed identifies the same child thread. A subsequent interaction invalidates earlier completion for that child until a later completion appears. Missing or conflicting evidence leaves verification open.
- [x] Run the controller contract test and hook configuration smoke. Review the scoped diff independently before reporting completion.

## Controller usage

Register a set of approved independent assignments in one AuthorizeDelegation call. Pass a JSON array to the DelegationAssignmentsJson parameter. Each entry contains taskName, outcome and scope, and the native launch uses the same task name. Existing singleton callers can still use DelegationOutcome and DelegationScope.

After the host records actual completion, inspect the result and call VerifyDelegation with DelegationTaskName and DelegationEvidence. A named batch requires a check for each assignment. A later interaction with the same helper can require a new completion record and a fresh check.

## Verification fixture

The source session is runtime-auth, parent thread 01a20968-2940-79e0-bb99-293e11fc9ee0. Parent rollout records 277, 278 and 323 show the start, the launch response and the independent completion. Records 1566 and 1601 show a later interaction with the same child and its subsequent completion. Reproduce these event fields in the contract test without storing private messages.

## Review

Astra independently reviewed the intended behavior before code. The review requires checking both reverse completion and post-completion parent evidence across repeated work.

The final controller passed 323 contract assertions and 11 hook configuration assertions. Independent code review and product acceptance passed. A live run with the installed plugin was outside the source check.
