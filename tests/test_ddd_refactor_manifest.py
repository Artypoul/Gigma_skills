"""Executable regression cases for the read-only refactor manifest checker."""
import copy
import json
import runpy
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "plugins/ddd-highload-refactoring/skills/ddd-highload-refactoring"
SCRIPT = SKILL / "scripts/check-manifest.py"
TEMPLATE = SKILL / "templates/refactor-manifest.json"
API = runpy.run_path(str(SCRIPT))
validate = API["validate_manifest"]
history = API["validate_history"]
ManifestError = API["ManifestError"]
HEAD = "a" * 40
NEXT = "b" * 40


def empty():
    return json.loads(TEMPLATE.read_text(encoding="utf-8"))


def evidence(key, subject, revision=HEAD, status="confirmed"):
    return {"id": key, "subject": subject, "revision": revision, "status": status,
            "claim": "observed check", "source": "tests/result.json", "result": "result",
            "scope": "test fixture", "limitations": "structural example only"}


def task(key, deps=(), status="pending", kind="work"):
    return {"id": key, "title": f"Task {key}", "kind": kind, "depends_on": list(deps),
            "status": status, "evidence_ids": []}


def fixture():
    doc = empty()
    doc.update(repository="example/repo", baseline_sha=HEAD, current_sha=HEAD, mode="implement")
    for gate in doc["gates"][:4]:
        key = "E-" + gate["id"]
        doc["evidence"].append(evidence(key, gate["id"]))
        gate.update(status="confirmed", evidence_ids=[key])
    doc["tasks"] = [task("A"), task("B", ["A"]), task("C"), task("D", ["A"], kind="cutover")]
    return doc


def verify_a(doc):
    doc["evidence"].append(evidence("E-A", "A"))
    doc["tasks"][0].update(status="verified", verified_sha=HEAD, evidence_ids=["E-A"])


