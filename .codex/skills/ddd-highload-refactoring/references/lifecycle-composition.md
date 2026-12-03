# One lifecycle and authority mapping

Resolve the actual enabled sources, owner decision and target scope. Do not start a parallel lifecycle or install another plugin implicitly. Read-only review stays read-only. Mandatory gates from project rules, the active Fable/Superpowers lifecycle, feature, First Pass Quality and ddd-api-standard remain mandatory when applicable. Missing required capabilities block only dependent work; an optional reviewer fallback cannot replace a required independent or human review.

| Highload stage | Contribution to the selected lifecycle | Retained specialist checks |
| --- | --- | --- |
| G0 | scope lock, evidence intake | DDD Gate 0; actual source/revision, Task Lock and DoneWhen if applicable |
| G1 | discovery and baseline | DDD Gates 0–1, contracts/domain/runtime evidence; Perun R1 before G2 |
| G2 | design and alternatives | DDD Gates 2–3, pattern decision, approved ADR |
| G3 | implementation planning | DDD Gates 3–4, Perun R2 on plan/contracts before G4, required approval/data preflight |
| G4 | authorized execution | DDD Gate 4, FastAPI Deep Implementation where applicable, Task Lock, tests/data preflight |
| G5 | verification | DDD Gate 5 and production quality items, actual runtime/data and current-head CI |
| G6 | findings-first review | Perun R3 required for implementation, risk-based Compound, required independent/human review, freshness after edits |
| G7 | handoff | applicable project finalization, explicit owner decisions, unresolved gates |

This table maps contributions, not equivalent passes. Keep each underlying requirement and its source-specific status, evidence and revision. DDD `probable`/ `contradicted` are not confirmed; record the original status and map to unverified/failed as appropriate. Record justified not_applicable separately; it is not fabricated evidence. One tracker may hold all records, linked by IDs; preserve existing task locks and receipts. G7 reporting incomplete work never implies production readiness. A human must review migrations where the normative DDD standard requires it.

## Action scope

Record grants per action and actual target, environment, scope, source and constraints: edit, commit, push, create/update PR, merge, deploy, live load, migration, cutover, destructive contract, external transfer and SLO change. A commit or publication requires explicit applicable authorization; a connector's compound write requires all effects to be granted. A plan or decision reference is not authorization. Do not infer deployment from implementation. Protect credentials and sensitive data; do not broaden access to collect evidence. An approval for one phase, environment or dataset does not authorize another. If a necessary operation is not granted, block that operation while continuing independent safe work.

## Route composition

Treat explicit review-only and side-effect constraints as overarching. Apply security-sensitive execution when access, secrets or sensitive data are involved; select the highload skill as the primary specialist for brownfield decomposition, highload, streaming and migration. Add DDD API gates for domain/API risk, security for trust boundaries, migration/data safeguards for any data-affecting operation, and project review/handoff where required. General feature and generic review routes contribute to the one selected lifecycle rather than replacing specialist checks. Prefer project-local equivalent skills only under the verified source and conflict rules. If two requirements conflict, record both and their owners, apply the stricter compatible rule and block affected action pending resolution.

When Fable is selected, apply its pinned Gigma specialist routing contract before design. Native activation, source read and phase application are distinct. See [review checkpoints](review-checkpoints.md). DDD API Standard remains normative for applicable API/data risk; FastAPI Deep Implementation contributes execution. Retain one lifecycle and tracker. The verified active Fable role contract governs reviewer models/efforts. Missing mandatory sources or reviewers block dependent gates; Compound never substitutes for independent review.
