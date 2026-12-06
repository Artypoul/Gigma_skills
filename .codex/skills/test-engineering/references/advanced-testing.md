# Advanced assurance: choose by demonstrated risk

These techniques are conditional design choices. Use existing tools/dependencies and specialist review references; do not require new infrastructure or broad repo-wide campaigns without evidence and authorization. Record the chosen probe and expected evidence in the same matrix. If a required probe cannot run, leave the affected obligation open.

## Property-based testing

Use where a whole input domain matters: parsers, serializers, validation, money/decimal rules, sorting, state machines, tenant/idempotency invariants. Derive a property from the approved contract: conservation, inverse/round-trip, idempotence, monotonicity, bounds, metamorphic relation or comparison with an independent oracle. Choose the widest relevant domain, including invalid/boundary values and sequences; constrain only real preconditions, never generate inputs that already guarantee the asserted conclusion. Include an adversarial known counterexample or deliberately broken implementation when safe. Assert meaningful behavior and forbidden effects, not only no-crash. For sorting, check order and preservation of element multiplicities. The input [2, 1, 2] should produce [1, 2, 2]; an empty result or a sorted set also satisfies order alone. Preserve seed, minimized counterexample, environment and actual result. A shrunk counterexample may expose a wrong property rather than a code bug; reconcile with the source.

## Mutation testing

Consider for high-consequence invariants or guard branches, suspect weak assertions, or when line/branch coverage is being offered as assurance. Choose bounded, behavior-changing faults (drop tenant predicate, invert boundary, suppress rollback, skip retry check). Use an authorized scratch copy/worktree or isolated CI candidate at the exact reviewed revision; never edit a shared checkout, live data or production. Record mutation identity, changed code, test, actual outcome and restore/cleanup evidence. Classify killed (the intended fault is caught), survived (test misses fault), equivalent (justify from behavior), inconclusive/timeout, or not run. A survivor in required behavior is an open finding until resolved. Never count equivalent, timeout or skipped as killed; report denominator and categories if reporting a score. A fixed required survivor needs a new/stronger test and fresh actual run. No universal mutation percentage.

## Fuzz, differential and contracts

- Fuzz: for complex untrusted input or protocol parsers, use bounded corpus/seed/time/memory and isolate; keep reproducible crashes and unexpected resource failures. Coverage-guided fuzzing is different from generating property examples.
- Differential: for a port or implementation replacement, pin the approved donor/reference, normalize only documented nondeterminism, compare outputs and observable effects across normal/invalid/edge cases; document permitted divergences. A known donor bug is not the spec unless explicitly accepted as compatibility.
- Contract: verify producer/consumer and adapter behavior, schemas, statuses, timeouts, retry, pagination, callbacks, authentication and real boundary evidence. Shared test doubles must agree with the real contract. Sanitized real fixtures are preferable to guessed provider output; do not store secrets or live personal data.
- NFR: agree measurement, workload, environment and threshold source before treating a measurement as acceptance. Record actual observed metric and limitations. A smoke test or mock benchmark does not establish a production SLO.

Perun and Compound already review tautologies, weak negative paths, conditional mutations, fuzz and confidence in results. Reuse their applicable checks and actual review evidence rather than re-running an identical process. This reference helps choose these probes before implementation and interpret the results; it is not a substitute for their review.

## Synthetic and stateful probes

For controlled event sequences, scripted dependency responses, deterministic schedules, fault injection and synthetic workloads, follow [synthetic testing](synthetic-testing.md). Choose the real entry point, independent oracle and applicable scenario family before writing tests. Reuse this reference's property, mutation, fuzz, contract, differential and NFR methods; never create a second matrix or impose a fixed seed count or threshold.
