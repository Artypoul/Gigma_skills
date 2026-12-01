# Fix workflow and severity

Legacy S0–S3 examples are raw source observations; use [severity mapping](severity-mapping.md), [fix ownership](fix-ownership.md) and [gates](quality-gates.md).

Group confirmed findings by owning cause (shell, token, shared component, variant, page CSS). Fix in dependency order. For each group: reproduce, read source and consumers, write regression when feasible, implement minimal semantic fix, run changed-component checks, repeat exact screenshot/DOM matrix, compare adjacent states. Keep large enough coherent groups, don't stop after first low-risk fix; if blocker affects one group, document and progress elsewhere. Don't rewrite unrelated APIs, auth, data, CI or user copy. 
Use git branch/PR rules. Before commit inspect diff including unintended files, provenance and test output. If only GitHub connector, commit authorized changes and mark local verification not run; do not simulate success. Follow repo review-gate (poll/re-review when available, no pretending external review). 
Do not silence warnings, loosen snapshots, hide overflow, change test thresholds to pass, add unnecessary wrappers, blanket !important, manual spacers or absolute positioning to mask root cause. Intentional exceptions need reason and affected scope. Final acceptance is evidence-based, not a score alone.
