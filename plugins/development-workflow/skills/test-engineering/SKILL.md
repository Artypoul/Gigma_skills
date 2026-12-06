---
name: test-engineering
description: "Use when a meaningful feature, bug fix, risky refactor, public contract, security boundary, tenant/data invariant, or acceptance claim needs tests designed from requirements before implementation and traced to current evidence afterward. Also use for explicit test-only requests, synthetic scenarios, deterministic simulation, stateful API, fault injection, LLM/runtime fixtures, test coverage or test-quality reviews, and investigation or repair of failing tests or acceptance evidence in CI."
---

# Test Engineering

This is a specialist contribution to the selected engineering lifecycle, not another orchestrator. Use the existing approved plan, Task Acceptance/DoneWhen, scope, Superpowers TDD, project validation and review gates. Do not create a second plan, Task Lock, reviewer queue, or automatic PR.

## Entry and authority

- Read the actual project instructions, authorized requirements and current revision. Check the existing tests, real entry points, callers, contracts and required CI. Reuse an approved plan after checking scope and affected evidence.
- For new behavior, reproducible bugs, risk-bearing refactors and changes to public contracts, auth, tenant isolation, data, concurrency or lifecycle, perform **Design** before the first implementation edit. For a truly mechanical prose/format/config change with no behavior change, record why this specialist is N/A and use the existing validator. If in doubt about risk, inspect the contract; do not make a new product rule.
- Explicit test-only or synthetic-test requests (including tests of existing behavior) are not mechanical N/A: perform Design before adding/changing tests, Trace after authorized execution, and do not infer permission to change product behavior. A coverage review is read-only unless fixes are explicitly authorized.
- Test coverage/quality review and test-evidence acceptance requests use the relevant Design assessment and Trace of existing evidence; do not write, execute tests or start CI unless authorized. A request to review an existing test need not create a new plan or force RED/GREEN for unchanged behavior.
- When a PR/CI check fails, first inspect the actual checkout, failed test/step, assertion and logs. A test failure, missing/weak assertion, skipped required scenario, stale acceptance evidence or changed product contract routes through this specialist, including direct `gh-fix-ci` and `development-handoff` entry. Reuse existing criteria; classify the cause before editing. A proven runner/network/install/configuration failure with no change to behavior, test contract or acceptance evidence may record specialist N/A for the infrastructure repair only; any missing mandatory test evidence stays open.
- A report/plan request remains read-only except the explicitly authorized plan artifact. This skill does not grant writes, subprocesses, credentials, delegation, publication, merges, deployment, or live load testing.
- Resolve the actual enabled/authorized `development-workflow:test-engineering` source. In GitHub-only mode read the canonical files at a verified repository commit; a search snippet or filename is insufficient. Report unavailable mandatory stages and do not silently substitute a same-name skill.

## Design (before implementation)

1. Read [test design](references/test-design.md). Split each agreed DoneWhen criterion into observable obligations and keep stable source-linked IDs. Identify risks, test levels, independent expected outcomes, adverse scenarios and existing test ownership.
2. Embed the [matrix template](templates/test-matrix.md) in the current plan/task record. Do not use implementation output as its own oracle. Mark inferred scenarios and unresolved product decisions; preserve existing behavior and scope.
3. For applicable advanced assurance read [advanced testing](references/advanced-testing.md). Choose specific PBT/mutation/fuzz/contract/differential/NFR probes by risk and budget. Do not impose global percentages or install tools by implication.
4. For synthetic scenarios, simulation, injected failures, stateful API, LLM/runtime fixtures or synthetic workload requests, read [synthetic testing](references/synthetic-testing.md) and its selected reference(s) before writing tests. Embed the scenario and replay metadata in the existing matrix; derive expected outcomes from the approved contract, not the simulator. No mandatory external tool or second gate.
5. Review the design in the existing plan review stage: find absent behaviors, tautologies, wrong negative paths, untestable criteria, fixture/mocking gaps and missing evidence. Use the actual required reviewer if available/authorized; self-review is not independent. An explicit owner exception must be recorded with scope; it does not fabricate a verdict or pass other gates. Close only applicable authorized gates.

## Implementation (existing lifecycle)

Use the selected Superpowers TDD/debugging process and project-specific skills. For new behavior and reproduced bugs, observe a test fail for the intended missing/incorrect behavior, then implement the minimum and observe it pass; setup/compilation failure alone is not RED. Keep required tests and independent expectations intact. Do not skip/xfail/only, weaken assertions, change thresholds or replace the production path with a mock to get green. A test correction or changed requirement needs a recorded reason, before/after, source/authority and fresh affected evidence. Preserve unrelated work. If execution is unavailable, state which RED/GREEN evidence is missing; a candidate patch is not a verified fix. Do not demand a new failing product test for an already-correct existing behavior solely to improve its test coverage; use a justified characterization and, where useful, a bounded negative control. For CI failures preserve the original failure, verify the cause and rerun the affected tests at the actual candidate, not just the previously green suite.

## Trace (after implementation and affected checks)

Read [traceability](references/traceability.md). Reuse the same matrix and IDs. For GitHub Actions read the test job's checkout SHA, event and applicable PR head from the run and log. Confirm the test actually executed against the required revision. Close a demonstrated requirement when all its mandatory evidence is current, even if other requirements remain open. Bind current observations to the actual test, requirement identity/source, scenario and exact revision, validate all required evidence and inspect changes in the contract and tests. Every active mandatory criterion must be demonstrated by all of its required scenarios; cancelled/waived/N/A are separately disclosed, not passed tests. Report gaps, stale CI, missing runtime or unverified review. Run existing Perun/Compound and other required project review gates at their applicable stages; this specialist does not duplicate or waive them.

For synthetic probes preserve the exact fixture and contract provenance, seed, materialized event/fault schedule, virtual/real clock distinction, adapter/runner version and replay artifact. Classify model/simulator-only, real component/integration, and live evidence separately. A synthetic pass cannot establish provider availability, real concurrency safety or production SLOs without the corresponding evidence.

If the host permits, the optional [read-only matrix checker](scripts/check_matrix.py) detects structural contradictions in a JSON export of the existing matrix; it does not run tests, authenticate evidence, verify reviewer independence, or decide READY. Do not start a parallel state store. Use the existing acceptance gate after trace reconciliation. A green run or high line coverage cannot prove a behavior missing from both code and tests.

## Handoff

Report current requirement/scenario coverage, actual RED/GREEN and other checks, exact candidate revision, gaps and accepted exceptions. Continue independent authorized work when a dependent probe is blocked; do not mark a mandatory criterion passed without observed proof. Keep historical evidence and explicit decisions after corrections. For changes to this skill itself use [the behavioral corpus](evals/cases.json) with the [paired evaluation procedure](evals/README.md) and actual model/tool observations. See [source provenance](SOURCES.md).
