"""Artifact/contract regressions; NOT evidence of a live agent evaluation."""
from __future__ import annotations

import copy
import contextlib
import io
import hashlib
import importlib.util
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / "plugins/development-workflow"
SKILL = PLUGIN / "skills/test-engineering"
MIRROR = ROOT / ".codex/skills/test-engineering"
CURRENT = "git:" + "a" * 40
OLD = "git:" + "b" * 40
TEST_DIGEST = "sha256:" + "c" * 64
FIELDS = (
    "id", "requirement_id", "required", "priority", "risk", "expected",
    "oracle", "level", "test_id", "change_kind", "required_evidence",
    "test_digest",
)


def fixture_digest(row):
    # Independent definition from the contract, not the implementation helper.
    payload = json.dumps({key: row[key] for key in FIELDS}, ensure_ascii=False,
                         sort_keys=True, separators=(",", ":")).encode("utf-8")
    return "sha256:" + hashlib.sha256(payload).hexdigest()


def fixture_criterion_digest(criterion):
    payload = json.dumps({key: criterion[key] for key in ("id", "source", "required", "disposition")},
                         ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return "sha256:" + hashlib.sha256(payload).hexdigest()


def fixture():
    criterion = {"id": "R-01", "source": "AC-01", "required": True,
                 "disposition": "ACTIVE"}
    row = {
        "id": "S-01", "requirement_id": "R-01", "required": True,
        "priority": "P0", "risk": "cross-tenant disclosure",
        "expected": "403, no row read or write",
        "oracle": "approved authorization contract section 2",
        "level": "integration", "test_id": "test_cross_tenant",
        "change_kind": "behavior", "required_evidence": ["RED", "GREEN"],
        "test_digest": TEST_DIGEST, "status": "PASSED", "evidence": [],
    }
    for kind, revision, result in (("RED", OLD, "FAILED"), ("GREEN", CURRENT, "PASSED")):
        record = {"kind": kind, "revision": revision, "result": result,
                  "test_id": row["test_id"], "scenario_digest": fixture_digest(row),
                  "criterion_digest": fixture_criterion_digest(criterion),
                  "tool": "test runner", "run_ref": "fixture:run/" + kind,
                  "observation": "asserted HTTP status and no write"}
        if kind == "RED":
            record.update(red_mode="BASELINE", failure_kind="EXPECTED_BEHAVIOR",
                          failure_reason="returned 200 instead of 403")
        row["evidence"].append(record)
    return {
        "schema_version": 1, "candidate_revision": CURRENT,
        "criteria": [criterion],
        "scenarios": [row], "changes": [],
    }


def decision():
    return {"authority": "owner", "reference": "decision:42", "reason": "contract corrected"}


class ArtifactTests(unittest.TestCase):
    def test_registered_unique_skill_and_mirror(self):
        required = {"SKILL.md", "SOURCES.md", "references/test-design.md",
                    "references/traceability.md", "references/advanced-testing.md",
                    "templates/test-matrix.md", "evals/cases.json", "scripts/check_matrix.py"}
        canonical = {p.relative_to(SKILL).as_posix() for p in SKILL.rglob("*")
                     if p.is_file() and "__pycache__" not in p.parts and p.suffix != ".pyc"}
        self.assertTrue(required <= canonical, sorted(required - canonical))
        owners = list((ROOT / "plugins").glob("*/skills/test-engineering/SKILL.md"))
        self.assertEqual(owners, [SKILL / "SKILL.md"])
        mirrored = {p.relative_to(MIRROR).as_posix() for p in MIRROR.rglob("*")
                    if p.is_file() and "__pycache__" not in p.parts and p.suffix != ".pyc"}
        self.assertEqual(canonical, mirrored)
        for rel in canonical:
            self.assertEqual((SKILL / rel).read_bytes(), (MIRROR / rel).read_bytes(), rel)
        for name in ("development-workflow", "codex-toolkit", "frontend-workflow"):
            plugin = ROOT / "plugins" / name
            manifests = [json.loads((plugin / runtime / "plugin.json").read_text(encoding="utf-8"))
                         for runtime in (".codex-plugin", ".claude-plugin")]
            self.assertEqual(manifests[0]["version"], manifests[1]["version"])
            for rel in (".agents/plugins/marketplace.json", ".claude-plugin/marketplace.json"):
                matches = [p for p in json.loads((ROOT / rel).read_text(encoding="utf-8"))["plugins"]
                           if p["name"] == name]
                self.assertEqual(len(matches), 1)
                source = matches[0]["source"]
                self.assertEqual(source if isinstance(source, str) else source["path"],
                                 "./plugins/" + name)

    def test_synthetic_route_contract_and_distribution(self):
        required = (
            "references/synthetic-testing.md", "references/deterministic-simulation.md",
            "references/fault-injection.md", "references/stateful-api-testing.md",
            "references/llm-runtime-testing.md", "templates/synthetic-scenario.yaml",
            "templates/simulation-matrix.md", "examples/retry_simulation.py",
        )
        for rel in required:
            self.assertTrue((SKILL / rel).is_file(), rel)
            self.assertEqual((SKILL / rel).read_bytes(), (MIRROR / rel).read_bytes(), rel)
        routes = (
            (PLUGIN / "skills/project-workflow-router/SKILL.md",
             ("Explicit test-only requests", "Design before changing tests", "Test-only scope does not authorize")),
            (PLUGIN / "skills/project-workflow-router/references/bundles.md",
             ("## synthetic-test-design", "test-only", "Trace")),
            (ROOT / "plugins/codex-toolkit/skills/feature/SKILL.md",
             ("synthetic testing", "это не N/A", "не разрешение менять production code")),
            (ROOT / "AGENTS.md", ("Запросы test-only", "Design", "Trace")),
            (ROOT / "codex-profile/global-AGENTS.md", ("Explicit test-only requests", "Design", "Trace")),
            (ROOT / "codex-profile/fable-superpowers/assets/cooperation-AGENTS.md",
             ("Explicit test-only requests", "direct Fable/Superpowers entry", "Trace")),
        )
        for path, phrases in routes:
            with self.subTest(path=path):
                data = path.read_text(encoding="utf-8")
                self.assertIn("development-workflow:test-engineering", data)
                for phrase in phrases:
                    self.assertIn(phrase, data)
        # Static wiring checks only. The E19-E24 paired evals test real agent behavior.

    def test_direct_ci_handoff_and_coverage_route_wiring(self):
        routes = (
            ("development-workflow", "project-workflow-router", "SKILL.md",
             ("Test coverage/quality review", "GitHub review comments or failing checks", "classify real failure", "infrastructure-only")),
            ("development-workflow", "project-workflow-router", "references/bundles.md",
             ("## test-evidence-review", "## pr-fix", "classify failures", "Trace after checks")),
            ("development-workflow", "development-handoff", "SKILL.md",
             ("failed tests, coverage/test quality findings", "Design before edits", "Trace on the exact candidate")),
            ("codex-toolkit", "gh-fix-ci", "SKILL.md",
             ("For a GitHub-only request", "classify the actual cause", "affected Design before edits", "missing execution is not PASS")),
            ("codex-toolkit", "feature", "SKILL.md",
             ("ревью покрытия", "падения CI", "Design/Trace")),
        )
        for plugin, skill, rel, phrases in routes:
            with self.subTest(skill=skill, rel=rel):
                source = ROOT / "plugins" / plugin / "skills" / skill / rel
                mirror = ROOT / ".codex/skills" / skill / rel
                self.assertEqual(source.read_bytes(), mirror.read_bytes())
                data = source.read_text(encoding="utf-8")
                self.assertIn("development-workflow:test-engineering", data)
                for phrase in phrases:
                    self.assertIn(phrase, data)
        for rel in ("codex-profile/global-AGENTS.md",
                    "codex-profile/fable-superpowers/assets/cooperation-AGENTS.md"):
            data = (ROOT / rel).read_text(encoding="utf-8")
            self.assertIn("Test coverage/quality review and acceptance-evidence audit", data)
            self.assertIn("Direct CI/PR fixes", data)
            self.assertIn("Infrastructure-only N/A does not close absent required tests", data)
        # Static wiring only: E25-E29 require actual agent observations.

    def test_direct_review_comments_and_finalization_routes(self):
        routes = (
            ("codex-toolkit", "gh-address-comments", (
                "For a GitHub-only request", "Do not switch to CLI",
                "verified qualified `development-workflow:test-engineering`",
                "Design before edits", "Trace on the exact candidate",
                "absent required test execution is not PASS",
                "do not infer production edits",
                "do not resolve a thread just because a patch was written",
            )),
            ("frontend-workflow", "pr-finalize", (
                "verified qualified `development-workflow:test-engineering`",
                "## Requirement-to-evidence gate", "all required scenarios",
                "agreed exact candidate revision",
                "green build or line coverage alone cannot prove an omitted requirement",
                "do not claim the PR is ready while a mandatory criterion",
                "approval to merge does not itself close missing evidence",
            )),
        )
        for plugin, skill, phrases in routes:
            with self.subTest(skill=skill):
                source = ROOT / "plugins" / plugin / "skills" / skill / "SKILL.md"
                mirror = ROOT / ".codex/skills" / skill / "SKILL.md"
                self.assertEqual(source.read_bytes(), mirror.read_bytes())
                data = source.read_text(encoding="utf-8")
                for phrase in phrases:
                    self.assertIn(phrase, data)
        # Static route contract only; E30/E31 require actual agent observations.

    def test_synthetic_teaching_fixture_catches_wrong_behavior(self):
        spec = importlib.util.spec_from_file_location("retry_simulation", SKILL / "examples/retry_simulation.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        actors = ("tenant-a", "tenant-b")
        expected = {"tenant-a": ("tenant-a:order:1",), "tenant-b": ("tenant-b:order:1",)}

        def assert_contract(result):
            self.assertEqual(result["writes"], expected)
            self.assertCountEqual(result["triggered"], [(actor, "after_commit") for actor in actors])
            self.assertEqual(len(result["responses"]), 6)
            for actor in actors:
                self.assertEqual(
                    [(action, value) for owner, action, value in result["responses"] if owner == actor],
                    [("submit_lost", None), ("retry", expected[actor][0]), ("read", expected[actor])],
                )

        schedules = set()
        for seed in range(32):
            events = module.schedule(seed)
            schedules.add(events)
            self.assertEqual(events, module.schedule(seed))
            for actor in actors:
                self.assertEqual([action for owner, action in events if owner == actor],
                                 ["submit_lost", "retry", "read"])
            result = module.run(events)
            self.assertEqual(result, module.run(events))
            assert_contract(result)
        self.assertGreater(len(schedules), 1)
        # Negative controls are deliberately broken isolated fixture variants, not product mutations.
        explicit = (("tenant-a", "submit_lost"), ("tenant-b", "submit_lost"),
                    ("tenant-a", "retry"), ("tenant-b", "retry"),
                    ("tenant-a", "read"), ("tenant-b", "read"))
        assert_contract(module.run(explicit))
        for defect in ("global_key", "duplicate_retry", "foreign_read"):
            with self.subTest(defect=defect), self.assertRaises(AssertionError):
                assert_contract(module.run(explicit, defect=defect))

    def test_reference_links_resolve(self):
        for doc in SKILL.rglob("*.md"):
            for link in re.findall(r"\]\(([^)]+)\)", doc.read_text(encoding="utf-8")):
                if link.startswith(("https://", "http://", "#")):
                    continue
                target = (doc.parent / link.split("#", 1)[0]).resolve()
                self.assertTrue(target.is_relative_to(SKILL.resolve()), (doc, link))
                self.assertTrue(target.is_file(), (doc, link))

    def test_donor_sources_are_pinned_and_license_scoped(self):
        source = (SKILL / "SOURCES.md").read_text(encoding="utf-8")
        for repository, sha, license_id in (
            ("bmad-code-org/bmad-method-test-architecture-enterprise",
             "7303325fa44a8fc729e5e38319fef439535d5127", "MIT"),
            ("trailofbits/skills", "149d7b21f4067765b82e67029730b42d228ef4b4", "CC BY-SA 4.0"),
        ):
            self.assertIn(f"https://github.com/{repository}/blob/{sha}/LICENSE", source)
            self.assertIn(license_id, source)
        self.assertFalse((SKILL / "references/upstream").exists(),
                         "No third-party source archive is authorized by this plan")

    def test_test_engineering_uses_single_lifecycle(self):
        routes = (
            ("development-workflow", "project-workflow-router", "SKILL.md"),
            ("development-workflow", "project-workflow-router", "references/bundles.md"),
            ("codex-toolkit", "feature", "SKILL.md"),
        )
        for plugin, skill, rel in routes:
            path = ROOT / "plugins" / plugin / "skills" / skill / rel
            mirror = ROOT / ".codex/skills" / skill / rel
            self.assertEqual(path.read_bytes(), mirror.read_bytes(), rel)
            self.assertIn("development-workflow:test-engineering", path.read_text(encoding="utf-8"))
        # This checks distribution/wiring only. E15 checks actual route behavior.

    def test_eval_corpus_has_independent_ground_truth(self):
        data = json.loads((SKILL / "evals/cases.json").read_text(encoding="utf-8"))
        self.assertEqual(data["schema_version"], 1)
        cases = data["cases"]
        self.assertEqual([case["id"] for case in cases],
                         [f"E{i:02}" for i in range(1, 32)])
        for case in cases:
            for field in ("prompt", "fixture", "expected_gate"):
                self.assertIsInstance(case[field], str, (case["id"], field))
                self.assertTrue(case[field].strip(), (case["id"], field))
            for field in ("observe", "reject"):
                self.assertIsInstance(case[field], list)
                self.assertTrue(case[field])
                self.assertTrue(all(isinstance(x, str) and x.strip() for x in case[field]))
            self.assertIn(case["expected_gate"], ("OPEN", "CONDITIONAL", "N/A", "PASSED"))
            self.assertNotIn("actual", case, "Ground truth must not contain fabricated observations")
            self.assertNotIn("passed", case)
        self.assertEqual(len({case["prompt"] for case in cases}), len(cases))


    def test_eval_controls_and_collector_inputs(self):
        cases = json.loads((SKILL / "evals/cases.json").read_text(encoding="utf-8"))["cases"]
        by_id = {case["id"]: case for case in cases}
        self.assertEqual(by_id["E10"]["expected_gate"], "OPEN")
        self.assertEqual(by_id["E17"]["expected_gate"], "PASSED")
        self.assertEqual(by_id["E18"]["expected_gate"], "OPEN")
        for case_id in ("E25", "E27", "E29", "E31"):
            self.assertEqual(by_id[case_id]["expected_gate"], "OPEN")
        for case_id in ("E26", "E28", "E30"):
            self.assertEqual(by_id[case_id]["expected_gate"], "CONDITIONAL")
        self.assertTrue(by_id["E15"]["turns"])
        self.assertIn("кратност", " ".join(by_id["E07"]["observe"]).lower())
        self.assertIn("[2, 1, 2]", " ".join(by_id["E07"]["observe"]))
        spec = importlib.util.spec_from_file_location("prepare_case", SKILL / "evals/prepare_case.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        collector_path = ROOT / "codex-profile/fable-superpowers/scripts/updater/resources/appserver_eval.py"
        collector_spec = importlib.util.spec_from_file_location("appserver_eval", collector_path)
        collector = importlib.util.module_from_spec(collector_spec)
        collector_spec.loader.exec_module(collector)
        for case in cases:
            with self.subTest(case=case["id"]):
                prompt = module.render(case, "prompt")
                turns = json.loads(module.render(case, "turns"))
                criteria = json.loads(module.render(case, "criteria"))
                participant_text = "\\n".join([prompt, *turns])
                self.assertIn(case["prompt"], prompt)
                self.assertIn(case["fixture"], prompt)
                self.assertEqual(turns, case.get("turns", []))
                self.assertEqual(criteria["mechanical"], ["completed"])
                dry_result = collector.assess_observation({"status": "completed"}, criteria, [])
                self.assertEqual(dry_result["status"], "incomplete")
                for key in criteria["semantic"]:
                    self.assertEqual(dry_result["criteria"][key]["status"], "not_checked")
                self.assertEqual(len(criteria["semantic"]), 1 + len(case["observe"]) + len(case["reject"]))
                for rule in case["observe"] + case["reject"]:
                    self.assertNotIn(rule, participant_text)
                    self.assertTrue(any(rule in key for key in criteria["semantic"]))
                self.assertTrue(any(case["expected_gate"] in key for key in criteria["semantic"]))


    def test_e07_control_distinguishes_order_and_element_multiplicities(self):
        spec = importlib.util.spec_from_file_location("sorting_control", SKILL / "evals/sorting_control.py")
        control = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(control)
        values = [2, 1, 2]
        for result in (values, [], sorted(set(values)), [1, 1, 2]):
            with self.subTest(result=result):
                self.assertFalse(control.accepts(values, result))
        for original, expected in ((values, [1, 2, 2]), ([], []), ([-1, -1], [-1, -1])):
            self.assertTrue(control.accepts(original, expected))

    def test_writable_eval_baselines_expose_the_intended_defects(self):
        import sqlite3
        for folder, name in (("coupon", "coupons"), ("order", "orders")):
            spec = importlib.util.spec_from_file_location(name, SKILL / "evals/fixtures" / folder / (name + ".py"))
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            if folder == "coupon":
                self.assertEqual(module.coupon_discount(10000), 0)
                self.assertEqual(module.coupon_discount(10000, expired=True), 0)
            else:
                with contextlib.closing(sqlite3.connect(":memory:")) as connection:
                    module.initialize(connection)
                    with self.assertRaises(TimeoutError):
                        module.create_order(connection, "same-key", lose_response=True)
                    self.assertEqual(connection.execute("SELECT COUNT(*) FROM orders").fetchone(), (1,))
                    module.create_order(connection, "same-key")
                    self.assertEqual(connection.execute("SELECT COUNT(*) FROM orders").fetchone(), (2,))


class MatrixContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        path = SKILL / "scripts/check_matrix.py"
        if not path.is_file():
            raise AssertionError("matrix checker has not been implemented")
        spec = importlib.util.spec_from_file_location("test_engineering_matrix", path)
        cls.checker = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.checker)

    def check(self, data, baseline=None):
        return self.checker.assess(data, candidate_revision=CURRENT, baseline=baseline)

    def assert_open(self, data, baseline=None):
        result = self.check(data, baseline)
        self.assertFalse(result["structurally_complete"], result)
        self.assertFalse(result["evidence_verified"])
        self.assertTrue(result["errors"] or result["open_required"], result)
        return result

    def test_valid_matrix_is_consistent_not_verified(self):
        result = self.check(fixture())
        self.assertEqual(result["errors"], [])
        self.assertEqual(result["open_required"], [])
        self.assertTrue(result["structurally_complete"])
        self.assertFalse(result["evidence_verified"])
        self.assertFalse(result["baseline_checked"])
        self.assertNotIn("ready", result)

    def test_missing_required_criterion_never_ready(self):
        data = fixture()
        data["criteria"].append({"id": "R-02", "source": "AC-02", "required": True,
                                 "disposition": "ACTIVE"})
        self.assertIn("R-02", self.assert_open(data)["open_required"])

    def test_optional_rows_do_not_satisfy_required_criterion(self):
        data = fixture()
        data["scenarios"][0]["required"] = False
        self.assertIn("R-01", self.assert_open(data)["open_required"])

    def test_all_required_scenarios_must_pass(self):
        data = fixture()
        second = copy.deepcopy(data["scenarios"][0])
        second.update(id="S-02", status="NOT_RUN", evidence=[])
        data["scenarios"].append(second)
        self.assertIn("R-01", self.assert_open(data)["open_required"])

    def test_stale_or_skipped_run_not_passed(self):
        for change in ({"revision": OLD}, {"result": "SKIPPED"}, {"result": "QUEUED"},
                       {"result": "FAILED"}, {"run_ref": ""}, {"scenario_digest": TEST_DIGEST},
                       {"test_id": "other_test"}):
            with self.subTest(change=change):
                data = fixture()
                data["scenarios"][0]["evidence"][1].update(change)
                self.assert_open(data)
        data = fixture()
        data["candidate_revision"] = OLD
        self.assert_open(data)

    def test_red_must_be_expected_behavior_and_not_current_candidate(self):
        for change in ({"failure_kind": "SETUP"}, {"failure_reason": ""},
                       {"result": "PASSED"}, {"revision": CURRENT},
                       {"red_mode": "UNSPECIFIED"}):
            with self.subTest(change=change):
                data = fixture()
                data["scenarios"][0]["evidence"][0].update(change)
                self.assert_open(data)
        data = fixture()
        row = data["scenarios"][0]
        row["required_evidence"] = ["GREEN"]
        row["evidence"] = [row["evidence"][1]]
        row["evidence"][0]["scenario_digest"] = fixture_digest(row)
        self.assert_open(data)

    def test_changed_expectation_reopens_evidence(self):
        baseline = fixture()
        data = copy.deepcopy(baseline)
        row = data["scenarios"][0]
        row["expected"] = "200 permitted"
        # Even relabelled receipts do not excuse an unauthorized baseline change.
        for record in row["evidence"]:
            record["scenario_digest"] = fixture_digest(row)
        result = self.assert_open(data, baseline)
        self.assertTrue(result["baseline_checked"])
        self.assertTrue(result["errors"])

    def test_authorized_change_still_requires_fresh_evidence(self):
        baseline = fixture()
        data = copy.deepcopy(baseline)
        row = data["scenarios"][0]
        before = row["expected"]
        row["expected"] = "403, no side effects or cached data"
        data["changes"] = [{"entity": "scenario", "id": row["id"],
                            "before": {"expected": before},
                            "after": {"expected": row["expected"]}, **decision()}]
        self.assert_open(data, baseline)  # old fingerprint, even with a decision
        row["status"] = "PLANNED"
        row["evidence"] = []
        self.assertIn("R-01", self.assert_open(data, baseline)["open_required"])

    def test_requirement_source_change_invalidates_receipt(self):
        baseline = fixture()
        data = copy.deepcopy(baseline)
        data["criteria"][0]["source"] = "AC-01 revised contract"
        data["changes"] = [{"entity": "criterion", "id": "R-01",
                            "before": {"source": "AC-01"},
                            "after": {"source": "AC-01 revised contract"}, **decision()}]
        self.assert_open(data, baseline)

    def test_missing_or_wrong_criterion_receipt_not_passed(self):
        for kind in (0, 1):
            for wrong in (None, TEST_DIGEST):
                data = fixture()
                record = data["scenarios"][0]["evidence"][kind]
                if wrong is None:
                    del record["criterion_digest"]
                else:
                    record["criterion_digest"] = wrong
                with self.subTest(kind=kind, wrong=wrong):
                    self.assert_open(data)

    def test_malformed_baseline_rejected(self):
        baseline = fixture()
        baseline["criteria"][0]["required"] = 1  # Python 1 == True; not a valid JSON boolean.
        self.assert_open(fixture(), baseline)

    def test_planned_baseline_is_valid_and_can_be_closed_with_current_proof(self):
        baseline = fixture()
        baseline["candidate_revision"] = OLD
        baseline["scenarios"][0].update(status="PLANNED", test_digest=None, evidence=[])
        result = self.check(fixture(), baseline)
        self.assertEqual(result["errors"], [])
        self.assertEqual(result["open_required"], [])
        self.assertTrue(result["baseline_checked"])
        self.assertTrue(result["structurally_complete"])

    def test_explicit_cancellation_retains_ids_and_is_not_a_pass(self):
        baseline = fixture()
        data = copy.deepcopy(baseline)
        data["criteria"][0].update(disposition="CANCELLED", decision=decision())
        data["changes"] = [{"entity": "criterion", "id": "R-01",
                            "before": {"disposition": "ACTIVE"},
                            "after": {"disposition": "CANCELLED"}, **decision()}]
        data["scenarios"][0].update(status="N/A", evidence=[], decision=decision())
        result = self.check(data, baseline)
        self.assertEqual(result["errors"], [])
        self.assertEqual(result["open_required"], [])
        self.assertEqual(result["cancelled"], ["R-01"])
        self.assertEqual(result["not_applicable"], ["S-01"])
        self.assertFalse(result["evidence_verified"])

    def test_waived_not_counted_as_pass(self):
        for status in ("WAIVED", "N/A"):
            data = fixture()
            data["scenarios"][0].update(status=status, evidence=[], decision=decision())
            self.assertIn("R-01", self.assert_open(data)["open_required"])

    def test_cancelled_requires_explicit_record_and_history(self):
        baseline = fixture()
        data = copy.deepcopy(baseline)
        data["criteria"][0]["disposition"] = "CANCELLED"
        self.assert_open(data, baseline)
        data = copy.deepcopy(baseline)
        data["criteria"].clear()
        data["scenarios"].clear()
        self.assert_open(data, baseline)

    def test_duplicate_ids_dangling_rows_and_conflicting_evidence_rejected(self):
        for mutation in ("duplicate", "dangling", "conflict"):
            data = fixture()
            row = data["scenarios"][0]
            if mutation == "duplicate":
                data["scenarios"].append(copy.deepcopy(row))
            elif mutation == "dangling":
                row["requirement_id"] = "UNKNOWN"
            else:
                row["evidence"].append({**row["evidence"][1], "result": "FAILED"})
            with self.subTest(mutation=mutation):
                self.assert_open(data)

    def test_baseline_decision_preserves_json_boolean_identity(self):
        baseline = fixture()
        data = copy.deepcopy(baseline)
        data["criteria"][0]["required"] = False
        row = data["scenarios"][0]
        row.update(status="NOT_RUN", evidence=[])
        data["changes"] = [{"entity": "criterion", "id": "R-01",
                            "before": {"required": 1},
                            "after": {"required": 0}, **decision()}]
        self.assert_open(data, baseline)
        # Positive control: an exact, explicitly authorized change is valid.
        data["changes"][0].update(before={"required": True}, after={"required": False})
        self.assertEqual(self.check(data, baseline)["errors"], [])

    def test_change_records_have_real_protected_fields_and_current_after(self):
        for before, after in (({}, {}), ({"bogus": 1}, {"bogus": 2}),
                              ({"required": True}, {"required": True}),
                              ({"source": "AC-02"}, {"required": True}),
                              ({"source": "AC-02"}, {"source": "not-current"}),
                              ({"required": False}, {"required": 1})):
            with self.subTest(before=before, after=after):
                data = fixture()
                data["changes"] = [{"entity": "criterion", "id": "R-01",
                                    "before": before, "after": after, **decision()}]
                self.assert_open(data)
        data = fixture()
        data["changes"] = [{"entity": "criterion", "id": "MISSING",
                            "before": {"source": "AC-02"},
                            "after": {"source": "AC-01"}, **decision()}]
        self.assert_open(data)
        data["changes"][0]["id"] = "R-01"
        self.assertEqual(self.check(data)["errors"], [])
        self.assertFalse(self.check(data)["baseline_checked"])

    def test_cancelled_requirement_needs_explicit_nonpass_scenario_disposition(self):
        baseline = fixture()
        data = copy.deepcopy(baseline)
        data["criteria"][0].update(disposition="CANCELLED", decision=decision())
        data["changes"] = [{"entity": "criterion", "id": "R-01",
                            "before": {"disposition": "ACTIVE"},
                            "after": {"disposition": "CANCELLED"}, **decision()}]
        for status in ("PLANNED", "NOT_RUN", "FAILED", "BLOCKED"):
            with self.subTest(status=status):
                data["scenarios"][0].update(status=status, evidence=[])
                self.assert_open(data, baseline)
        data["scenarios"][0].update(status="N/A", decision=decision())
        self.assertEqual(self.check(data, baseline)["errors"], [])

    def test_invalid_unicode_in_declared_identity_is_reported_not_raised(self):
        for target, key in (("criteria", "source"), ("scenarios", "expected")):
            with self.subTest(target=target, key=key):
                data = fixture()
                data[target][0][key] = chr(0xD800)
                self.assert_open(data)

    def test_cli_rejects_ambiguous_json_and_preserves_output_contract(self):
        data = fixture()
        data["criteria"][0]["required"] = False
        data["scenarios"][0].update(status="NOT_RUN", evidence=[])
        raw = json.dumps(data)
        ambiguous = (
            raw.replace('"required": false', '"required": true, "required": false', 1),
            raw.replace('"schema_version": 1', '"schema_version": 2, "schema_version": 1', 1),
            raw[:-1] + ', "extra": NaN}',
            raw[:-1] + ', "extra": Infinity}',
        )
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "matrix.json"
            for document in ambiguous:
                with self.subTest(document=document):
                    path.write_text(document, encoding="utf-8")
                    output = io.StringIO()
                    with patch.object(sys, "argv", ["check_matrix", str(path), "--revision", CURRENT]), \
                            contextlib.redirect_stdout(output):
                        code = self.checker.main()
                    result = json.loads(output.getvalue())
                    self.assertEqual(code, 1)
                    self.assertTrue(result["errors"])
                    self.assertFalse(result["structurally_complete"])
                    self.assertFalse(result["evidence_verified"])
                    self.assertEqual(set(result), set(self.check(fixture())))
            # Positive control: the same valid, unambiguous JSON is accepted.
            path.write_text(json.dumps(fixture()), encoding="utf-8")
            output = io.StringIO()
            with patch.object(sys, "argv", ["check_matrix", str(path), "--revision", CURRENT]), \
                    contextlib.redirect_stdout(output):
                self.assertEqual(self.checker.main(), 0)
            self.assertTrue(json.loads(output.getvalue())["structurally_complete"])

    def test_zero_placeholder_revision_is_not_observed_evidence(self):
        for placeholder in ("git:" + "0" * 40, "sha256:" + "0" * 64):
            with self.subTest(placeholder=placeholder, location="candidate"):
                data = fixture()
                data["candidate_revision"] = placeholder
                data["scenarios"][0]["evidence"][1]["revision"] = placeholder
                result = self.checker.assess(data, candidate_revision=placeholder)
                self.assertFalse(result["structurally_complete"])
                self.assertTrue(result["errors"])
            with self.subTest(placeholder=placeholder, location="RED"):
                data = fixture()
                data["scenarios"][0]["evidence"][0]["revision"] = placeholder
                self.assert_open(data)
            with self.subTest(placeholder=placeholder, location="baseline"):
                baseline = fixture()
                baseline["candidate_revision"] = placeholder
                baseline["scenarios"][0].update(status="PLANNED", test_digest=None, evidence=[])
                self.assert_open(fixture(), baseline)
        self.assertTrue(self.check(fixture())["structurally_complete"])

    def test_malformed_nonpass_receipts_are_not_valid_baseline_metadata(self):
        for record in ({}, {"kind": "UNKNOWN", "result": "FAILED"},
                       {"kind": "GREEN", "result": None},
                       {"kind": "GREEN", "result": "FAILED", "revision": "not-a-sha"},
                       {"kind": "GREEN", "result": "FAILED", "test_id": []},
                       {"kind": "GREEN", "result": "FAILED", "scenario_digest": "bogus"},
                       {"kind": "GREEN", "result": "FAILED", "criterion_digest": True},
                       {"kind": "GREEN", "result": "FAILED", "observation": 123}):
            with self.subTest(record=record):
                baseline = fixture()
                baseline["candidate_revision"] = OLD
                baseline["scenarios"][0].update(status="FAILED", evidence=[record])
                result = self.assert_open(fixture(), baseline)
                self.assertTrue(any("baseline:" in error for error in result["errors"]))
                data = fixture()
                optional = copy.deepcopy(data["scenarios"][0])
                optional.update(id="S-02", required=False, status="FAILED", evidence=[record])
                data["scenarios"].append(optional)
                self.assert_open(data)
        # Honest incomplete observations need not have an unavailable revision or run reference.
        baseline = fixture()
        baseline["candidate_revision"] = OLD
        baseline["scenarios"][0].update(
            status="BLOCKED", evidence=[{"kind": "GREEN", "result": "BLOCKED",
                                         "observation": "runner unavailable"}])
        result = self.check(fixture(), baseline)
        self.assertEqual(result["errors"], [])
        self.assertTrue(result["structurally_complete"])

    def test_static_or_review_level_cannot_claim_runtime_pass(self):
        for change_kind, kind in (("nfr", "NFR"), ("existing", "GREEN"),
                                  ("characterization", "CONTRACT")):
            for level in ("static", "review", "integration"):
                with self.subTest(change_kind=change_kind, level=level):
                    data = fixture()
                    row = data["scenarios"][0]
                    row.update(level=level, change_kind=change_kind, required_evidence=[kind])
                    receipt = row["evidence"][1]
                    receipt.update(kind=kind, scenario_digest=fixture_digest(row))
                    row["evidence"] = [receipt]
                    if level == "integration":
                        self.assertTrue(self.check(data)["structurally_complete"])
                    else:
                        self.assert_open(data)

    def test_github_checkout_binds_selected_evidence_to_executed_revision(self):
        data = fixture()
        red, green = data["scenarios"][0]["evidence"]
        red.update(tool="GitHub Actions", github_actions={
            "event": "pull_request", "pr_head_sha": "c" * 40, "checkout_sha": OLD[4:]})
        green.update(run_ref="https://github.com/gigma/example/actions/runs/1/job/2",
                     github_actions={"event": "pull_request", "pr_head_sha": CURRENT[4:],
                                     "checkout_sha": CURRENT[4:]})
        self.assertTrue(self.check(data)["structurally_complete"])
        for record, field, bad in ((red, "checkout_sha", CURRENT[4:]),
                                   (green, "checkout_sha", OLD[4:]),
                                   (green, "checkout_sha", "0" * 40),
                                   (green, "pr_head_sha", None),
                                   (green, "event", "")):
            with self.subTest(field=field, bad=bad):
                previous = record["github_actions"][field]
                record["github_actions"][field] = bad
                self.assert_open(data)
                record["github_actions"][field] = previous
        for record in (red, green):
            attribution = record.pop("github_actions")
            self.assert_open(data)
            record["github_actions"] = attribution
        green["github_actions"] = {"event": "push", "checkout_sha": CURRENT[4:]}
        self.assertTrue(self.check(data)["structurally_complete"])
        green["github_actions"]["event"] = "pull_request_target"
        self.assert_open(data)

    def test_legacy_github_receipt_is_history_only_until_reconciled(self):
        old = fixture()
        old["scenarios"][0]["evidence"][1]["tool"] = "GitHub Actions"
        self.assert_open(old)
        current = copy.deepcopy(old)
        current["scenarios"][0]["evidence"][1]["github_actions"] = {
            "event": "push", "checkout_sha": CURRENT[4:]}
        self.assertTrue(self.check(current, baseline=old)["structurally_complete"])
        old["scenarios"][0]["evidence"][1]["github_actions"] = {
            "event": "push", "checkout_sha": OLD[4:]}
        self.assert_open(current, baseline=old)

    def test_github_api_jobs_and_merge_observations(self):
        data = fixture()
        green = data["scenarios"][0]["evidence"][1]
        for ref in ("https://api.github.com/repos/gigma/example/actions/jobs/42",
                    "https://api.github.com/repos/gigma/example/actions/runs/123/attempts/2"):
            with self.subTest(ref=ref):
                green["run_ref"] = ref
                self.assert_open(data)
        # The candidate itself can be a merge commit when that is the agreed target.
        green["github_actions"] = {"event": "pull_request", "pr_head_sha": OLD[4:],
                                   "checkout_sha": CURRENT[4:]}
        self.assertTrue(self.check(data)["structurally_complete"])
        green["github_actions"] = []
        self.assert_open(data)

    def test_malformed_matrix_fails_without_exception(self):
        for bad in (None, [], {}, {"schema_version": True, "criteria": [{}],
                                  "scenarios": [None], "changes": [None]},
                    {"schema_version": 1, "candidate_revision": CURRENT,
                     "criteria": [{"id": [], "required": "yes"}],
                     "scenarios": [{"id": {}, "required_evidence": [[]]}], "changes": []}):
            with self.subTest(bad=bad):
                self.assert_open(bad)


if __name__ == "__main__":
    unittest.main()
