# Data preservation record

Use one record per migration/refactor scope, with repeatable dataset and checkpoint rows. Attach evidence IDs from the existing tracker rather than duplicate sensitive source data. Start every check as unverified. A blank field, inaccessible system or unexplained difference is not a pass.

## Scope and baseline

- Repository / baseline and candidate SHA / migration and schema versions:
- Authorized environment and read/write scope / owner / excluded data with reason:
- Source-of-truth writer, reader versions, tenant boundaries, key/version/ordering rules:
- Source snapshot or checkpoint / target checkpoint / capture mechanism and catch-up boundary:
- Backup identifier, encryption/access/retention, tested restore procedure, recovery point and recovery time targets:
- Compatibility window / stop conditions / reversible routing or forward recovery / owner decision reference:
- Per-operation action, environment, scope and explicit approval (including in-place DDL/backfill/replay):
- Preflight evidence IDs and expiry/drift conditions (baseline snapshot/log continuity, restore rehearsal, compatibility, lock/lag/space budget, stop/resume):
- Snapshot log position, capture start/retention headroom, atomic checkpoint/idempotency mechanism, stale writer epoch and durable fencing boundary:

| Authoritative dataset or durable operation | Tenant / stable partition | Source and target | Keys / relationships / versions / tombstones | Concurrent writes/deletes and pending work | Evidence ID |
| --- | --- | --- | --- | --- | --- |
| | | | | | |

Include durable queues, jobs, event offsets, outbox/inbox, idempotency records, audit history and unresolved external effects where applicable. Do not treat reconstructible caches as authoritative without evidence. Do not export raw PII, credentials or sensitive payloads into the tracker.

## Reconciliation at comparable checkpoints

| Dataset / partition | Source and target checkpoint | Source / target counts | Missing / extra / duplicate keys | Payload / reference / tenant / domain differences | Pending work / outcome differences | Evidence ID / status |
| --- | --- | --- | --- | --- | --- | --- |
| | | | | | | unverified |

Use deterministic canonicalization of payloads and stable key ordering; preserve semantically relevant types, precision, nulls, versions and timestamps. Separate approved transforms and post-baseline changes from unexplained discrepancies. Record changed/missing/extra sets even when counts or sums match. Check orphan references, ownership, tombstones, sequence gaps and business totals where applicable. Keep only redacted identifiers and artifact references in this record.

| Discrepancy ID | Dataset / checkpoint | Expected transform or cause | Resolution / owner authorization | Recheck evidence | Status |
| --- | --- | --- | --- | --- | --- |
| | | | | | unverified |

## Recovery and cutover decisions

| Check | Evidence ID | Status |
| --- | --- | --- |
| Preflight approval and safety checks before first data-affecting operation | | unverified |
| Consistent checkpoint and complete capture, including deletes | | unverified |
| Idempotent backfill and restart after partial batch | | unverified |
| Concurrent updates/deletes and duplicate/reordered replay | | unverified |
| Old writer fencing and compatible readers | | unverified |
| Key/payload/invariant reconciliation, no unexplained differences | | unverified |
| Durable pending work and external outcome reconciliation | | unverified |
| Authorized restore/recovery drill and observed RPO/RTO | | unverified |
| Post-catch-up reconciliation and serving SLO checks | | unverified |
| Compatibility/retention window and explicit contract authorization | | unverified |

- Current authoritative writer / traffic phase:
- Stop or proceed decision, owner and evidence IDs:
- Rollback/roll-forward/restore boundary; acknowledged writes preserved or explicit approved loss:
- Open discrepancies / blocked gates / next safe action:

Do not apply any data-affecting operation with missing operation-specific authorization or preflight evidence, including in-place migrations. Before cutover require all applicable safety checks at the current checkpoint; before contract recheck compatibility, retention, recovery and explicit cleanup approval. Do not proceed to cutover with an unverified applicable safety check or unresolved discrepancy. Do not retire data until the contract gate and recovery window are satisfied. If a business decision accepts intentional deletion or nonzero data loss, record the exact scope and authorization separately; do not report no loss. If runtime is inaccessible, the plan can be completed but actual parity/recovery remain unverified.
