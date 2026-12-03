"""Artifact/contract regressions; NOT evidence of a live agent evaluation."""
from __future__ import annotations

import copy
import hashlib
import importlib.util
import json
import re
import unittest
from pathlib import Path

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


def fixture():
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
                  "tool": "test runner", "run_ref": "fixture:run/" + kind,
                  "observation": "asserted HTTP status and no write"}
        if kind == "RED":
            record.update(red_mode="BASELINE", failure_kind="EXPECTED_BEHAVIOR",
                          failure_reason="returned 200 instead of 403")
        row["evidence"].append(record)
    return {
        "schema_version": 1, "candidate_revision": CURRENT,
        "criteria": [{"id": "R-01", "source": "AC-01", "required": True,
                      "disposition": "ACTIVE"}],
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
        for name in ("development-workflow", "codex-toolkit"):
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
                         [f"E{i:02}" for i in range(1, 17)])
        for case in cases:
            for field in ("prompt", "fixture", "expected_gate"):
                self.assertIsInstance(case[field], str, (case["id"], field))
                self.assertTrue(case[field].strip(), (case["id"], field))
            for field in ("observe", "reject"):
                self.assertIsInstance(case[field], list)
                self.assertTrue(case[field])
                self.assertTrue(all(isinstance(x, str) and x.strip() for x in case[field]))
            self.assertIn(case["expected_gate"], ("OPEN", "CONDITIONAL", "N/A"))
            self.assertNotIn("actual", case, "Ground truth must not contain fabricated observations")
            self.assertNotIn("passed", case)
        self.assertEqual(len({case["prompt"] for case in cases}), len(cases))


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
