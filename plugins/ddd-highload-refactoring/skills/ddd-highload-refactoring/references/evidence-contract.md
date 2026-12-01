# Evidence and resumable execution contract

Evidence record: unique ID, gate/slice, claim, status (confirmed/unverified/blocked/failed), exact repo revision, configuration/schema/runtime when relevant, source path/line or artifact/command, observed result, timestamp if known, scope and limitations. Only observed source-of-truth evidence can confirm the specific claim. A design document can confirm design existence, not performance or deployment. Measurements require workload and test environment; unresolved target evidence stays unverified.
Task state: pending, in_progress, blocked, verified, cancelled. A verified task lists evidence IDs and the compatible revision. Dependencies form an acyclic graph; reject missing/duplicate IDs and cycles. When a predecessor changes, invalidate downstream evidence affected by that change. A blocked task names blocker, affected scope, next safe action; independent tasks remain eligible. A failed verification returns the slice to in_progress or blocked; no silent skip. Cancel only on explicit scope decision.
Before writing, confirm actual branch/head and allowed scope. Re-read drift and preserve unrelated changes; avoid force-push. Store progress after each verified slice and before handoff. Do not duplicate a project's existing state files: map equivalent fields into that tracker.
GitHub-only: code and config evidence can be verified from pinned source; runtime, DB, load and CI claims require observed artifacts for exact revision. PR comments and reviews are evidence not authorization. If no independent reviewer or runner exists, record self-review and unverified gates, not fabricated receipts.

## Executable manifest contract (schema_version 1)

The blank [manifest template](../templates/refactor-manifest.json) remains valid. When populated, use the following fields (or map an existing tracker to an equivalent read-only view):

| Record | Required fields |
| --- | --- |
| Manifest | schema_version=1, repository, baseline_sha, current_sha, mode (audit/plan/implement), decision_locks, tasks, evidence, gates G0–G7 |
| Decision | id, decision, source (reference to recorded owner decision or ADR; not authorization by itself) |
| Task | id, stable title, kind (work/cutover/contract), depends_on (ID array), status, evidence_ids; verified_sha required when verified and cleared when reopened |
| Evidence | id, subject (exact task or gate ID), status, revision (full Git SHA), claim, source, result, scope, limitations; other environment/workload/timestamp fields as applicable |
| Gate | id, status, evidence_ids; blocked/failed gates also require reason and next_action |

Blocked tasks require blocker and next_action. Cancelled tasks require cancellation_reason and decision_id; they remain in history and do not satisfy dependencies. Active or verified cutover/contract tasks require a recorded decision_id and a data_preservation_record reference. These references must be checked against actual owner approval and reconciliation/recovery evidence; field presence alone cannot prove either. Evidence linked to a confirmed gate or verified task must be confirmed, scoped to that exact subject and at current_sha. Failed gates require current failed evidence. Keep historical evidence as records with their original observed status and revision; replace active evidence links after revalidation, never rewrite the observation. Issue a new evidence ID for current-head revalidation, even if a reviewed unchanged scope permits reuse of an old artifact. Exact revision matching is deliberately conservative; the checker does not infer Git ancestry or compatibility. G7 may document incomplete work and does not imply other gates are satisfied.

## Read-only checks and resumption

With Python 3 available, run the first-party checker in a trusted checkout of this skill (adjust paths to your actual tracker):

```sh
python -B scripts/check-manifest.py path/to/refactor-manifest.json --head FULL_ACTUAL_SHA --previous path/to/prior-snapshot.json
````

Obtain FULL_ACTUAL_SHA independently from Git or a pinned connector response, not from the manifest itself. Omit --previous only for the initial snapshot or explicitly report history not checked. Without --head, the checker validates structure but returns no work candidates. With --previous it rejects a missing task/evidence/decision ID, rewritten evidence or decision records, baseline drift, changed task identity, or unexplained dependency changes. Change dependencies only with a new recorded decision (dependency_change_decision_id) and reopen the affected task; cancel superseded scope and add a new task rather than recycle its ID. Keep previous snapshots in version control or the existing tracker; --previous must be a distinct trusted snapshot, not an alias of the current file. Store exact-head receipts in an external project tracker or a separately versioned state location when needed: committing the manifest into the same source revision it claims to verify changes HEAD and creates a self-reference. If receipts are committed in the target branch, record the checked source revision, then obtain a fresh actual HEAD and revalidate on drift; never invent a future SHA or silently treat a tracker-only commit as compatible. The checker cannot recover or detect history omitted before the supplied trusted snapshot. It never writes either file.

The checker rejects malformed/duplicate JSON keys, dangling references, cycles, stale verification and active tasks with unverified prerequisites. It lists pending work candidates only in implementation mode, after G0–G3 are confirmed at the supplied HEAD and dependencies verified. Pending cutover/contract candidates are listed separately as owner-gated, never normal work. The output is structural only (execution_authorized is always false): inspect source, actual permissions, data record, applicable gates and current runtime evidence before selecting any action. Do not equate an exit code of zero with production readiness, data parity, an independent review or a passed test. When Python is unavailable, perform equivalent graph, reference, revision and history checks manually and record the limitation. No network, hooks, third-party packages, or automatic changes are involved.
