---
name: ci-infrastructure
description: "Inspect CI infrastructure for failed, blocked, queued or slow checks, Gitea Actions, GitHub Actions, SSH runners, Docker, WSL and host resource contention. Use for «проверь раннеры», «почему завис CI», «прогони проверки на сервере» or «настрой удалённую сборку». Separate infrastructure failures from product and test failures and identify the smallest valid rerun."
---

# CI Infrastructure

Use the active project workflow and its permissions. Keep a status request read-only. Distinguish an installation request from a request to run tests. Never infer permission to move data, reboot, register a runner, change network access, publish a status, expose secrets or deploy from a request to diagnose a failure.

## Establish the execution path

1. Read the applicable project rules, workflow and runner configuration. Match the repository, event, requested branch, current PR head, actual checkout SHA (including a synthetic merge when relevant), job and attempt. In a separate CI repository also verify the source checkout inside the job. A workflow commit alone cannot identify the tested code.
2. Confirm the active service from recent runs, queue, runner heartbeat and matching labels. Check capabilities separately for listing, logs, dispatch and cancellation. An old service definition or a locally installed binary is insufficient reason to start a controller. Use the existing approved service for the project.
3. Resolve the service address from current configuration. Check reachability from the client, the runner and the job container as applicable. Loopback can identify three different machines. Verify checkout URLs and the operator's log link from their respective networks. Distinguish DNS, refusal, authentication, authorization and missing capabilities. Use an authorized API or SSH fallback only within scope. Reconcile a timed-out dispatch against the queue before submitting it again.
4. For authorized remote work, verify the host identity, account and isolated workspace before editing. Keep SSH for inspection and targeted commands, and use the scheduler for durable jobs when available. Keep privileged credentials outside untrusted PR jobs. Never print environment dumps, tokens, private keys or credential-bearing URLs. An SSH session ending does not establish a job's outcome.

## Check the machine before expensive work

- Inspect active jobs and their physical host, disk on the workspace volume, available RAM, swap pressure, VM/container limits, tool versions and expected peak usage from comparable runs. Check Windows and WSL together when they share the host. A per-runner worker limit does not coordinate independent runners.
- If allowed, run `python -B <skill-dir>/scripts/runner_snapshot.py` from the workspace on the machine being assessed. Use the bundled [read-only helper](scripts/runner_snapshot.py) where Python 3 is available. It reports bytes for local disk and OS counters only. On Linux, cgroup remaining is the visible root's finite v2 limit minus usage. Check nested and parent limits separately. Treat null as unknown. Do not sum guest and host memory or infer job safety from a single sample.
- On a constrained host, queue heavy builds, type checking and coverage behind one another. Keep timing benchmarks free of competing work. Use independent capacity for parallel work, or read logs and review diffs during the wait. Preserve the project's required acceptance configuration. Document any diagnostic change in workers, cache, limits or runner.
- Before a wide run, validate the workflow syntax, runner labels, checkout and smallest environment-sensitive test. For a test with a mock API, isolate inherited provider overrides in the fixture and restore them afterward. Preserve real endpoints in integration jobs.

## Classify the first failed step

| Evidence | Next decision |
| --- | --- |
| No runner or no executed steps | Check queue, labels, permissions, billing and provider annotations. Mark the check unexecuted until it actually runs. |
| Checkout, setup or cache failed | Verify service address, source revision, permissions and cache inputs. Repair the narrow cause before reusing outputs. |
| Runtime heap exhausted | Check process limits, peak usage and host headroom. Scope any authorized adjustment to the failing process. |
| Timeout, disconnect, exit 137 or 143 | Inspect cancellation records, process state, OS and container events. Keep the cause unknown until corroborated. Preserve work before any authorized restart. |
| Test assertion, contract or performance budget | Keep the original result. Route to test-engineering and the project's diagnosis workflow. Compare base and candidate under equivalent conditions. |

## Return evidence

Report tested revision, run/job/attempt, host class, first failed step, observed cause or unresolved hypothesis, affected checks and next action. Preserve first attempts and retries separately. Record partial equivalence when local jobs omit provider writes, signing or platform coverage. After an authorized repair, retest the failing boundary, then the required job on the actual candidate. Leave unexecuted requirements open. Reuse this evidence in the existing development pipeline.
