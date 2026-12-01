"""Structural regression checks; not proof of native/model execution."""
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HIGH = "ddd-highload-refactoring"
DEV = "development-workflow"
FAST = "fastapi-deep-implementation"

def read(path):
    return (ROOT / path).read_text(encoding="utf-8")

def load(path):
    return json.loads(read(path))

def skill(plugin, name, rel="SKILL.md"):
    return f"plugins/{plugin}/skills/{name}/{rel}"

class FableSpecialistRoutingTests(unittest.TestCase):
    def test_pinned_external_source_and_local_specialists(self):
        codex = load(".agents/plugins/marketplace.json")["plugins"]
        claude = load(".claude-plugin/marketplace.json")["plugins"]
        lock = load("external-plugins.lock.json")["plugins"]
        fable = [x for x in codex if x["name"] == "fable5-codex"]
        locked = [x for x in lock if x["name"] == "fable5-codex"]
        self.assertEqual(len(fable), 1)
        self.assertEqual(len(locked), 1)
        self.assertEqual(fable[0]["source"], locked[0]["source"])
        self.assertEqual(fable[0]["version"], locked[0]["version"])
        self.assertRegex(fable[0]["source"]["sha"], r"^[0-9a-f]{40}$")
        required = {DEV: ["project-context-bootstrap", "project-workflow-router",
                          "agent-session-execution", "security-sensitive-execution"],
                    HIGH: [HIGH], FAST: [FAST], "backend-workflow": ["ddd-api-standard"],
                    "perun": ["deep-code-review"], "compound-engineering-review": ["ce-code-review"],
                    "first-pass-quality": ["first-pass-quality-gate"]}
        for plugin, names in required.items():
            for catalog in (codex, claude):
                matches = [x for x in catalog if x["name"] == plugin]
                self.assertEqual(len(matches), 1, plugin)
                source = matches[0]["source"]
                self.assertEqual(source if isinstance(source, str) else source["path"], f"./plugins/{plugin}")
            manifests = [load(f"plugins/{plugin}/{p}/plugin.json")
                         for p in (".codex-plugin", ".claude-plugin")]
            self.assertEqual(manifests[0]["name"], plugin)
            if plugin in (HIGH, DEV, FAST):
                self.assertEqual(manifests[0]["version"], manifests[1]["version"], plugin)
            else:
                # Existing Codex packages carry runtime-specific build metadata.
                # Release and prerelease differences must still fail.
                self.assertEqual(manifests[0]["version"].partition("+")[0],
                                 manifests[1]["version"].partition("+")[0], plugin)
            for name in names:
                self.assertTrue((ROOT / skill(plugin, name)).is_file(), name)

    def test_three_distinct_checkpoints_and_single_lifecycle(self):
        high = read(skill(HIGH, HIGH))
        workflow = read(skill(HIGH, HIGH, "references/workflow.md"))
        composition = read(skill(HIGH, HIGH, "references/lifecycle-composition.md"))
        checkpoints = read(skill(HIGH, HIGH, "references/review-checkpoints.md"))
        router = read(skill(DEV, "project-workflow-router"))
        bundle = read(skill(DEV, "project-workflow-router", "references/bundles.md"))
        fast = read(skill(FAST, FAST))
        for checkpoint in ("R1", "R2", "R3"):
            for content in (high, workflow, composition, checkpoints, bundle, fast):
                self.assertIn(checkpoint, content)
        for marker in ("R1 / G1", "R2 / G3", "R3 / G6", "not a completed code-diff audit",
                       "not an independent review", "Audit-only", "Missing required skill"):
            self.assertIn(marker, checkpoints)
        for content in (high, router, bundle):
            self.assertIn("fastapi-deep-implementation:fastapi-deep-implementation", content)
        self.assertIn("## fastapi-implementation", bundle)
        self.assertIn("missing required specialist blocks dependent phase", router)
        self.assertIn("Source discovery/read", checkpoints)
        self.assertIn("not a second lifecycle", router)
        self.assertIn("не вызывает роутер рекурсивно", fast)

    def test_changed_skills_mirrored_and_phase_inputs(self):
        pairs = [(HIGH, HIGH, ["SKILL.md", "references/workflow.md",
                              "references/lifecycle-composition.md", "references/review-checkpoints.md",
                              "references/evidence-contract.md", "templates/refactor-plan.md",
                              "templates/evidence-ledger.md", "evals/routing-ru.json", "evals/routing-en.json"]),
                 (DEV, "project-workflow-router", ["SKILL.md", "references/bundles.md"]),
                 (FAST, FAST, ["SKILL.md"])]
        for plugin, name, rels in pairs:
            for rel in rels:
                self.assertEqual((ROOT / skill(plugin, name, rel)).read_bytes(),
                                 (ROOT / ".codex/skills" / name / rel).read_bytes(), rel)
        for language in ("ru", "en"):
            semantic = load(skill(HIGH, HIGH, f"evals/routing-{language}.json"))["semantic"]
            self.assertIn("perun_R1_before_design_R2_before_implementation", semantic)
            self.assertIn("plan_only_R3_and_implementation_not_applicable", semantic)
            self.assertIn("missing_required_specialist_blocks_dependent_phase", semantic)

    def test_profile_does_not_claim_install_or_override_fable_roles(self):
        profile = read("codex-profile/fable-superpowers/assets/cooperation-AGENTS.md")
        docs = read("codex-profile/fable-superpowers/README.md")
        self.assertIn("verified pinned Fable contract", profile)
        self.assertIn("For non-Fable delegation", profile)
        self.assertIn("Fable/Superpowers bootstrap only proves its own gate", profile)
        self.assertIn("устанавливает только Fable и Superpowers", docs)
        self.assertIn("FABLE_GATE=ready не подтверждает specialist application", docs)

if __name__ == "__main__":
    unittest.main()
