# Upstream example hazards — Gigma overlay, not upstream edits

Vendored files are byte-preserved historical references. Do not copy snippets without checking actual versions, contracts and invariants. The source index lists pinned origins. These are illustrative risks, not claims about a deployed application.

| Example | Risk when copied as-is | Required adaptation and verification |
| --- | --- | --- |
| [FastAPI templates](upstream/patterns/fastapi-templates/references/details.md#L87-L97), get_db | commit after yield may occur after a successful response depending on FastAPI dependency scope/version; streaming can retain resources | explicit use-case transaction commits before success, test commit failure returns the correct error, cancellation/stream cleanup and session lifetime |
| [Background jobs](upstream/patterns/python-background-jobs/references/details.md#L48-L66), job status | no shown actor or tenant scope; raw error/result could disclose data | authorize and tenant-scope the lookup, redact errors/results, test guessed foreign IDs and missing credentials |
| [Saga orchestration](upstream/patterns/saga-orchestration/references/details.md#L182-L205), reserve handler | check-then-act race unless reserve atomically enforces unique scoped keys; separate publish can lose a completion event | atomic claim/invariant/outbox, tenant/operation key and fingerprint, durable inbox/ack after commit, concurrent duplicate and crash-after-commit tests |
| [Background jobs](upstream/patterns/python-background-jobs/references/details.md#L10-L36), webhook | retry on arbitrary exception may repeat an unknown external side effect; DLQ contains raw payload/error | classify known transient versus unknown outcome, durable external idempotency/reconciliation, redact and restrict DLQ, verify failed handoff and crash recovery |
| [Python resilience](upstream/patterns/python-resilience/references/details.md#L15-L33), retry logging | broad retry and raw exception text can duplicate effects or expose sensitive information | retry only eligible transient/idempotent operations, deadline/retry budget and safe logging; test nonretryable and ambiguous outcome |

Use the Gigma workflow and installed normative standard over any conflicting example. Keep the upstream original and blob SHA unchanged. Local Markdown line anchors refer to the current immutable copied document; inspect actual lines when adapting.
