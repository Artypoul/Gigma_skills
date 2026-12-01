# Evidence ledger
| ID | Gate / slice | Claim | Status | Revision | Environment / workload | Command / artifact / source | Observed result | Limitations |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| E-001 | G0 | Source pinned | unverified | | | | | |

For each failed/blocked gate: cause, impacted dependent tasks, next safe action, owner/decision needed. Invalidate affected evidence on revision/config/schema drift; keep history. Never replace unverified with confirmed without actual result.

Record applicable R1/G1 (baseline), R2/G3 (plan), R3/G6 (final diff) separately with source identity/path/digest, plan or exact code revision, coverage, findings/verdict and limits. FastAPI contributor application at G4 and independent reviewer evidence are separate. A skill read or activation gateway alone is not a review receipt.
