#!/usr/bin/env python3
"""Read-only structure/history checker; never verifies live data or authorizes actions."""
import argparse
import json
import re
import sys
from collections import deque
from pathlib import Path

GATES = tuple(f"G{i}" for i in range(8))
STATUSES = ("confirmed", "unverified", "blocked", "failed")
TASK_STATES = ("pending", "in_progress", "blocked", "verified", "cancelled")
TASK_KINDS = ("work", "data_change", "cutover", "contract")
DATA_KINDS = TASK_KINDS[1:]
SHA = re.compile(r"[0-9a-f]{40}")
# Extension fields are plan content unless explicitly classified as mutable state.
TASK_STATE_FIELDS = frozenset({
    "status", "evidence_ids", "verified_sha", "blocker", "next_action",
    "decision_id", "cancellation_reason", "data_preservation_record",
    "preflight_evidence_ids", "depends_on", "dependency_change_decision_id",
})


class ManifestError(ValueError):
    pass


def require(condition, message):
    if not condition:
        raise ManifestError(message)


def nonempty(value):
    return isinstance(value, str) and bool(value.strip())


def identifier(value):
    return nonempty(value) and value == value.strip()


def sha(value):
    return isinstance(value, str) and SHA.fullmatch(value) is not None


def array(value, label):
    require(isinstance(value, list), f"{label} must be an array")
    return value


def ids(value, label):
    result = array(value, label)
    require(all(identifier(x) for x in result), f"{label} contains an invalid ID")
    require(len(set(result)) == len(result), f"{label} contains duplicate IDs")
    return result


def records(value, label):
    result = {}
    for item in array(value, label):
        require(isinstance(item, dict), f"{label} entries must be objects")
        key = item.get("id")
        require(identifier(key), f"{label} entry has an invalid ID")
        require(key not in result, f"{label} duplicate ID: {key}")
        result[key] = item
    return result


def fields(record, names, label):
    for name in names:
        require(nonempty(record.get(name)), f"{label}.{name} must be nonempty text")


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, f"duplicate JSON key: {key}")
        result[key] = value
    return result


def reject_constant(value):
    raise ManifestError(f"non-standard JSON constant: {value}")


def load_manifest(path):
    return json.loads(
        Path(path).read_text(encoding="utf-8-sig"),
        object_pairs_hook=unique_object,
        parse_constant=reject_constant,
    )


