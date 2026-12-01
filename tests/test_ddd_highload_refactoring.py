"""Catalogue, mirror and reference regression checks for DDD/highload refactoring."""
import hashlib
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NAME = "ddd-highload-refactoring"
PLUGIN = ROOT / "plugins" / NAME
SKILL = PLUGIN / "skills" / NAME
MIRROR = ROOT / ".codex" / "skills" / NAME
# Reviewed inventory at PR #99 head acfc6a3ed50b65fd4a9d034f5da1cf0e7ddd45b3.
# Update only with an explicit, reviewed source-inventory change, not to silence failures.
REVIEWED_SOURCE_MANIFEST_BLOB = "e4a788ce84656a249b5d6e804e6ebf2614b2923f"


def git_blob_sha(content):
    return hashlib.sha1(f"blob {len(content)}".encode() + bytes([0]) + content).hexdigest()

class DddHighloadRefactoringTest(unittest.TestCase):
    def test_registration(self):
        for path in (".agents/plugins/marketplace.json", ".claude-plugin/marketplace.json"):
            matches = [p for p in json.loads((ROOT / path).read_text(encoding="utf-8"))["plugins"] if p["name"] == NAME]
            self.assertEqual(len(matches), 1)
            source = matches[0]["source"]
            self.assertEqual(source if isinstance(source, str) else source["path"], f"./plugins/{NAME}")
        codex, claude = (json.loads((PLUGIN / p / "plugin.json").read_text(encoding="utf-8")) for p in (".codex-plugin", ".claude-plugin"))
        self.assertEqual(codex["name"], claude["name"])
        self.assertEqual(codex["version"], claude["version"])

    def test_exact_mirror_and_single_entrypoint(self):
        canonical = {p.relative_to(SKILL) for p in SKILL.rglob("*") if p.is_file()}
        mirrored = {p.relative_to(MIRROR) for p in MIRROR.rglob("*") if p.is_file()}
        self.assertEqual(canonical, mirrored)
        for path in canonical:
            self.assertEqual((SKILL / path).read_bytes(), (MIRROR / path).read_bytes(), str(path))
        self.assertEqual(list(SKILL.rglob("SKILL.md")), [SKILL / "SKILL.md"])

    def test_entrypoint_links_and_gates(self):
        text = (SKILL / "SKILL.md").read_text(encoding="utf-8")
        for link in re.findall(r"\]\(([^)]+)\)", text):
            path = SKILL / link
            self.assertTrue(path.resolve().is_relative_to(SKILL.resolve()), link)
            self.assertTrue(path.is_file(), link)
        manifest = json.loads((SKILL / "templates/refactor-manifest.json").read_text(encoding="utf-8"))
        self.assertEqual([g["id"] for g in manifest["gates"]], [f"G{i}" for i in range(8)])
        self.assertTrue(all(g["status"] == "unverified" for g in manifest["gates"]))
        self.assertEqual(manifest["tasks"], [])
        self.assertEqual(manifest["evidence"], [])
        self.assertIn("ddd-api-standard", text)
        self.assertIn("GitHub-only", text)
        for gate in range(8):
            self.assertIn(f"| G{gate} |", text)
        router = ROOT / "plugins/development-workflow/skills/project-workflow-router/SKILL.md"
        self.assertIn(NAME, router.read_text(encoding="utf-8"))

    def test_windows_checkout_path_budget(self):
        # The real Codex Windows marketplace staging prefix is about 90 chars.
        # Keep a margin below the Win32 path limit even without core.longpaths.
        paths = [p.relative_to(ROOT).as_posix() for p in SKILL.rglob("*") if p.is_file()]
        self.assertLessEqual(max(map(len, paths)), 150)

    def test_reviewed_source_inventory_is_preserved(self):
        # A mirror comparison and current-manifest membership alone both pass if
        # a file and its manifest entry disappear from both copies. Pin the
        # independently checked original inventory as a separate regression gate.
        data = (SKILL / "sources.json").read_bytes()
        self.assertIn(REVIEWED_SOURCE_MANIFEST_BLOB, {
            git_blob_sha(data), git_blob_sha(data.replace(b"\r\n", b"\n")),
        }, "Reviewed source inventory changed; verify every original document and obtain an explicit inventory decision.")
        entries = json.loads(data)["sources"]
        self.assertEqual(len(entries), 92)
        counts = {}
        origins = set()
        for e in entries:
            counts[e["repository"]] = counts.get(e["repository"], 0) + 1
            origin = (e["repository"], e["commit"], e["path"])
            self.assertNotIn(origin, origins)
            origins.add(origin)
        self.assertEqual(counts, {
            "aristorinjuang/ddd-agent-skill": 22,
            "magnus919/agent-skills": 46,
            "SkillMedev/skills": 2,
            "wshobson/agents": 22,
        })

    def test_local_reference_links_and_router_mirror(self):
        # Only Gigma-authored local links are in scope. Upstream originals
        # deliberately retain their original external/reference-only links.
        for rel in ("references/source-index.md", "references/migration.md",
                    "references/verification.md", "references/workflow.md",
                    "templates/refactor-plan.md"):
            doc = SKILL / rel
            for link in re.findall(r"\]\(([^)]+)\)", doc.read_text(encoding="utf-8")):
                if link.startswith(("https://", "http://", "#")):
                    continue
                target = doc.parent / link.split("#", 1)[0]
                self.assertTrue(target.resolve().is_relative_to(SKILL.resolve()), (rel, link))
                self.assertTrue(target.is_file(), (rel, link))
        router = ROOT / "plugins/development-workflow/skills/project-workflow-router"
        router_mirror = ROOT / ".codex/skills/project-workflow-router"
        for rel in ("SKILL.md", "references/bundles.md"):
            self.assertEqual((router / rel).read_bytes(), (router_mirror / rel).read_bytes(), rel)
            self.assertIn(NAME, (router / rel).read_text(encoding="utf-8"))

    def test_upstream_blob_provenance(self):
        manifest = json.loads((SKILL / "sources.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["schema_version"], 1)
        entries = manifest["sources"]
        self.assertEqual({e["repository"] for e in entries}, {
            "aristorinjuang/ddd-agent-skill", "wshobson/agents", "SkillMedev/skills",
            "magnus919/agent-skills",
        })
        destinations = set()
        for e in entries:
            self.assertRegex(e["commit"], r"^[0-9a-f]{40}$")
            self.assertRegex(e["blob_sha"], r"^[0-9a-f]{40}$")
            self.assertEqual(e["license"], "MIT")
            path = SKILL / e["destination"]
            self.assertTrue(path.resolve().is_relative_to((SKILL / "references/upstream").resolve()))
            self.assertNotIn(e["destination"], destinations)
            destinations.add(e["destination"])
            data = path.read_bytes()
            self.assertIn(e["blob_sha"], {git_blob_sha(data), git_blob_sha(data.replace(b"\r\n", b"\n"))}, e["destination"])
        actual = {p.relative_to(SKILL).as_posix() for p in (SKILL / "references/upstream").rglob("*") if p.is_file()}
        self.assertEqual(destinations, actual)
        for directory in ("ddd", "patterns", "load", "eng"):
            licenses = list((SKILL / "references/upstream" / directory).glob("LICENSE*"))
            self.assertEqual(len(licenses), 1)
            self.assertIn("MIT License", licenses[0].read_text(encoding="utf-8"))

if __name__ == "__main__":
    unittest.main()
