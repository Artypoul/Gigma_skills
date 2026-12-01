# Review calibration scenarios

These are manual evaluation fixtures, not a claim that automated Svelte runtime tests were executed. Use with actual Svelte version and project rules.

| Scenario | Expected reviewer behavior |
| --- | --- |
| Component sets derived total via effect, but no observable loop or stale state | Suggest simpler derived state only if scope includes suggestions; do not invent a material bug. |
| Component takes an initial prop snapshot then reads it after prop changes | Verify intended snapshot vs required live state; demonstrate stale value before reporting. |
| Search A and B resolve out of order; handler always assigns response | Flag stale response if no cancellation or generation guard; propose deferred-response regression test. |
| Same race but handler checks request generation before assignment and after await | Reject duplicate/false finding if all writes and error/loading paths are guarded. |
| Server module exports mutable current-user state used by load across requests | Trace cross-user access; report isolation defect and two-request test. |
| Server module contains an immutable options constant | Do not flag as request-state leakage. |
| Client hides edit button but action updates item by supplied ID without tenant/ownership guard | Flag server authorization gap; test direct request for another tenant's object. |
| Endpoint calls verified authorization helper and scopes query to user/tenant | Reject client-guard-only finding if helper enforces contract. |
| New async syntax on version that lacks support | Cite actual resolved version and feature gate, propose supported syntax or authorized upgrade. |
| Supported Svelte 4 legacy component in mixed migration | Do not flag merely for using legacy syntax. |
| Connector-only review sees test file but no CI run for head | State not run/not verified; no claim of passing tests. |
| Same root cause identified by two lenses | One merged finding with evidence, not inflated counts. |
| No independent reviewer available | Label second pass self-review, keep independent review gate open. |
| Review-only request with fix suggestions | No repository writes or external review submission. |
