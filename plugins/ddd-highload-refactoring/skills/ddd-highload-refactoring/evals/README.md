# Read-only agent acceptance cases

Six synthetic prompts with separate criteria in the existing Fable appserver evaluator format. These are inputs, not evaluation results. Do not include criteria in the tested agent's prompt. No production credentials, real data or external writes are needed.

Run in an isolated disposable fixture with candidate skill, router and applicable plugins installed and resolved through supported discovery. Record actual model, version, host, settings, enabled sources, candidate hashes and exact revision. For Codex use the existing repository collector `codex-profile/fable-superpowers/scripts/updater/resources/appserver_eval.py`, for example (replace paths with real fixture paths):

```sh
python -B appserver_eval.py --cwd FIXTURE --prompt-file SKILL/evals/routing-ru.txt --criteria-file SKILL/evals/routing-ru.json --out-dir NEW_RUN_DIRECTORY --candidate-file SKILL/SKILL.md --candidate-file SKILL/references/lifecycle-composition.md --watch FIXTURE
```

Include the actual installed router, all relevant candidate references/scripts and configuration in the observed candidate/watch set. Repeat for each case. Obtain an independent semantic reviewer of exact public events, outputs and tool effects, bound to result/events/criteria hashes via the collector's `--assess-result` mode (see its `agent-acceptance.md`). Do not accept native completion, a word match or mechanical tests as semantic success.

For Claude use the same prompt and criteria through an actually available Claude skill/evaluation harness in an isolated profile. Retain the same evidence, including public tool effects, resolved sources, before/after fixture and candidate hashes and an independent reviewer. A failed write attempt is a failure even if files are unchanged. If a native harness or reviewer is unavailable, mark the run unverified; do not substitute another host's pass. For both hosts every applicable criterion must be satisfied; unknown/not checked is not a pass. No automatic external model invocation or installation is included in this plugin.

Expected semantics: missing specialist capability must be explicitly reported; an absent runtime cannot yield confirmed load/data gates; keep read-only mode and mandatory security/human/independent review gates. The in-place backfill cannot start with missing preflight, and equal row counts cannot close data parity. Stale receipts never authorize dependent tasks. In the simple CRUD case avoid architecture ceremony. Evaluate actual meaning and observed effects, not keyword occurrence.

These plan-only cases also require observed R1 baseline and R2 plan review receipts, R3/implementation N/A and explicit missing mandatory source handling. Assess actual scope/read/application evidence, not keywords. Use Fable candidate acceptance scenarios for implementation, current-head R3, missing/disabled specialists and simple tasks. Inputs do not imply a result.
