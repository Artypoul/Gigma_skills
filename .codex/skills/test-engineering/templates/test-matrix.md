# Test matrix (append to existing plan/DoneWhen)

**Scope/revision:** [verified repository/commit or snapshot]  
**Source/authority:** [approved plan, contract or owner decision]  
**Review/evidence limitations:** [actual open gaps; do not mark them passed]

| Requirement ID | Source / DoneWhen ID | Scenario ID | Required | Risk / priority | Expected observable outcome / oracle | Test level / test ID | Required evidence | Status |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| R-01 | AC-01, approved spec section | S-01 | yes | foreign tenant disclosure / P0 | 403; no foreign row read/written; contract section 2 | integration / test_cross_tenant | RED + GREEN | PLANNED |

**Evidence:** for each scenario record the actual test, observation, assertion, revision, tool/command, run reference and result. For a GitHub Actions receipt record the run/attempt and job link, event, PR head when applicable, actual tested checkout SHA, and named test result. A merge and a head receipt retain distinct revision identities. For RED name its baseline/isolated inversion and expected failure reason. Preserve prior evidence and decisions in the existing task record. **Changes:** list before/after, authority/source/reason and affected evidence to invalidate. **Open:** list uncovered required criteria, blockers, cancellations, exceptions, and missing real checks.

Optional JSON export of the same record (illustrative, not evidence; replace the placeholder revision and test identifiers with observed values):

```json
{
  "schema_version": 1,
  "candidate_revision": "git:0000000000000000000000000000000000000000",
  "criteria": [
    {"id": "R-01", "source": "AC-01", "required": true, "disposition": "ACTIVE"}
  ],
  "scenarios": [
    {
      "id": "S-01",
      "requirement_id": "R-01",
      "required": true,
      "priority": "P0",
      "risk": "foreign tenant disclosure",
      "expected": "403, no foreign data or side effects",
      "oracle": "approved authorization contract section 2",
      "level": "integration",
      "test_id": "test_cross_tenant",
      "change_kind": "behavior",
      "required_evidence": ["RED", "GREEN"],
      "test_digest": null,
      "status": "PLANNED",
      "evidence": []
    }
  ],
  "changes": []
}
```

See [traceability](../references/traceability.md) for all fields and transitions. Do not fill evidence with placeholders, generated fake logs or invented receipts. Do not call structural consistency verified product behavior.
