"""Read-only consistency checker for a test matrix export, not a readiness gate.

Receipts are claims supplied by the caller. This module never executes or
authenticates them, verifies an owner decision, or determines product readiness.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path

FIELDS = (
    "id", "requirement_id", "required", "priority", "risk", "expected",
    "oracle", "level", "test_id", "change_kind", "required_evidence", "test_digest",
)
CRITERION_FIELDS = ("source", "required", "disposition")
SCENARIO_FIELDS = FIELDS[1:]
KINDS = ("RED", "GREEN", "CONTRACT", "NFR", "PROPERTY", "MUTATION", "FUZZ",
         "DIFFERENTIAL", "REVIEW", "STATIC")
RUNTIME_KINDS = ("GREEN", "CONTRACT", "NFR", "PROPERTY", "MUTATION", "FUZZ", "DIFFERENTIAL")
STATUSES = ("PLANNED", "NOT_RUN", "FAILED", "BLOCKED", "PASSED", "N/A", "WAIVED")
LEVELS = ("unit", "integration", "contract", "e2e", "security", "property", "fuzz",
          "mutation", "differential", "nfr", "static", "review")
CHANGE_KINDS = ("behavior", "regression", "characterization", "existing", "nfr")
REVISION = re.compile(r"(?:git:[0-9a-f]{40}|sha256:[0-9a-f]{64})\Z")
DIGEST = re.compile(r"sha256:[0-9a-f]{64}\Z")
IDENTIFIER = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]*\Z")


GITHUB_RUN = re.compile(
    r"https?://(?:(?:www\.)?github\.com/[^/]+/[^/]+/(?:actions/runs/[0-9]+|pull/[0-9]+/checks)"
    r"|api\.github\.com/repos/[^/]+/[^/]+/actions/(?:runs|jobs)/[0-9]+)(?:[/?#]|$)",
    re.IGNORECASE,
)


def _text(value):
    if not isinstance(value, str) or not value.strip():
        return False
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        return False
    return True


def _same_json(left, right):
    """JSON booleans and numbers are distinct even though True == 1 in Python."""
    if type(left) is not type(right):
        return False
    if isinstance(left, dict):
        return left.keys() == right.keys() and all(
            _same_json(value, right[key]) for key, value in left.items()
        )
    if isinstance(left, list):
        return len(left) == len(right) and all(
            _same_json(a, b) for a, b in zip(left, right)
        )
    return left == right


def _match(pattern, value):
    return isinstance(value, str) and pattern.fullmatch(value) is not None


def _revision(value):
    # All-zero Git OIDs are sentinels, not commits; reserve the equivalent
    # snapshot placeholder too. A well-formed identifier is not authenticity.
    return _match(REVISION, value) and value.split(":", 1)[1].strip("0") != ""


def _decision(value):
    return isinstance(value, dict) and all(_text(value.get(k)) for k in
                                          ("authority", "reference", "reason"))


def _list(obj, name, errors):
    value = obj.get(name)
    if not isinstance(value, list):
        errors.append(f"{name}: expected an array")
        return []
    return value


def _index(rows, label, errors):
    result = {}
    for i, row in enumerate(rows):
        if not isinstance(row, dict) or not _match(IDENTIFIER, row.get("id")):
            errors.append(f"{label}[{i}]: invalid object or id")
            continue
        key = row["id"]
        if key in result:
            errors.append(f"{label}: duplicate id {key}")
            continue
        result[key] = row
    return result


def scenario_digest(row):
    """Fingerprint of the declared scenario, not of verified test execution."""
    payload = json.dumps({k: row[k] for k in FIELDS}, ensure_ascii=False,
                         sort_keys=True, separators=(",", ":")).encode("utf-8")
    return "sha256:" + hashlib.sha256(payload).hexdigest()


def criterion_digest(criterion):
    """Fingerprint of the declared requirement identity and source."""
    payload = json.dumps({k: criterion[k] for k in ("id", *CRITERION_FIELDS)},
                         ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return "sha256:" + hashlib.sha256(payload).hexdigest()


def _git_oid(value):
    return isinstance(value, str) and _revision("git:" + value)


def _github_context_ok(context, revision):
    if not isinstance(context, dict) or not _git_oid(context.get("checkout_sha")):
        return False
    event = context.get("event")
    if not isinstance(event, str) or re.fullmatch(r"[a-z][a-z0-9_]*", event) is None:
        return False
    head = context.get("pr_head_sha")
    if (event.startswith("pull_request") or head is not None) and not _git_oid(head):
        return False
    return revision == "git:" + context["checkout_sha"]


def _receipt_ok(record, kind, row, digest, required_digest, candidate, historical):
    if not isinstance(record, dict):
        return False
    if (record.get("kind") != kind or record.get("test_id") != row["test_id"]
            or record.get("scenario_digest") != digest
            or record.get("criterion_digest") != required_digest
            or not _revision(record.get("revision"))
            or not all(_text(record.get(k)) for k in ("tool", "run_ref", "observation"))):
        return False
    if "github_actions" in record:
        if not _github_context_ok(record["github_actions"], record["revision"]):
            return False
    elif not historical:
        source = record["tool"].lower().replace("-", " ").replace("_", " ").strip()
        if source in ("github actions", "githubactions") or GITHUB_RUN.match(record["run_ref"]):
            return False
    if kind == "RED":
        return (record["revision"] != candidate and record.get("result") == "FAILED"
                and record.get("red_mode") in ("BASELINE", "INVERTED_FIX")
                and record.get("failure_kind") == "EXPECTED_BEHAVIOR"
                and _text(record.get("failure_reason")))
    return record["revision"] == candidate and record.get("result") == "PASSED"


def _observation_shape_ok(record):
    """Incomplete historical observations may omit unknown fields, not invent types."""
    if record.get("kind") not in KINDS or not _text(record.get("result")):
        return False
    if record.get("revision") is not None and not _revision(record["revision"]):
        return False
    for field in ("scenario_digest", "criterion_digest"):
        if record.get(field) is not None and not _match(DIGEST, record[field]):
            return False
    return all(record.get(field) is None or _text(record[field]) for field in (
        "test_id", "tool", "run_ref", "observation", "red_mode", "failure_kind",
        "failure_reason",
    ))


def _scenario(row, criteria, candidate, errors, historical):
    key = row["id"]
    start = len(errors)
    for field in ("requirement_id", "risk", "expected", "oracle", "test_id"):
        if not _text(row.get(field)):
            errors.append(f"{key}: missing {field}")
    if not _match(IDENTIFIER, row.get("requirement_id")) or row["requirement_id"] not in criteria:
        errors.append(f"{key}: unknown requirement")
    if type(row.get("required")) is not bool:
        errors.append(f"{key}: required must be boolean")
    if row.get("priority") not in ("P0", "P1", "P2", "P3"):
        errors.append(f"{key}: invalid priority")
    if row.get("level") not in LEVELS or row.get("change_kind") not in CHANGE_KINDS:
        errors.append(f"{key}: invalid level or change_kind")
    status = row.get("status")
    if status not in STATUSES:
        errors.append(f"{key}: invalid status")
    if status in ("N/A", "WAIVED") and not _decision(row.get("decision")):
        errors.append(f"{key}: {status} needs decision")
    if _match(IDENTIFIER, row.get("requirement_id")):
        criterion = criteria.get(row["requirement_id"])
        if (criterion is not None and criterion.get("disposition") == "CANCELLED"
                and status not in ("N/A", "WAIVED")):
            errors.append(f"{key}: cancelled requirement needs explicit N/A or WAIVED disposition")
    if "test_digest" not in row or (row.get("test_digest") is not None
                                    and not _match(DIGEST, row.get("test_digest"))):
        errors.append(f"{key}: invalid test_digest")
    needed = row.get("required_evidence")
    valid_needed = (isinstance(needed, list) and bool(needed)
                    and all(isinstance(k, str) and k in KINDS for k in needed))
    if not valid_needed or len(needed) != len(set(needed)):
        errors.append(f"{key}: required_evidence must have unique supported kinds")
    elif row.get("change_kind") in ("behavior", "regression"):
        if not {"RED", "GREEN"}.issubset(needed) or row.get("level") in ("static", "review"):
            errors.append(f"{key}: behavior/regression requires real RED and GREEN")
    elif row.get("change_kind") == "nfr":
        if "NFR" not in needed:
            errors.append(f"{key}: NFR evidence required")
    elif not any(k in RUNTIME_KINDS for k in needed):
        errors.append(f"{key}: applicable scenario needs runtime evidence")
    evidence = row.get("evidence")
    if not isinstance(evidence, list) or not all(isinstance(e, dict) for e in evidence):
        errors.append(f"{key}: evidence must be an array of objects")
    elif status != "PASSED" and not all(_observation_shape_ok(e) for e in evidence):
        errors.append(f"{key}: malformed incomplete or historical evidence")
    if status != "PASSED":
        return False
    if row.get("level") in ("static", "review"):
        errors.append(f"{key}: static/review-only level cannot establish a runtime PASS")
    if len(errors) != start:
        return False
    if not _match(DIGEST, row.get("test_digest")):
        errors.append(f"{key}: PASSED requires observed test fingerprint")
        return False
    criterion = criteria[row["requirement_id"]]
    if (not _text(criterion.get("source")) or type(criterion.get("required")) is not bool
            or criterion.get("disposition") != "ACTIVE"):
        errors.append(f"{key}: PASSED requires valid active requirement identity")
        return False
    digest = scenario_digest(row)
    required_digest = criterion_digest(criterion)
    if len(evidence) != len(needed):
        errors.append(f"{key}: select exactly one receipt for each required kind")
        return False
    for kind in needed:
        matches = [e for e in evidence if e.get("kind") == kind]
        if len(matches) != 1 or not _receipt_ok(
                matches[0], kind, row, digest, required_digest, candidate, historical):
            errors.append(f"{key}: missing, stale, conflicting or invalid {kind} receipt")
    return len(errors) == start


def _valid_change_value(field, value):
    if field == "required":
        return type(value) is bool
    if field == "disposition":
        return value in ("ACTIVE", "CANCELLED")
    if field == "priority":
        return value in ("P0", "P1", "P2", "P3")
    if field == "level":
        return value in LEVELS
    if field == "change_kind":
        return value in CHANGE_KINDS
    if field == "requirement_id":
        return _match(IDENTIFIER, value)
    if field == "test_digest":
        return value is None or _match(DIGEST, value)
    if field == "required_evidence":
        return (isinstance(value, list) and bool(value)
                and all(isinstance(kind, str) and kind in KINDS for kind in value)
                and len(value) == len(set(value)))
    return _text(value)


def _changes(records, criteria, scenarios, errors):
    result = {}
    for i, record in enumerate(records):
        if (not _decision(record) or record.get("entity") not in ("criterion", "scenario")
                or not _match(IDENTIFIER, record.get("id"))
                or not isinstance(record.get("before"), dict)
                or not isinstance(record.get("after"), dict)):
            errors.append(f"changes[{i}]: incomplete decision")
            continue
        key = (record["entity"], record["id"])
        if key in result:
            errors.append(f"changes: duplicate decision for {key}")
            continue
        current, protected = ((criteria.get(key[1]), CRITERION_FIELDS)
                              if key[0] == "criterion"
                              else (scenarios.get(key[1]), SCENARIO_FIELDS))
        before, after = record["before"], record["after"]
        if (current is None or not before or before.keys() != after.keys()
                or not before.keys() <= set(protected)
                or any(not _valid_change_value(k, before[k])
                       or not _valid_change_value(k, after[k])
                       or _same_json(before[k], after[k])
                       or k not in current or not _same_json(after[k], current[k])
                       for k in before)):
            errors.append(f"changes[{i}]: invalid protected fields or current after value for {key}")
            continue
        result[key] = record
    return result


def _compare_baseline(baseline, criteria, scenarios, decisions, errors):
    if not isinstance(baseline, dict) or type(baseline.get("schema_version")) is not int \
            or baseline["schema_version"] != 1 or not _revision(baseline.get("candidate_revision")):
        errors.append("baseline: invalid matrix identity")
        return
    # The frozen plan may still have open tests. Validate its shape and
    # declared evidence, not its completeness; an invalid baseline cannot
    # establish change integrity (including JSON bool vs int confusion).
    # Legacy baselines predate checkout metadata. They detect contract drift;
    # their receipts are never used to establish a current pass.
    prior_result = _assess(baseline, baseline["candidate_revision"], None, historical=True)
    if prior_result["errors"]:
        errors.extend("baseline: " + error for error in prior_result["errors"])
        return
    used = set()
    for label, field, now, protected in (
        ("criterion", "criteria", criteria, CRITERION_FIELDS),
        ("scenario", "scenarios", scenarios, SCENARIO_FIELDS),
    ):
        old = _index(_list(baseline, field, errors), "baseline " + field, errors)
        if field == "criteria" and not old:
            errors.append("baseline: criteria cannot be empty")
        for key, previous in old.items():
            if key not in now:
                errors.append(f"{label} {key}: baseline id removed")
                continue
            current = now[key]
            if any(k not in previous or k not in current for k in protected):
                errors.append(f"{label} {key}: missing protected field")
                continue
            changed = [k for k in protected if not _same_json(previous[k], current[k])
                       and not (k == "test_digest" and previous[k] is None
                                and _match(DIGEST, current[k]))]
            if not changed:
                continue
            identity = (label, key)
            record = decisions.get(identity)
            if (record is None
                    or not _same_json(record["before"], {k: previous[k] for k in changed})
                    or not _same_json(record["after"], {k: current[k] for k in changed})):
                errors.append(f"{label} {key}: baseline changed without matching decision")
            else:
                used.add(identity)
    for key in decisions.keys() - used:
        errors.append(f"{key}: decision does not match an observed baseline change")


def assess(matrix, *, candidate_revision, baseline=None):
    """Return consistency/open obligations; never return READY or verified evidence."""
    return _assess(matrix, candidate_revision, baseline, historical=False)


def _assess(matrix, candidate_revision, baseline, *, historical):
    errors = []
    opened, cancelled, waived, not_applicable = [], [], [], []
    if not isinstance(matrix, dict):
        errors.append("matrix: expected an object")
        matrix = {}
    if type(matrix.get("schema_version")) is not int or matrix.get("schema_version") != 1:
        errors.append("schema_version: expected integer 1")
    if (not _revision(candidate_revision)
            or not _revision(matrix.get("candidate_revision"))
            or matrix.get("candidate_revision") != candidate_revision):
        errors.append("candidate revision missing or does not match observed revision")
    criteria = _index(_list(matrix, "criteria", errors), "criteria", errors)
    scenarios = _index(_list(matrix, "scenarios", errors), "scenarios", errors)
    if not criteria:
        errors.append("criteria: at least one criterion is required")
    decisions = _changes(_list(matrix, "changes", errors), criteria, scenarios, errors)
    for key, criterion in criteria.items():
        if not _text(criterion.get("source")) or type(criterion.get("required")) is not bool:
            errors.append(f"{key}: criterion needs source and boolean required")
        if criterion.get("disposition") not in ("ACTIVE", "CANCELLED"):
            errors.append(f"{key}: invalid criterion disposition")
        if criterion.get("disposition") == "CANCELLED":
            cancelled.append(key)
            if not _decision(criterion.get("decision")):
                errors.append(f"{key}: cancellation needs decision")
    valid_pass = set()
    for key, row in scenarios.items():
        if _scenario(row, criteria, candidate_revision, errors, historical):
            valid_pass.add(key)
        if row.get("status") == "WAIVED":
            waived.append(key)
        elif row.get("status") == "N/A":
            not_applicable.append(key)
    for key, criterion in criteria.items():
        if criterion.get("disposition") != "ACTIVE" or criterion.get("required") is not True:
            continue
        required_rows = [sid for sid, row in scenarios.items()
                         if row.get("requirement_id") == key and row.get("required") is True]
        if not required_rows or not all(sid in valid_pass for sid in required_rows):
            opened.append(key)
    if baseline is not None:
        _compare_baseline(baseline, criteria, scenarios, decisions, errors)
    return {
        "errors": errors, "open_required": sorted(opened), "cancelled": sorted(cancelled),
        "waived": sorted(waived), "not_applicable": sorted(not_applicable),
        "structurally_complete": not errors and not opened,
        "baseline_checked": baseline is not None, "evidence_verified": False,
    }


def _unique_json_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key: {key!r}")
        result[key] = value
    return result


def _reject_json_constant(value):
    raise ValueError(f"invalid JSON constant: {value}")


def _read_json(path):
    return json.loads(path.read_text(encoding="utf-8"),
                      object_pairs_hook=_unique_json_object,
                      parse_constant=_reject_json_constant)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("matrix", type=Path)
    parser.add_argument("--revision", required=True, help="independently observed candidate revision")
    parser.add_argument("--baseline", type=Path, help="frozen previous matrix, if available")
    args = parser.parse_args()
    try:
        matrix = _read_json(args.matrix)
        baseline = _read_json(args.baseline) if args.baseline else None
        if args.baseline and baseline is None:
            raise ValueError("baseline must not be null")
        result = assess(matrix, candidate_revision=args.revision, baseline=baseline)
    except (OSError, ValueError, UnicodeError, RecursionError) as exc:
        result = {"errors": [str(exc)], "open_required": [], "cancelled": [],
                  "waived": [], "not_applicable": [], "structurally_complete": False,
                  "baseline_checked": False, "evidence_verified": False}
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["structurally_complete"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
