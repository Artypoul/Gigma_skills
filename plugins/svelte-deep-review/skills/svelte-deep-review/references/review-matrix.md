# Review matrix

| Probe | Inspect | Evidence or counterexample |
| --- | --- | --- |
| Reactive ownership | Rune declarations, props, nested destructuring, raw/proxied state, bindings, stores | Is value read in reactive context? Is snapshot intentional? Is mutation allowed by actual ownership? |
| Effects | Dependencies, cleanup, SSR assumptions, async work | Is it derived state or a real side effect? Is cleanup returned synchronously? Can an obsolete response overwrite current data? |
| Component identity | each/key, snippets, events, slots, actions/attachments | Can reorder preserve the wrong local state? Verify stable unique identity; do not force keyed lists when semantics do not require it. |
| Version support | Lockfile, compiler settings, SvelteKit adapter | Compare exact feature introduction and enabled flags. Avoid blanket migration demands. |
| SSR isolation | Module-level mutable variables and stores, hooks, locals, context | Trace two concurrent requests/users. Immutable module constants are not cross-request leakage. |
| Server/client boundary | .server modules, private env, shared modules, load serialization | Confirm actual import graph and serialized payload; secrets must not reach public client data. |
| Authorization | +server, actions, remote functions, database predicates | Trace actor, resource and tenant on server; assert unauthorized direct requests are rejected. |
| Navigation/data | load dependencies, fetch, parent, invalidation, redirects, action results | Test initial SSR, client navigation, enhanced/non-enhanced forms and refresh. Check stale state after account switch. |
| Hydration | Initial data, randomness/time, browser globals, DOM mutations | Verify SSR/client initial DOM and browser-only guards; intentional client-only rendering is not inherently wrong. |
| Async | request order, abort/generation, submit/retry, unmount, optimistic mutations | Test deferred response A resolving after B; ensure server mutations remain idempotent where contract requires. |
| Types and inputs | Props, endpoint payloads, cookies, route params, parsing | TypeScript assertions do not validate untrusted runtime values; validate at trust boundary. |
| Security | raw HTML, URL sinks, cookies/origin, redirects, SQL | Check reachable attacker-controlled data and sanitization/parameterization; avoid flagging escaped interpolation. |
| Performance | waterfall loads, overfetch, large proxies, list rendering, bundle | Trace actual critical path; suggest measurements, do not invent metrics. |
| Accessibility | semantic controls, keyboard, focus, errors and announcements | Verify keyboard flows and accessible name; a compiler warning alone is not proof of user impact. |
| Failure paths | error/redirect propagation, status handling, retry/rollback, boundaries | Check that errors are not swallowed and controls recover after failure. |
| Regression | existing tests/CI exact revision | Match scenario to executable assertion; don't confuse static review with execution. |

For every confirmed defect include a reachable trigger, causal chain, impact, exact location, correction and test. For a hypothesis, list what evidence would prove or disprove it.
