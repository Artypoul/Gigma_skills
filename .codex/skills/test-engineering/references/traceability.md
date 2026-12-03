# Traceability and evidence integrity

## One source of truth

Keep the agreed criterion IDs and their source in the existing DoneWhen/plan. The test matrix is a view/extension of that record, not another task state. Before code, capture the authorized behavior and expected outcomes. After code, reconcile both directions: requirement → scenarios → named tests/observations; changed behavior and test → requirement/scope. A changed implementation with no matching requirement is a scope finding; a requirement missing from code and tests is a coverage gap even with green CI.

Record all relevant expected and observed behavior, including the absence of forbidden effects. Verify RED for new behavior and reproduced bugs at a real baseline or authorized isolated inverse of the fix, for the named missing behavior rather than setup or compilation. Verify GREEN on the actual candidate and run the complete applicable suite. Tie evidence to the exact candidate (Git SHA or a reproducible snapshot digest), test, observation, tool/run and assertion. A RED receipt must bind to the same test and expectation as the current scenario. Read logs and results; do not infer them from code, a command string, a link, a successful unrelated job or previous green status.

## Status contract

- PLANNED: planned, not executed.
- NOT_RUN: no observed run; QUEUED/SKIPPED/CANCELLED/inconclusive results remain nonpass.
- FAILED: observed failure; preserve the observation.
- BLOCKED: capability, authorization, requirement or dependency prevents verification.
- PASSED: actual applicable current evidence supports this precise assertion.
- N/A: nonapplicability with explicit scope justification; not a passed test.
- WAIVED: explicit owner exception with scope/reason/risk; not a passed test.

A required active criterion needs at least one required scenario and **all** its required scenarios need PASS. Optional probes do not satisfy a missing required scenario. N/A/WAIVED never turn a mandatory scenario into PASS. If the owner explicitly changes/cancels a requirement, preserve its prior ID and record the actual decision, before/after and reason. Show cancellations and exceptions separately. Do not remove historical rows, downgrade required flags, loosen expected results, swap or delete tests, or update the baseline silently. Record changed test/fixture, expected result or risk selection; invalidate affected evidence and review receipts and re-run.

## Optional JSON consistency check

Use the [template](../templates/test-matrix.md) in the existing plan. When structured export helps, use a JSON view of the same record; do not create an independent persistent tracker. The [checker](../scripts/check_matrix.py) accepts that view and an **independently observed** candidate revision, optionally the frozen prior matrix. It checks metadata consistency, not authenticity. Use the actual host's permitted execution path; it is not a required new CLI, dependency, hook or gate. In GitHub-only/no-execution mode inspect the matrix and receipts through the connector; leave unverifiable results open.

The checker returns errors, open_required, cancelled/waived/N/A IDs, structurally_complete, baseline_checked, and evidence_verified (always false). Structurally complete means only that supplied records satisfy the structural contract. It never authenticates a tool run, proves the bytes of a referenced test, measures behavioral coverage, verifies an owner decision/reviewer, or authorizes READY. An empty/missing or self-selected revision cannot establish completeness. The caller must independently verify actual evidence and compare the baseline; no baseline means change detection is unverified. Keep actual test evidence and the existing Quality Gate authoritative.

JSON fields (schema_version 1):

- candidate_revision: git: followed by a full 40-hex commit, or sha256: followed by a 64-hex reproducible snapshot digest. Supply the actual current revision separately to the checker.
- criteria: id, source, required (boolean), disposition ACTIVE or CANCELLED. CANCELLED retains ID and decision (authority/reference/reason).
- scenarios: id, requirement_id, required (boolean), priority P0–P3, risk, expected, oracle, level, test_id, change_kind (behavior/regression/characterization/existing/nfr), required_evidence (unique kinds), test_digest (sha256 digest of actual test and relevant fixture definition; null before creation), status, evidence array. Use real IDs and nonblank strings. N/A/WAIVED include decision.
- For behavior/regression require RED and GREEN; static/review-only levels cannot establish them. For NFR require NFR. For other applicable rows select at least one runtime evidence kind. Evidence kinds: RED, GREEN, CONTRACT, NFR, PROPERTY, MUTATION, FUZZ, DIFFERENTIAL, REVIEW, STATIC. Mark additional critical probes as required.
- Selected current evidence records: kind, revision, result, test_id, scenario_digest, tool, run_ref, observation. RED additionally red_mode BASELINE or INVERTED_FIX, failure_kind EXPECTED_BEHAVIOR, failure_reason. RED revision must differ from candidate; all other required positive receipts must be on candidate. A nonpass row may retain failed/incomplete observations. For a PASSED row include exactly one selected positive receipt per required kind (RED is the expected failure); keep previous/contradictory observations in existing task history and resolve them before selecting a new receipt. Do not silently drop a current failure.
- scenario_digest = sha256 of UTF-8 compact JSON, sorted keys, ensure_ascii false, over exactly id, requirement_id, required, priority, risk, expected, oracle, level, test_id, change_kind, required_evidence, test_digest. This binds receipts to the declared scenario and test fingerprint, but cannot prove they were not fabricated. Recompute from the observed test definition and preserve the original receipt.
- changes: list of entity (criterion/scenario), id, before and after objects containing exactly the changed protected fields, and authority/reference/reason. When comparing a baseline, old IDs must remain. Protected criterion fields: source, required, disposition. Protected scenario fields: the fingerprint fields except id; a planned null test_digest becoming an observed digest is normal completion, not a contract change. Other changes need a real decision and affected evidence refresh. Do not create a decision from code output. Check authority/source against the actual task record.

Run only with an authorized executor, for example python <skill>/scripts/check_matrix.py MATRIX.json --revision git:FULL_SHA --baseline PRIOR.json. The script is read-only and its exit code only describes consistency/completeness of provided metadata. Missing baseline, missing live execution, unresolved review or unverified evidence remain limitations. The existing final acceptance step decides task readiness from actual observations, not this script's exit code.
