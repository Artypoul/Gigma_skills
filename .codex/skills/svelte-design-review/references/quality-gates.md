# Quality gates

One visual score: layout 20, spacing 15, responsive 15, typography/alignment/consistency/hierarchy 10 each, accessibility/interaction 5 each. Grade 0–4 only with current evidence for every declared applicable case. Report measured points/evaluated weight and evaluated/applicable weight. Complete normalized /100 only with full coverage; exclude justified N/A, not missing evidence. Upstream scores stay raw. Default visual threshold 90. No unresolved confirmed P0/P1, introduced material regressions or unapproved contract gaps.

Separate provenance, technical and review gates require actual current evidence. A high visual score cannot hide a technical blocker. Diagnostic collection success does not equal ship approval. Missing required checks = not ready. Record whether review is independent or self-review; no claim of product readiness instead of owner.

Predeclare required technical checks (check_id/status/reason/evidence_ids); a passing check cannot substitute for a missing required build or test. Record review_kind and whether independence is required. Do not waive P0 technical/security/data loss by an accepted exception. A verified fix needs current evidence for every affected/regression case and applicable visual/technical domains. CLI verifies artifact bytes before readiness.