def validate_manifest(manifest, actual_head=None):
    """Return structural candidates, not execution permission or factual proof."""
    require(isinstance(manifest, dict), "manifest must be an object")
    require(type(manifest.get("schema_version")) is int and manifest["schema_version"] == 1,
            "unsupported schema_version")
    require(manifest.get("mode") in ("audit", "plan", "implement"), "invalid mode")
    require(all(k in manifest for k in ("repository", "baseline_sha", "current_sha")),
            "missing repository/baseline_sha/current_sha")
    baseline, current = manifest["baseline_sha"], manifest["current_sha"]
    pinned = sha(baseline) and sha(current) and nonempty(manifest["repository"])
    blank = baseline is None and current is None and manifest["repository"] is None
    require(pinned or blank, "repository and both full commit SHAs must be pinned together")
    if actual_head is not None:
        require(sha(actual_head), "--head must be a full lowercase Git SHA")
        require(pinned and current == actual_head, "manifest HEAD differs from actual HEAD; reopen affected evidence")

    tasks = records(manifest.get("tasks"), "tasks")
    evidence = records(manifest.get("evidence"), "evidence")
    decisions = records(manifest.get("decision_locks"), "decision_locks")
    gates = records(manifest.get("gates"), "gates")
    require(set(gates) == set(GATES), "manifest must contain exactly G0-G7")
    require(not set(tasks).intersection(gates), "task IDs must not collide with gate IDs")
    require(pinned or (manifest["mode"] == "plan" and not tasks and not evidence and not decisions
                       and all(g.get("status") == "unverified" for g in gates.values())),
            "only an empty plan template may have unpinned revisions")

    for key, decision in decisions.items():
        fields(decision, ("decision", "source"), f"decision {key}")
    subjects = set(tasks) | set(gates)
    for key, record in evidence.items():
        label = f"evidence {key}"
        fields(record, ("subject", "claim", "source", "result", "scope", "limitations"), label)
        require(record["subject"] in subjects, f"{label} has an unknown subject")
        require(record.get("status") in STATUSES, f"{label} has an invalid status")
        require(sha(record.get("revision")), f"{label} needs an exact revision")

    def check_refs(record, subject, expected=None, field="evidence_ids"):
        refs = ids(record.get(field), f"{subject}.{field}")
        if expected is not None:
            require(bool(refs), f"{subject} needs {expected} evidence")
        for key in refs:
            require(key in evidence, f"{subject} references missing evidence {key}")
            item = evidence[key]
            require(item["subject"] == subject, f"{subject} references evidence for a different subject: {key}")
            if expected is not None:
                require(item["status"] == expected and item["revision"] == current,
                        f"{subject} needs current {expected} evidence: {key}")
        return refs

    for key, gate in gates.items():
        status = gate.get("status")
        require(status in STATUSES, f"{key} has an invalid status")
        check_refs(gate, key, status if status in ("confirmed", "failed") else None)
        if status in ("blocked", "failed"):
            fields(gate, ("reason", "next_action"), key)

    children = {key: [] for key in tasks}
    indegree = {}
    dependencies = {}
    for key, task in tasks.items():
        fields(task, ("title",), f"task {key}")
        require(task.get("kind") in TASK_KINDS, f"{key} has an invalid kind")
        status = task.get("status")
        require(status in TASK_STATES, f"{key} has an invalid status")
        deps = ids(task.get("depends_on"), f"{key}.depends_on")
        dependencies[key] = deps
        indegree[key] = len(deps)
        for dep in deps:
            require(dep in tasks, f"{key} references missing dependency {dep}")
            children[dep].append(key)
        check_refs(task, key, "confirmed" if status == "verified" else None)
        if status == "verified":
            require(task.get("verified_sha") == current, f"{key} has a stale verified_sha")
        else:
            require(task.get("verified_sha") is None, f"{key} must clear verified_sha when reopened")
        if status == "blocked":
            fields(task, ("blocker", "next_action"), key)
        if status == "cancelled":
            fields(task, ("cancellation_reason", "decision_id"), key)
            require(task["decision_id"] in decisions, f"{key} needs a recorded cancellation decision")
        if task["kind"] in DATA_KINDS:
            # References alone do not prove safety or authorize a write.
            # Preflight receipts are distinct from final verification receipts.
            if status in ("in_progress", "verified"):
                fields(task, ("decision_id", "data_preservation_record"), key)
                require(task["decision_id"] in decisions, f"{key} needs a recorded owner decision")
                preflight = check_refs(task, key, "confirmed", "preflight_evidence_ids")
                if status == "verified":
                    require(not set(preflight).intersection(task["evidence_ids"]),
                            f"{key} needs distinct preflight and final evidence")
            elif "preflight_evidence_ids" in task:
                check_refs(task, key, field="preflight_evidence_ids")
        else:
            require(not task.get("preflight_evidence_ids") and not task.get("data_preservation_record"),
                    f"{key} must classify data-affecting operations as data_change/cutover/contract")
        if status in ("in_progress", "verified"):
            for dep in deps:
                require(tasks[dep].get("status") == "verified",
                        f"{key} has an unverified prerequisite {dep}")

    # Kahn's algorithm avoids recursion depth failures on large project plans.
    queue = deque(key for key, degree in indegree.items() if degree == 0)
    visited = 0
    while queue:
        key = queue.popleft()
        visited += 1
        for child in children[key]:
            indegree[child] -= 1
            if indegree[child] == 0:
                queue.append(child)
    require(visited == len(tasks), "task dependency graph contains a cycle")

    # G7 can report an incomplete implementation; it is not a readiness gate.
    # Work candidates require the planning gates and an explicitly observed HEAD.
    # Data-changing candidates always remain separately owner-gated.
    ready, owner_gated = [], []
    head_checked = actual_head is not None
    planning_confirmed = all(gates[g]["status"] == "confirmed" for g in GATES[:4])
    if head_checked and manifest["mode"] == "implement" and planning_confirmed:
        for key, task in tasks.items():
            if task["status"] == "pending" and all(tasks[d]["status"] == "verified" for d in dependencies[key]):
                (ready if task["kind"] == "work" else owner_gated).append(key)
    return {
        "valid": True,
        "head_checked": head_checked,
        "planning_gates_confirmed": planning_confirmed,
        "ready_work_candidates": ready,
        "owner_gated_candidates": owner_gated,
        "execution_authorized": False,
    }


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False)


