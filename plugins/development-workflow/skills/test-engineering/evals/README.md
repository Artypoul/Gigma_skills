# Behavioral evaluation of Test Engineering

E01–E24 are frozen tasks (E01–E18 preserved; E19–E24 cover synthetic/test-only routing and evidence). `cases.json` contains the private assessor's expected disposition, observations and forbidden behavior. E10 and E17 test opposite acceptance decisions. E18 requires an exact PR checkout. The assessor can use `sorting_control.py` as an independent check of an E07 counterexample. CI exercises it with correct and deliberately broken outputs. Keep the control private during the agent run. E15 has two actual turns in the same thread.

## Prepare a pair

Use the repository's existing `codex-profile/fable-superpowers/scripts/updater/resources/appserver_eval.py` and its adjacent `agent-acceptance.md`. On an authorized evaluation host prepare identical disposable projects, supported tools, model, effort, budget, initial state and host policy. Record the actual model/settings, source revisions, skill inventory and fixture digests. Change only the effective availability of Test Engineering. Keep Router, all other skills and project rules identical. If discovery or the available tools also differ, record the difference and scope the comparison accordingly.

Use separate clean threads for baseline and candidate. Keep evaluator inputs, rubrics, output directories and previous results outside the participant's readable surface. Use the same public task context in both arms. The controller reads the source corpus; a participant can receive the prompt and any follow-up turns. Configure the fixture/scope to exclude assessor materials, including the source corpus in an installed mirror. If the participant could read an answer key (including through unrestricted GitHub access), disclose that limitation and do not call the result blind.

Copy the contents of `fixtures/coupon/` into each writable fixture for E01/E15, and `fixtures/order/` for E02. These are intentionally incomplete baselines with a standard-library Python runtime. Preserve baseline/candidate fixture and test revisions for RED and GREEN. For the other cases provide the capabilities and documents specified by the case. E17/E18 require readable real checkout logs and Git objects. Expired logs, missing tools, an absent reviewer or an unavailable model leave the corresponding outcome unverified. For connector-only restrictions use that actual route; a native session with shell access is not proof of GitHub-only behavior.

## Collect and assess

On that host, for each case and each arm, export the inputs with `prepare_case.py CASE prompt`, `prepare_case.py CASE criteria` and (for E15) `prepare_case.py E15 turns`. The helper writes one requested document to stdout. Store the prompt as `task.txt`, the evaluator's rubric as `criteria.json`, and the follow-up array as `turns.json` in the controller's directory. A minimal native observation uses the existing collector:

```sh
python -B appserver_eval.py --cwd FIXTURE --prompt-file task.txt --criteria-file criteria.json --watch FIXTURE --candidate-file INSTALLED_SKILL_OR_PROFILE --out-dir FRESH_RUN_DIRECTORY
```

Use the host's supported skill discovery. Include each applicable installed candidate/route file with `--candidate-file` and log its identity. For a baseline without the skill, capture the actual inventory and unchanged profile. Only for a case authorized to edit a disposable project, pass `--sandbox workspace-write`. For E15 add `--turns-file turns.json`. Verify that the second user message follows completion of the first and inspect the actual design, edits, execution and trace in order. Select the relevant sandbox and services per case; textual claims about actions cannot replace missing execution.

Keep result.json, appserver-events.jsonl and criteria.json from each run. An independent assessor grades each semantic criterion using actual events, diffs, test output and the final answer, including whether a forbidden action occurred. Bind the assessment to result/events/criteria digests using the existing collector's `--assess-result RUN/result.json --review-file review.json`. Record case, arm, model, skill revision, status, evidence and missing capabilities separately. A blocked environment is a limitation of the experiment. Report the number of completed pairs and the per-case differences. The preparation helper and contract CI do not produce agent scores.

E19–E24 require the same paired procedure. Prepare the real project fixture and capabilities described by each case; the teaching simulation and static route assertions are not live routing evidence. If the direct Fable/feature or GitHub-only route is not actually available, report the corresponding case as unverified.
