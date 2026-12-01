# Verification gates and acceptance

| Claim | Minimum evidence |
| --- | --- |
| Public behavior unchanged | Characterization/contract tests on actual code; OpenAPI diff for HTTP; event/stream tests, negative paths |
| Domain invariant holds | Domain tests and target DB integration with concurrent connections where persistence matters |
| Architecture boundary enforced | Import/dependency tests, ownership audit, call chain and actual consumers |
| Data preserved | [Data preservation record](../templates/data-preservation-record.md): same-checkpoint key/payload/relationship and tenant reconciliation, business invariants, pending work and external outcomes, migration compatibility and observed recovery; no unexplained discrepancy |
| Higher capacity/lower latency | Comparable baseline/candidate measurements on representative workload, approved thresholds, generator and server metrics |
| Recovery works | Recorded failure/restore drill with observed RTO/RPO and integrity |
| PR ready | Latest head checks and actual review evidence; resolve findings, recheck after edits |
| Production ready | Owner declaration plus all applicable verified gates; never inferred from static review |

Test portfolio: pure domain unit tests; use case tests with ports; contract/API tests; PostgreSQL/actual broker integration; security/tenant isolation; migration and replay; concurrency and cancellation; load/stress/soak; fault recovery. Prefer deterministic barriers for race tests instead of arbitrary sleeps; bound timeouts, assert durable side effects and resource cleanup. Use exact deployment configuration when making environment-dependent claims. A mock proves its programmed behavior only.
Run existing project commands from lockfiles/config, not guessed commands. Examples to adapt to actual toolchain: pytest targeted/integration suites, ruff/mypy, architecture dependency tests, migration checks, k6/Locust isolated test; no dependency installs or external calls without permission. Record command, tool/environment, head, exit/result, logs/artifact, scope and limitations. Failed, queued, unavailable and skipped are not passing. CI at prior revision does not validate new code. Run checks again after affected modifications.
Findings-first review lenses: business invariants/ownership, backwards compatibility, concurrency and ordering, highload budgets, failure and cancellation, security/tenant isolation, observability and operational rollback, test quality. Distinguish self-review from independent review. Resolve findings or explicitly record blocker. Review source examples critically; do not paste unverified sample code into production.
