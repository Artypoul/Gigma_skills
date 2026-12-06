# Fault injection

Select a real dependency boundary and failure point from the architecture. A fault that is never delivered is not a passed case.

| Boundary | Controlled examples | Observe |
| --- | --- | --- |
| Network/stream | latency, disconnect, half-close, truncated frame, delayed or duplicate delivery | retry/timeout/cancel, error classification, no lost or duplicate effects, cleanup |
| Provider | 429/5xx, invalid response, auth expiry, unavailable dependency | documented backoff/error, no retry storm, recovery |
| Storage | transaction failure, response lost after commit, unavailable store | atomicity, idempotency, durable state, retry correctness |
| Worker/process | exit before/after acknowledgement, restart, stale lease, cancellation | ownership, no duplicate execution, requeue/recovery and bounded resources |

For each case use a no-fault control, exact trigger (operation/phase/occurrence), finite duration or count, isolated target and cleanup/reset in finally/teardown. Inspect observed trigger plus actual service behavior and forbidden effects. Verify recovery with a subsequent valid request. Where a real proxy is available and authorized, exercise the actual transport; otherwise label a controlled adapter stub as modeled. Do not simulate a provider response that contradicts its verified contract. Do not inject faults into production or shared services without separate explicit authorization. Preserve replay artifact and evidence using the existing matrix.
