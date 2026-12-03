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


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _match(pattern, value):
    return isinstance(value, str) and pattern.fullmatch(value) is not None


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


def _receipt_ok(record, kind, row, digest, required_digest, candidate):
    if not isinstance(record, dict):
        return False
    if (record.get("kind") != kind or record.get("test_id") != row["test_id"]
            or record.get("scenario_digest") != digest
            or record.get("criterion_digest") != required_digest
            or not _match(REVISION, record.get("revision"))
            or not all(_text(record.get(k)) for k in ("tool", "run_ref", "observation"))):
        return False
    if kind == "RED":
        return (record["revision"] != candidate and record.get("result") == "FAILED"
                and record.get("red_mode") in ("BASELINE", "INVERTED_FIX")
                and record.get("failure_kind") == "EXPECTED_BEHAVIOR"
                and _text(record.get("failure_reason")))
    return record["revision"] == candidate and record.get("result") == "PASSED"


def _scenario(row, criteria, candidate, errors):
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
    if status != "PASSED":
        return False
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
        if len(matches) != 1 or not _receipt_ok(matches[0], kind, row, digest, required_digest, candidate):
            errors.append(f"{key}: missing, stale, conflicting or invalid {kind} receipt")
    return len(errors) == start


def _changes(records, errors):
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
        result[key] = record
    return result


def _compare_baseline(baseline, criteria, scenarios, decisions, errors):
    if not isinstance(baseline, dict) or type(baseline.get("schema_version")) is not int \
            or baseline["schema_version"] != 1 or not _match(REVISION, baseline.get("candidate_revision")):
        errors.append("baseline: invalid matrix identity")
        return
    # The frozen plan may still have open tests. Validate its shape and
    # declared evidence, not its completeness; an invalid baseline cannot
    # establish change integrity (including JSON bool vs int confusion).
    prior_result = assess(baseline, candidate_revision=baseline["candidate_revision"])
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
            changed = [k for k in protected if previous[k] != current[k]
                       and not (k == "test_digest" and previous[k] is None
                                and _match(DIGEST, current[k]))]
            if not changed:
                continue
            identity = (label, key)
            record = decisions.get(identity)
            if (record is None or record["before"] != {k: previous[k] for k in changed}
                    or record["after"] != {k: current[k] for k in changed}):
                errors.append(f"{label} {key}: baseline changed without matching decision")
            else:
                used.add(identity)
    for key in decisions.keys() - used:
        errors.append(f"{key}: decision does not match an observed baseline change")


def assess(matrix, *, candidate_revision, baseline=None):
    """Return consistency/open obligations; never return READY or verified evidence."""
    errors = []
    opened, cancelled, waived, not_applicable = [], [], [], []
    if not isinstance(matrix, dict):
        errors.append("matrix: expected an object")
        matrix = {}
    if type(matrix.get("schema_version")) is not int or matrix.get("schema_version") != 1:
        errors.append("schema_version: expected integer 1")
    if (not _match(REVISION, candidate_revision)
            or not _match(REVISION, matrix.get("candidate_revision"))
            or matrix.get("candidate_revision") != candidate_revision):
        errors.append("candidate revision missing or does not match observed revision")
    criteria = _index(_list(matrix, "criteria", errors), "criteria", errors)
    scenarios = _index(_list(matrix, "scenarios", errors), "scenarios", errors)
    if not criteria:
        errors.append("criteria: at least one criterion is required")
    decisions = _changes(_list(matrix, "changes", errors), errors)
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
        if _scenario(row, criteria, candidate_revision, errors):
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("matrix", type=Path)
    parser.add_argument("--revision", required=True, help="independently observed candidate revision")
    parser.add_argument("--baseline", type=Path, help="frozen previous matrix, if available")
    args = parser.parse_args()
    try:
        matrix = json.loads(args.matrix.read_text(encoding="utf-8"))
        baseline = json.loads(args.baseline.read_text(encoding="utf-8")) if args.baseline else None
        if args.baseline and baseline is None:
            raise ValueError("baseline must not be null")
        result = assess(matrix, candidate_revision=args.revision, baseline=baseline)
    except (OSError, ValueError, UnicodeError) as exc:
        result = {"errors": [str(exc)], "open_required": [], "structurally_complete": False,
                  "baseline_checked": False, "evidence_verified": False}
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["structurally_complete"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
