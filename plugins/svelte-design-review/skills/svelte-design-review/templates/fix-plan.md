# Visual correction plan

Scope / mode / branch / approved reference / user constraints.
Baseline evidence and verified defect IDs. Separate candidates (validate before edit).

| Group | Root cause / owner | IDs | Consumers | Intended change | Regression test / evidence | Status |
|---|---|---|---|---|---|---|

Order: shell/layout -> tokens -> shared components/variants -> route exceptions -> repeated checks. Batch by coherent dependency group. No unrelated refactor, no weakening baseline. For each group: reproduce, inspect owners/consumers, fix, run checks, compare same matrix and adjacent states. Continue independent groups despite blockers; document exact blocker.

Done when: target evidence matrix complete or explicitly blocked; high/critical confirmed resolved/accepted; score/coverage reported; changed files and diff inspected; actual test status; no unexpected regression in tested scope. Do not merge/deploy without permission.
