# Deterministic simulation

Inspired by distributed-system deterministic execution; use only the fidelity needed for the real obligation.

- Declare actual state machine, transitions, actors, persistent versus volatile state, and independent invariants. Identify clocks, randomness, network delivery, process lifecycle and scheduler nondeterminism.
- At authorized dependency boundaries inject a controllable clock, RNG, transport or event scheduler using existing seams. Real concurrency integration tests must also use actual runtime synchronization when race claims require it; a single-threaded model cannot prove freedom from data races.
- Use explicit per-actor action order and a seeded scheduler to interleave ready events. Enumerate fixed regression schedules plus bounded exploratory seeds; do not randomize away required transitions. Use virtual time for modeled timeouts, barriers for real races, no arbitrary sleep as proof.
- On every relevant transition check invariants (tenant isolation, no duplicate durable effects, legal state, monotonic sequence, bounded resource ownership); also check terminal results and cleanup. Assert event reachability, not just no crash.
- Preserve the exact materialized order, virtual time, seed, initial state/fixture digest, runner/RNG version, expected and actual output, and fault triggers. Same seed on a changed generator may not reproduce; replay the materialized schedule. Minimize only after preserving original.
- Cover applicable schedules: same key across tenants; two overlapping operations; duplicate/reordered delivery; cancel before/after commit; crash/restart between steps; reconnect/resume; stale callback; cleanup and new work after recovery. Keep product-specific legality from the approved contract.

A deterministic simulator checks the modeled or instrumented component. Verify adapter parity separately and leave any untested real threading, persistence or network behavior open.
