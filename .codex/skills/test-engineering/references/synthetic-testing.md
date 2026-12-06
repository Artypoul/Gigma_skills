# Synthetic testing within the existing Test Engineering lifecycle

Synthetic tests deliberately construct inputs, events, external responses and failures to exercise an approved behavior. They are not permission to invent requirements, manufacture passing logs, mock the behavior under test or run against production.

## Design (before test code or implementation)

1. Read the actual entry point, contracts, callers, persistence and existing suite. Select the observable requirement and forbidden effects; keep the existing DoneWhen/requirement/scenario IDs. Distinguish an existing-behavior characterization from a new behavior or reproduced defect.
2. Select the smallest real system under test that can establish the obligation. Replace only external nondeterministic dependencies at genuine boundaries, using pinned provider contracts or sanitized fixtures. Record which components remain real, which are simulated and which claims cannot be established.
3. Choose applicable scenario families from the table. Include ordinary control, reachable adverse path, boundary values, recovery and negative outcomes; explicitly name risks not applicable. A generated sequence must reach the intended transition or fault; assert that it did.
4. Choose an independent oracle: approved invariant, protocol contract, known literal outcome, reference implementation with documented divergences, or conservation/side-effect constraint. Test it against an intentionally wrong result or isolated mutation where safe. Never derive it from the simulator implementation.
5. Add the [scenario template](../templates/synthetic-scenario.yaml) and [simulation matrix](../templates/simulation-matrix.md) as details in the existing matrix, not a second plan or database. Choose authorized existing tools, fixed and exploration seeds, time/step/memory limits, termination, cleanup, replay identity and evidence before running.

| Risk | Select |
| --- | --- |
| Schedule, races, restart, duplicate or out-of-order events | [Deterministic simulation](deterministic-simulation.md) |
| Timeout, disconnect, provider error, crash or partial commit | [Fault injection](fault-injection.md) |
| Chained API operations and cross-tenant lifecycle | [Stateful API testing](stateful-api-testing.md) |
| LLM streaming, tool calls, worker/session recovery | [LLM runtime testing](llm-runtime-testing.md) |
| Throughput, queue pressure, resource limits | Existing [advanced testing](advanced-testing.md) NFR plus workload design below |

## Workload design

Derive workloads from approved user journeys and capacity/SLO sources, not guesses: arrival process or concurrent clients, operations mix, payload distribution, duration/ramp, queue depth, cancellations, timeouts, retry budget and resource bounds. Distinguish warm/cold start and saturation; observe latency distributions, throughput, errors, queue/backpressure, resource usage and recovery. Use an existing runner or an explicitly authorized isolated environment; record configuration and environment. Do not enforce an unapproved threshold or run live load without separate authorization. A short deterministic workload checks invariants; it does not prove a production performance target.

## Execute and trace

Use the project's existing TDD/runner and CI; add named test cases to the existing suite, not a mandatory new runner. For new behavior/regressions observe intended RED then GREEN; for existing behavior use real characterization evidence and a bounded negative control where justified. Check the actual fault/transition was reached, assertion and forbidden side effects. Keep failing seed, exact schedule, fixture provenance/digest, environment, runner version and artifact. Minimize a failure only after preserving the original; replay both. Do not drop a failing seed, hide an unavailable execution capability, or treat a mock as proof of the production component. Apply existing Perun/Compound review and Trace gates.

The [portable demonstration](../examples/retry_simulation.py) is an isolated teaching fixture, not a project adapter or evidence that any Gigma system passes. The tests in the repository exercise it with fixed seeds and deliberately broken variants. Adapt the pattern to the real project rather than copying the fixture as a product test.
