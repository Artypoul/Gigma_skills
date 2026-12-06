# Synthetic scenario details (append to existing matrix)

Use existing requirement/scenario IDs, statuses and evidence types. This is a view, not an additional state store or acceptance gate.

| Requirement / Scenario | Real path / modeled boundary | Initial state & source | Event order / seed | Fault and observed trigger | Independent oracle & forbidden effects | Required evidence / test ID | Actual status |
| --- | --- | --- | --- | --- | --- | --- | --- |
| R-01 / S-01 | actual entry point / isolated transport | approved fixture | fixed replay + bounded seed set | response lost after durable commit | same result on retry; one write; no foreign data | RED + GREEN for defect; named test | PLANNED |

Replay receipt: exact candidate revision; test/fixture digest; runner/environment/clock; seed; materialized schedule and original failing artifact; actual trigger, outcomes and assertions; cleanup; limits; scope of modeled vs real claims. Record actual observed evidence only. Keep an unmet requirement open.
