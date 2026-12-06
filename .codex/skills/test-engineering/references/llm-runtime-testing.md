# LLM and agent runtime synthetic testing

Pin the supported provider protocol, real client/adapter version and actual captured sanitized fixture or authoritative upstream test contract. The provider may be simulated at its network/process boundary; keep the product's parser, routing, session ownership, lifecycle and tool execution path real for those claims. Never embed credentials, personal data or paid/live requests in default offline CI.

## Scripted provider cases

- Non-streamed response, valid streaming sequence, chunk splits at arbitrary byte boundaries, partial JSON or arguments, completion/error/EOF; use the actual protocol's event names and framing.
- Tool request with valid arguments; incremental arguments where supported; parallel or sequential calls; malformed/unknown tool, tool error, cancellation while running, duplicate or stale result. Assert actual dispatcher receives the correct call and authorized scope, not merely a canned final message.
- Session/turn identity, continuation and reconnect using actual protocol IDs; two users with overlapping turns, late events, wrong tenant/token, worker restart and queue pressure. Assert events never cross session/user boundaries and durable actions execute at most as required.
- Rate limit, unavailable provider, interruption, timeout before/after an observable side effect, recovery, bounded retry and resource cleanup. Use exact injected trigger and verify next request succeeds where required.

For each use an independent expected event transcript and state/side-effect assertions, not a transcript generated from the same parser. Preserve raw/sanitized bytes or event fixture, protocol source and version, sequence/seed, injected fault, observed calls, terminal state and replay instructions. Compare to the real donor for a port and document accepted divergences. Keep semantic model quality/live provider compatibility as separate eval/contract evidence; scripted tokens cannot prove model reasoning quality, availability or real latency. Follow the existing Test Engineering Trace and applicable Perun AI-evals checks.
