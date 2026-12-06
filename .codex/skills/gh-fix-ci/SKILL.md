---
name: "gh-fix-ci"
description: "Use when a user asks to debug or fix failing GitHub PR checks that run in GitHub Actions; inspect checks and logs through the authorized GitHub route, classify test or infrastructure failure, draft a fix plan, and implement only after explicit approval. Treat external providers (for example Buildkite) as out of scope and report only the details URL."
---


# Gh Pr Checks Plan Fix

## Overview

Locate failing PR checks and fetch actionable GitHub Actions logs through the authorized route. Reuse an approved plan or prepare a focused fix plan, and implement only with the applicable approval. CLI authentication is required only for the CLI route; an authorized GitHub connector does not require `gh` authentication.

## Route and test engineering guard

The CLI instructions below apply only when the user has authorized CLI. For a GitHub-only request, use the actual connected GitHub tools to resolve the PR head, run/attempt/event, job and checkout, then read the failing log and required test source. Follow the common steps 4–8 using that connector; the CLI-only steps 1–3 are not prerequisites for this route. Do not request CLI installation/authentication or fall back to shell in that mode. If an operation is unavailable, report the exact gap; do not invent the result. A review or plan-only request does not authorize edits, CI reruns or publication. Reuse an approved plan instead of creating a second one.

Before proposing a fix, classify the actual cause. For a test assertion/coverage failure, skipped/missing required test, changed behavior/contract or stale acceptance evidence, resolve and fully read the verified qualified `development-workflow:test-engineering` skill. Use the existing plan/DoneWhen, affected Design before edits and Trace on actual candidate evidence after authorized checks. Preserve the required test's independent oracle, original failure, discovery and assertions; no weakening, skips or threshold changes just to get green. A proven runner/install/network/configuration failure unrelated to behavior or test contracts may be N/A for that repair, but missing execution is not PASS. Keep the existing review and CI gates; do not start a parallel test lifecycle.

## Inputs

- `repo`: path inside the repo (default `.`)
- `pr`: PR number or URL (optional; defaults to current branch PR)
- An authorized GitHub connector, or `gh` authentication when CLI is explicitly allowed

## Quick start (authorized CLI only)

- `python "<path-to-skill>/scripts/inspect_pr_checks.py" --repo "." --pr "<number-or-url>"`
- Add `--json` if you want machine-friendly output for summarization.

## Workflow

### Steps 1–3 (authorized CLI only)

1. Verify gh authentication.
   - Run `gh auth status` in the repo.
   - If unauthenticated, ask the user to run `gh auth login` (ensuring repo + workflow scopes) before proceeding.
2. Resolve the PR.
   - Prefer the current branch PR: `gh pr view --json number,url`.
   - If the user provides a PR number or URL, use that directly.
3. Inspect failing checks (GitHub Actions only).
   - Preferred: run the bundled script (handles gh field drift and job-log fallbacks):
     - `python "<path-to-skill>/scripts/inspect_pr_checks.py" --repo "." --pr "<number-or-url>"`
     - Add `--json` for machine-friendly output.
   - Manual fallback:
     - `gh pr checks <pr> --json name,state,bucket,link,startedAt,completedAt,workflow`
       - If a field is rejected, rerun with the available fields reported by `gh`.
     - For each failing check, extract the run id from `detailsUrl` and run:
       - `gh run view <run_id> --json name,workflowName,conclusion,status,url,event,headBranch,headSha`
       - `gh run view <run_id> --log`
     - If the run log says it is still in progress, fetch job logs directly:
       - `gh api "/repos/<owner>/<repo>/actions/jobs/<job_id>/logs" > "<path>"`
### Common steps 4–8 (authorized connector or CLI)

4. Scope non-GitHub Actions checks.
   - If `detailsUrl` is not a GitHub Actions run, label it as external and only report the URL.
   - Do not attempt Buildkite or other providers; keep the workflow lean.
5. Summarize failures for the user.
   - Provide the failing check name, run URL (if any), and a concise log snippet.
   - Call out missing logs explicitly.
6. Create a plan.
   - Reuse the approved plan where available; otherwise use `create-plan` if available or a concise inline plan. Include any affected Test Engineering Design and preserve approval boundaries.
7. Implement after approval.
   - Apply the approved plan within scope. When fixing an existing PR, use that same branch; publication requires authorization. Do not create another PR by default.
8. Recheck status.
   - After changes, obtain actual authorized checks and review evidence via the selected route. Confirm the tested checkout is the agreed candidate and complete affected Trace before claiming acceptance; report unavailable, stale or queued checks as open.

## Bundled Resources

### scripts/inspect_pr_checks.py

Fetch failing PR checks, pull GitHub Actions logs, and extract a failure snippet. Exits non-zero when failures remain so it can be used in automation.

Usage examples:
- `python "<path-to-skill>/scripts/inspect_pr_checks.py" --repo "." --pr "123"`
- `python "<path-to-skill>/scripts/inspect_pr_checks.py" --repo "." --pr "https://github.com/org/repo/pull/123" --json`
- `python "<path-to-skill>/scripts/inspect_pr_checks.py" --repo "." --max-lines 200 --context 40`
