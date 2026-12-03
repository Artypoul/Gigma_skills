# Test design within the existing plan

## 1. Establish the oracle

Read the approved specification/DoneWhen and real contracts before inspecting what the implementation happens to return. For each requirement record the source and agreed outcome. An API schema, explicit invariant, external reference contract, user-visible workflow or approved characterization may supply an oracle. Existing code is evidence of current behavior, not automatic authority: distinguish legacy compatibility from a known defect. Never derive expected using the same function, shared algorithm or stub being tested. Do not silently add inferred product behavior; label inferred scenarios and resolve consequential ambiguity with the owner.

Assign stable requirement IDs and split compound criteria into individually verifiable outcomes. If one test covers multiple criteria, identify the separate assertion/evidence for each. Avoid counting mirrored tests of the same contract as extra coverage.

## 2. Risk and scenario selection

For each obligation name the failure and business consequence, probability evidence (or unknown), impact and safe workaround (or unknown). Priority is not permission to skip an agreed mandatory criterion:

| Priority | Meaning |
| --- | --- |
| P0 | Critical safety/security/data/compliance or business loss without a safe workaround |
| P1 | Important core behavior or material user impact, limited workaround |
| P2 | Secondary behavior, bounded impact, acceptable workaround |
| P3 | Rare/cosmetic/experimental behavior, low impact |

Do not invent numeric risk probabilities, universal pass percentages or SLOs. If a nonfunctional threshold is not agreed, record the missing decision and the observation that can be gathered safely; do not call it passed. Pick the test shape with the shortest real path that establishes the contract.

| Scenario family | Examples to consider when applicable |
| --- | --- |
| Normal and boundaries | valid, empty, zero/false, min/max/equal, malformed, missing versus explicit null |
| Authorization/tenant | anonymous, wrong role, foreign tenant, denied side effects, stale permissions, account switch |
| Failure/recovery | timeout, unavailable provider, partial write, duplicate, retry, cancellation, rollback, cleanup |
| Concurrent/lifecycle | out-of-order results, race, reconnect, shutdown, restart, stale cache/state, repeated initialization |
| Integration/compatibility | public schema, old clients, consumer effects, real dependency behavior, migration/port parity |
| Nonfunctional | throughput/latency/security/reliability/observability under agreed environment and workload |

A missing branch can be a requirement gap even when code coverage is perfect. For each source requirement trace entry point → caller/callee → observable outcome; for each changed behavior trace back to authorized scope. Do not test only existing branches. A negative case must reach the intended guard, not be rejected by an earlier unrelated validator. Assert forbidden side effects as well as result.

## 3. Plan the levels and evidence

Use unit tests for deterministic domain rules; integration for real persistence/transactions/auth/adapter interactions; contract for real provider/consumer promises; E2E for critical user journeys. Choose property/differential/fuzz/mutation probes by the separate reference. Reuse the owning test or add a new test only when it establishes a distinct risk. Replace slow or external dependencies at their boundary, not the behavior under test; verify doubles against the real contract. Keep deterministic clocks/seeds and isolation.

For each required scenario record the observable expected result, its source, exact test ID or planned identifier, risk/priority, level, required evidence and initial PLANNED status in the existing matrix. For NFR record measurement metric, threshold and source, workload/environment, evidence artifact and failure interpretation. A source comment or test filename is not a runtime test.

## 4. Review before code

Review the existing plan once for: missing obligations/branches; independent oracle and realistic fixtures; wrong negative guard; unavailable real boundary; risk priority and workaround; evidence budget; compatibility and scope. Record gaps/decisions in that plan. Use the existing required plan review when available; distinguish actual independent verdict from a local self-check. Do not expand scope, start another lifecycle or reset approved stages. Reopen only affected requirements when evidence or product decisions change.

Illustrative auth example (not a contract for any Gigma application):

- R-01: an authorized tenant reads its own data. S-01 integration: authorized response includes only the expected rows.
- R-02: another tenant is denied. S-02 integration: correct status, no foreign row returned, no write. Test a valid foreign identifier so the intended authorization guard is reached.
- R-03: switching from account A to B clears A's data and invalidates A's in-flight response. S-03 lifecycle: switch, then resolve old request; UI/cache remain B-only.
- R-04: cancellation and retries do not duplicate a committed operation. S-04 integration: controlled retry/cancellation with observed durable side effects.

Use only applicable criteria that the real project's contract supports.
