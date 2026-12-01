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
            def blob_sha(content):
                return hashlib.sha1(f"blob {len(content)}".encode() + bytes([0]) + content).hexdigest()
            self.assertIn(e["blob_sha"], {blob_sha(data), blob_sha(data.replace(b"\r\n", b"\n"))}, e["destination"])
        actual = {p.relative_to(SKILL).as_posix() for p in (SKILL / "references/upstream").rglob("*") if p.is_file()}
        self.assertEqual(destinations, actual)
        for directory in ("ddd", "patterns", "load", "eng"):
            licenses = list((SKILL / "references/upstream" / directory).glob("LICENSE*"))
            self.assertEqual(len(licenses), 1)
            self.assertIn("MIT License", licenses[0].read_text(encoding="utf-8"))

if __name__ == "__main__":
    unittest.main()