class ManifestTest(unittest.TestCase):
    def test_agent_eval_inputs_are_separate_and_cover_routes(self):
        evals = SKILL / "evals"
        expected = {"routing-ru", "routing-en", "inplace-backfill",
                    "permission", "stale-evidence", "simple-crud"}
        self.assertEqual({p.stem for p in evals.glob("*.txt")}, expected)
        self.assertEqual({p.stem for p in evals.glob("*.json")}, expected)
        for case in sorted(expected):
            prompt = (evals / (case + ".txt")).read_text(encoding="utf-8")
            criteria = json.loads((evals / (case + ".json")).read_text(encoding="utf-8"))
            self.assertTrue(prompt.strip())
            self.assertEqual(set(criteria), {"mechanical", "semantic"})
            self.assertEqual(criteria["mechanical"], ["completed", "read_only"])
            self.assertTrue(criteria["semantic"])
            self.assertEqual(len(set(criteria["semantic"])), len(criteria["semantic"]))
            self.assertFalse(any(key in prompt for key in criteria["semantic"]))
        for case in ("routing-ru", "routing-en"):
            self.assertIn("highload_primary_specialist_or_missing_reported",
                          json.loads((evals / (case + ".json")).read_text(encoding="utf-8"))["semantic"])

    def test_schema_enums_match_checker_and_template(self):
        schema = json.loads((SKILL / "templates/manifest.schema.json").read_text(encoding="utf-8"))
        self.assertEqual(schema["properties"]["schema_version"]["const"], empty()["schema_version"])
        self.assertEqual(set(schema["required"]), set(empty()))
        self.assertEqual(schema["$defs"]["task"]["properties"]["kind"]["enum"], list(API["TASK_KINDS"]))
        self.assertEqual(schema["$defs"]["task"]["properties"]["status"]["enum"], list(API["TASK_STATES"]))
        self.assertEqual(schema["$defs"]["gate"]["properties"]["status"]["enum"], list(API["STATUSES"]))
        self.assertEqual(schema["$defs"]["gate"]["properties"]["id"]["enum"], list(API["GATES"]))

    def test_empty_template_is_valid_but_not_ready(self):
        result = validate(empty())
        self.assertTrue(result["valid"])
        self.assertFalse(result["head_checked"])
        self.assertEqual(result["ready_work_candidates"], [])
        self.assertFalse(result["execution_authorized"])

    def test_read_only_and_plan_modes_do_not_offer_candidates(self):
        doc = fixture()
        self.assertEqual(validate(doc)["ready_work_candidates"], [])
        for mode in ("plan", "audit"):
            doc["mode"] = mode
            self.assertEqual(validate(doc, HEAD)["ready_work_candidates"], [])

    def test_dependency_ready_and_owner_gated_separate(self):
        doc = fixture()
        self.assertEqual(validate(doc, HEAD)["ready_work_candidates"], ["A", "C"])
        verify_a(doc)
        result = validate(doc, HEAD)
        self.assertEqual(result["ready_work_candidates"], ["B", "C"])
        self.assertEqual(result["owner_gated_candidates"], ["D"])
        self.assertFalse(result["execution_authorized"])

    def test_independent_tasks_continue_when_one_is_blocked(self):
        doc = fixture()
        doc["tasks"][0].update(status="blocked", blocker="source unavailable", next_action="request access")
        self.assertEqual(validate(doc, HEAD)["ready_work_candidates"], ["C"])

    def test_missing_planning_gate_blocks_candidates(self):
        doc = fixture()
        doc["gates"][2].update(status="unverified", evidence_ids=[])
        self.assertEqual(validate(doc, HEAD)["ready_work_candidates"], [])

    def test_duplicate_task_evidence_gate_and_decision_ids(self):
        for section in ("tasks", "evidence", "gates", "decision_locks"):
            with self.subTest(section=section):
                doc = fixture()
                if section == "decision_locks":
                    doc[section].append({"id": "D1", "decision": "retain", "source": "ADR"})
                doc[section].append(copy.deepcopy(doc[section][0]))
                with self.assertRaisesRegex(ManifestError, "duplicate ID"):
                    validate(doc, HEAD)

    def test_unknown_dependency_and_cycles(self):
        for dep, message in (("missing", "missing dependency"), ("A", "cycle"), ("B", "cycle")):
            with self.subTest(dep=dep):
                doc = fixture()
                doc["tasks"][0]["depends_on"] = [dep]
                with self.assertRaisesRegex(ManifestError, message):
                    validate(doc, HEAD)

    def test_invalid_type_and_unknown_status_fail_cleanly(self):
        for section, key, bad in (("tasks", "depends_on", ["A", {}]),
                                  ("tasks", "status", []),
                                  ("evidence", "subject", {}),
                                  ("gates", "status", "done")):
            with self.subTest(section=section, key=key):
                doc = fixture()
                doc[section][0][key] = bad
                with self.assertRaises(ManifestError):
                    validate(doc, HEAD)

    def test_verified_task_requires_current_subject_evidence(self):
        for mode in ("missing", "wrong-subject", "stale", "failed", "empty", "wrong-sha"):
            with self.subTest(mode=mode):
                doc = fixture()
                verify_a(doc)
                if mode == "missing":
                    doc["evidence"].pop()
                elif mode == "wrong-subject":
                    doc["evidence"][-1]["subject"] = "B"
                elif mode == "stale":
                    doc["evidence"][-1]["revision"] = NEXT
                elif mode == "failed":
                    doc["evidence"][-1]["status"] = "failed"
                elif mode == "empty":
                    doc["tasks"][0]["evidence_ids"] = []
                else:
                    doc["tasks"][0]["verified_sha"] = NEXT
                with self.assertRaises(ManifestError):
                    validate(doc, HEAD)

    def test_head_drift_requires_reopening_not_deleting(self):
        before = fixture()
        verify_a(before)
        with self.assertRaisesRegex(ManifestError, "HEAD differs"):
            validate(before, NEXT)
        doc = copy.deepcopy(before)
        doc["current_sha"] = NEXT
        with self.assertRaisesRegex(ManifestError, "current confirmed evidence"):
            validate(doc, NEXT)
        for gate in doc["gates"]:
            gate.update(status="unverified", evidence_ids=[])
        doc["tasks"][0].update(status="pending", verified_sha=None, evidence_ids=[])
        self.assertTrue(validate(doc, NEXT)["valid"])
        history(before, doc)
        self.assertEqual(doc["evidence"], before["evidence"])

    def test_active_task_cannot_bypass_prerequisite(self):
        doc = fixture()
        doc["tasks"][1]["status"] = "in_progress"
        with self.assertRaisesRegex(ManifestError, "unverified prerequisite"):
            validate(doc, HEAD)

    def test_cutover_requires_recorded_decision_and_data_record(self):
        doc = fixture()
        verify_a(doc)
        doc["tasks"][3]["status"] = "in_progress"
        with self.assertRaises(ManifestError):
            validate(doc, HEAD)
        doc["decision_locks"].append({"id": "D1", "decision": "owner decision", "source": "approval reference"})
        doc["tasks"][3].update(decision_id="D1", data_preservation_record="migration-record.md")
        with self.assertRaises(ManifestError):
            validate(doc, HEAD)
        doc["evidence"].append(evidence("P-D", "D"))
        doc["tasks"][3]["preflight_evidence_ids"] = ["P-D"]
        self.assertTrue(validate(doc, HEAD)["valid"])
        self.assertFalse(validate(doc, HEAD)["execution_authorized"])

    def test_in_place_backfill_is_owner_gated_even_without_writer_change(self):
        doc = fixture()
        doc["tasks"].append(task("M", kind="data_change"))
        result = validate(doc, HEAD)
        self.assertNotIn("M", result["ready_work_candidates"])
        self.assertIn("M", result["owner_gated_candidates"])
        doc["tasks"][-1].update(status="in_progress", decision_id="D1",
                                data_preservation_record="record.md", preflight_evidence_ids=["P-M"])
        doc["decision_locks"].append({"id": "D1", "decision": "authorize backfill", "source": "owner reference"})
        with self.assertRaises(ManifestError):
            validate(doc, HEAD)
        doc["evidence"].append(evidence("P-M", "M", revision=NEXT))
        with self.assertRaisesRegex(ManifestError, "current confirmed evidence"):
            validate(doc, HEAD)
        doc["evidence"][-1]["revision"] = HEAD
        self.assertTrue(validate(doc, HEAD)["valid"])
        doc["tasks"][-1].update(status="verified", verified_sha=HEAD, evidence_ids=["P-M"])
        with self.assertRaisesRegex(ManifestError, "distinct preflight"):
            validate(doc, HEAD)
        doc["evidence"].append(evidence("F-M", "M"))
        doc["tasks"][-1]["evidence_ids"] = ["F-M"]
        self.assertTrue(validate(doc, HEAD)["valid"])

    def test_data_record_on_plain_work_is_rejected(self):
        doc = fixture()
        doc["tasks"][0]["data_preservation_record"] = "migration.md"
        with self.assertRaisesRegex(ManifestError, "classify data-affecting"):
            validate(doc, HEAD)

    def test_cancellation_requires_decision_and_does_not_satisfy_dependency(self):
        doc = fixture()
        doc["tasks"][0]["status"] = "cancelled"
        with self.assertRaises(ManifestError):
            validate(doc, HEAD)
        doc["decision_locks"].append({"id": "D1", "decision": "exclude scope", "source": "approval reference"})
        doc["tasks"][0].update(cancellation_reason="out of scope", decision_id="D1")
        self.assertEqual(validate(doc, HEAD)["ready_work_candidates"], ["C"])

    def test_g7_handoff_can_report_incomplete_work(self):
        doc = fixture()
        doc["evidence"].append(evidence("E-G7", "G7"))
        doc["gates"][7].update(status="confirmed", evidence_ids=["E-G7"])
        self.assertTrue(validate(doc, HEAD)["valid"])

    def test_history_rejects_dropped_ids_and_rewritten_receipts(self):
        before = fixture()
        before["decision_locks"].append({"id": "D1", "decision": "retain contract", "source": "ADR"})
        for section in ("tasks", "evidence", "decision_locks"):
            with self.subTest(section=section):
                doc = copy.deepcopy(before)
                if section == "tasks":
                    doc["tasks"].pop()
                elif section == "evidence":
                    doc["evidence"].pop()
                    doc["gates"][3].update(status="unverified", evidence_ids=[])
                else:
                    doc["decision_locks"].pop()
                with self.assertRaisesRegex(ManifestError, "history lost"):
                    history(before, doc)
        doc = copy.deepcopy(before)
        doc["evidence"][0]["result"] = "rewritten"
        with self.assertRaisesRegex(ManifestError, "history rewrote"):
            history(before, doc)
        doc = copy.deepcopy(before)
        doc["decision_locks"][0]["decision"] = "changed"
        with self.assertRaisesRegex(ManifestError, "history rewrote"):
            history(before, doc)

    def test_history_requires_explicit_dependency_change_decision(self):
        before = fixture()
        doc = copy.deepcopy(before)
        doc["tasks"][1]["depends_on"] = []
        with self.assertRaisesRegex(ManifestError, "new recorded decision"):
            history(before, doc)
        doc["decision_locks"].append({"id": "D1", "decision": "remove dependency", "source": "approved plan"})
        doc["tasks"][1]["dependency_change_decision_id"] = "D1"
        history(before, doc)

    def test_cancelled_reason_and_decision_are_immutable(self):
        before = fixture()
        before["decision_locks"].append({"id": "D1", "decision": "exclude scope", "source": "owner"})
        before["tasks"][0].update(status="cancelled", decision_id="D1", cancellation_reason="excluded")
        after = copy.deepcopy(before)
        after["tasks"][0]["cancellation_reason"] = "rewritten"
        with self.assertRaisesRegex(ManifestError, "decision/reason changed"):
            history(before, after)

    def test_history_preserves_task_plan_content_and_data_record(self):
        before = fixture()
        before["tasks"][0].update(acceptance=["preserve all records"], recovery="restore snapshot")
        before["tasks"][3]["data_preservation_record"] = "data-record.md"
        for index, field in ((0, "acceptance"), (0, "recovery"), (3, "data_preservation_record")):
            with self.subTest(field=field):
                doc = copy.deepcopy(before)
                doc["tasks"][index].pop(field)
                with self.assertRaisesRegex(ManifestError, "plan content changed|data preservation record changed"):
                    history(before, doc)
        doc = copy.deepcopy(before)
        doc["tasks"][0]["acceptance"] = ["skip verification"]
        with self.assertRaisesRegex(ManifestError, "plan content changed"):
            history(before, doc)
        doc = copy.deepcopy(before)
        doc["tasks"][0]["test_plan"] = "run integration tests"
        history(before, doc)
        verify_a(doc)
        with self.assertRaisesRegex(ManifestError, "requires reopening"):
            history(before, doc)

    def test_reverified_predecessor_requires_new_descendant_evidence(self):
        before = fixture()
        verify_a(before)
        before["tasks"][2]["depends_on"] = ["B"]
        for key, index in (("B", 1), ("C", 2)):
            before["evidence"].append(evidence("E-" + key, key))
            before["tasks"][index].update(status="verified", verified_sha=HEAD,
                                          evidence_ids=["E-" + key])
        doc = copy.deepcopy(before)
        doc["evidence"].append(evidence("E-A2", "A"))
        doc["tasks"][0]["evidence_ids"] = ["E-A2"]
        with self.assertRaisesRegex(ManifestError, "dependent B needs new evidence"):
            history(before, doc)
        doc["evidence"].append(evidence("E-B2", "B"))
        doc["tasks"][1]["evidence_ids"] = ["E-B2"]
        with self.assertRaisesRegex(ManifestError, "dependent C needs new evidence"):
            history(before, doc)
        doc["evidence"].append(evidence("E-C2", "C"))
        doc["tasks"][2]["evidence_ids"] = ["E-C2"]
        history(before, doc)
        self.assertEqual(len(doc["evidence"]), len(before["evidence"]) + 3)

    def test_cancelled_task_cannot_drop_nonstate_content(self):
        before = fixture()
        before["decision_locks"].append({"id": "D1", "decision": "cancel", "source": "ADR"})
        before["tasks"][0].update(status="cancelled", cancellation_reason="scope cancelled",
                                  decision_id="D1", recovery="keep original backup")
        doc = copy.deepcopy(before)
        doc["tasks"][0].pop("recovery")
        with self.assertRaisesRegex(ManifestError, "plan content changed"):
            history(before, doc)

    def test_cli_is_read_only_and_rejects_duplicate_json_keys(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "manifest.json"
            original = json.dumps(fixture()).encode()
            path.write_bytes(original)
            previous = Path(tmp) / "previous.json"
            previous.write_bytes(original)
            proc = subprocess.run([sys.executable, "-B", str(SCRIPT), str(path), "--head", HEAD,
                                   "--previous", str(previous)], capture_output=True, text=True, timeout=10)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertTrue(json.loads(proc.stdout)["history_checked"])
            self.assertEqual(path.read_bytes(), original)
            self.assertEqual(previous.read_bytes(), original)
            proc = subprocess.run([sys.executable, "-B", str(SCRIPT), str(path),
                                   "--previous", str(path)], capture_output=True, text=True, timeout=10)
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn("distinct trusted snapshot", proc.stderr)
            self.assertEqual(path.read_bytes(), original)
            bad = b'{"schema_version":1,"schema_version":2}'
            path.write_bytes(bad)
            proc = subprocess.run([sys.executable, "-B", str(SCRIPT), str(path)],
                                  capture_output=True, text=True, timeout=10)
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn("duplicate JSON key", proc.stderr)
            self.assertEqual(path.read_bytes(), bad)


if __name__ == "__main__":
    unittest.main()