def validate_history(previous, current):
    """Verify retained IDs and immutable evidence/decision records against a trusted snapshot."""
    validate_manifest(previous)
    validate_manifest(current)
    if previous["repository"] is not None:
        require(previous["repository"] == current["repository"], "repository changed across snapshots")
        require(previous["baseline_sha"] == current["baseline_sha"], "baseline changed across snapshots")
    for section in ("tasks", "evidence", "decision_locks"):
        before = records(previous[section], section)
        after = records(current[section], section)
        for key, record in before.items():
            require(key in after, f"history lost {section} ID {key}; retain the record")
            if section != "tasks":
                require(canonical(record) == canonical(after[key]),
                        f"history rewrote {section} ID {key}; append a new record instead")
            else:
                new = after[key]
                old_plan = {k: v for k, v in record.items() if k not in TASK_STATE_FIELDS}
                new_plan = {k: v for k, v in new.items() if k not in TASK_STATE_FIELDS}
                for field, value in old_plan.items():
                    require(field in new_plan and canonical(value) == canonical(new_plan[field]),
                            f"task plan content changed: {key}.{field}; cancel and add a new task")
                if new_plan.keys() != old_plan.keys():
                    require(new["status"] in ("pending", "blocked"),
                            f"new plan content for {key} requires reopening the task")
                if nonempty(record.get("data_preservation_record")):
                    require(record["data_preservation_record"] == new.get("data_preservation_record"),
                            f"data preservation record changed: {key}; retain the reference and cancel/replan if needed")
                if record["depends_on"] != new["depends_on"]:
                    decision = new.get("dependency_change_decision_id")
                    require(identifier(decision) and decision in records(current["decision_locks"], "decision_locks")
                            and decision not in records(previous["decision_locks"], "decision_locks"),
                            f"dependency change for {key} needs a new recorded decision")
                    require(new["status"] not in ("in_progress", "verified"),
                            f"dependency change for {key} requires reopening the task")
                if record["status"] == "cancelled":
                    require(new["status"] == "cancelled", f"cancelled task {key} must remain in history")
                    require(new["decision_id"] == record["decision_id"]
                            and new["cancellation_reason"] == record["cancellation_reason"],
                            f"cancelled task {key} decision/reason changed")
                    require(canonical(record) == canonical(new),
                            f"cancelled task {key} must remain unchanged in history")

    # A same-revision recheck can change a predecessor result without changing
    # Git HEAD (e.g. runtime/config drift). Old downstream receipts are not proof.
    if previous["current_sha"] == current["current_sha"]:
        old_tasks = records(previous["tasks"], "tasks")
        new_tasks = records(current["tasks"], "tasks")
        old_evidence = records(previous["evidence"], "evidence")
        changed = set()
        for key, old in old_tasks.items():
            new = new_tasks[key]
            if old["status"] != "verified":
                continue
            changed_receipts = (set(old["evidence_ids"]) != set(new["evidence_ids"])
                                or set(old.get("preflight_evidence_ids", [])) !=
                                set(new.get("preflight_evidence_ids", [])))
            if new["status"] != "verified" or changed_receipts:
                changed.add(key)
                if new["status"] == "verified":
                    require(bool(set(new["evidence_ids"]) - set(old_evidence)),
                            f"changed verification for {key} requires new final evidence")
        children = {key: [] for key in new_tasks}
        for key, task in new_tasks.items():
            for parent in task["depends_on"]:
                children[parent].append(key)
        queue = deque(changed)
        seen = set(changed)
        while queue:
            parent = queue.popleft()
            for child in children[parent]:
                task = new_tasks[child]
                old = old_tasks.get(child)
                if old is not None and old["status"] == "verified" and task["status"] == "verified":
                    require(bool(set(task["evidence_ids"]) - set(old_evidence)),
                            f"dependent {child} needs new evidence after predecessor verification changed")
                if child not in seen:
                    seen.add(child)
                    queue.append(child)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--head", help="actual full commit SHA obtained separately from Git or connector")
    parser.add_argument("--previous", type=Path, help="trusted preceding manifest snapshot")
    args = parser.parse_args(argv)
    try:
        manifest = load_manifest(args.manifest)
        result = validate_manifest(manifest, args.head)
        if args.previous is not None:
            require(not args.manifest.samefile(args.previous),
                    "--previous must be a distinct trusted snapshot, not the current file")
            validate_history(load_manifest(args.previous), manifest)
        result["history_checked"] = args.previous is not None
    except (OSError, UnicodeError, ValueError, RecursionError) as exc:
        print(f"Invalid manifest: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
