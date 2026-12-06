# Stateful API testing

Use a verified OpenAPI/other public contract and actual producer/consumer behavior. Schemas describe shape, not every business invariant.

1. Inventory operations, resources, dependencies and authorization. Link output IDs/versions/tokens from create/list responses to later read/update/cancel/delete operations; do not hardcode a successful ID or assume all responses succeed.
2. Build bounded operation sequences from legal state transitions; include invalid transitions and wrong tenant/role, missing/deleted/stale IDs, retries, duplicate keys, conflicting operations and reordered responses. Negative tests must reach the intended guard, not fail at unrelated validation.
3. Establish an independent state/oracle from approved rules. Assert status, schema, returned data, persisted side effects, isolation and terminal cleanup. Confirm real boundary/producer-consumer compatibility; generated status-only checks do not prove a business flow.
4. Use an existing schema/stateful runner when available or project-native parametrized tests; record generated cases and actual dependency mapping. Retain the original failing sequence before shrinking. Clean up isolated fixtures even on failures. Do not use shared/live data.
5. Pair schema-based generation with explicit business scenarios: concurrent create/retry, cancellation after commit, reconnect after partial response, and resource visibility on account switch where the contract permits. Keep all test IDs and evidence in the existing requirement matrix.

Report which operations/transitions and negative guards were actually reached. A generated request count is not evidence that every mandatory transition was covered.
