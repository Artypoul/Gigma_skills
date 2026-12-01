"""Provenance, registry, exact mirrors, and entrypoint integrity for Svelte Design Review."""
import hashlib
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NAME = "svelte-design-review"
PLUGIN = ROOT / "plugins" / NAME
SKILL = PLUGIN / "skills" / NAME
MIRROR = ROOT / ".codex" / "skills" / NAME
ARCHIVE = SKILL / "references" / "upstream"


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def blob_sha(data):
    return hashlib.sha1(f"blob {len(data)}".encode() + b"\0" + data).hexdigest()


class SvelteDesignReviewTests(unittest.TestCase):
    def test_registration_and_versions(self):
        for rel in (".agents/plugins/marketplace.json", ".claude-plugin/marketplace.json"):
            matches = [p for p in read_json(ROOT / rel)["plugins"] if p["name"] == NAME]
            self.assertEqual(len(matches), 1)
            source = matches[0]["source"]
            self.assertEqual(source if isinstance(source, str) else source["path"], f"./plugins/{NAME}")
        codex = read_json(PLUGIN / ".codex-plugin" / "plugin.json")
        claude = read_json(PLUGIN / ".claude-plugin" / "plugin.json")
        self.assertEqual((codex["name"], codex["version"]), (claude["name"], claude["version"]))
        self.assertEqual(codex["skills"], "./skills/")
        self.assertNotIn("hooks", codex)
        self.assertNotIn("hooks", claude)

    def test_complete_upstream_inventory_and_hashes(self):
        catalog = read_json(SKILL / "sources.json")
        self.assertEqual({s["repository"] for s in catalog["sources"]}, {
            "pbakaus/impeccable", "GuidanceStudio/uxui-audit-skill", "mblode/agent-skills",
            "ItsAnhReal/ui-audit", "sveltejs/ai-tools", "vercel-labs/web-interface-guidelines",
            "OneRedOak/claude-code-workflows", "AslanMazhidov/design-review-skill",
        })
        expected = set()
        total = 0
        for source in catalog["sources"]:
            manifest_path = SKILL / source["inventory"]
            self.assertTrue(manifest_path.resolve().is_relative_to(ARCHIVE.resolve()))
            manifest = read_json(manifest_path)
            for key in ("repository", "commit", "license"):
                self.assertEqual(manifest[key], source[key])
            self.assertRegex(source["commit"], r"^[0-9a-f]{40}$")
            self.assertEqual(len(manifest["files"]), source["file_count"])
            self.assertIn(source["license"], {"MIT", "Apache-2.0"})
            expected.add(manifest_path)
            self.assertTrue(any(f["path"].split("/")[-1] in ("LICENSE", "LICENSE.md") for f in manifest["files"]))
            for item in manifest["files"]:
                original = Path(item["path"])
                dest = Path(item["destination"])
                renamed = original.with_name("UPSTREAM-SKILL.md") if original.name == "SKILL.md" else original
                self.assertEqual(dest, renamed, item["path"])
                path = manifest_path.parent / dest
                self.assertTrue(path.resolve().is_relative_to(manifest_path.parent.resolve()))
                self.assertNotIn(path, expected)
                expected.add(path)
                self.assertTrue(path.is_file())
                data = path.read_bytes()
                self.assertEqual(len(data), item["bytes"], str(path))
                self.assertEqual(blob_sha(data), item["blob_sha"], str(path))
                total += 1
        self.assertEqual(total, catalog["snapshot_files"])
        self.assertEqual(total, 134)
        self.assertEqual(expected, {p for p in ARCHIVE.rglob("*") if p.is_file()})
        self.assertEqual([s["repository"] for s in catalog["link_only"]], ["vltansky/skills"])

    def test_mirror_and_single_active_skill(self):
        source = {p.relative_to(SKILL) for p in SKILL.rglob("*") if p.is_file()}
        mirror = {p.relative_to(MIRROR) for p in MIRROR.rglob("*") if p.is_file()}
        self.assertEqual(source, mirror)
        for rel in source:
            self.assertEqual((SKILL / rel).read_bytes(), (MIRROR / rel).read_bytes(), str(rel))
        self.assertEqual(list(SKILL.rglob("SKILL.md")), [SKILL / "SKILL.md"])

    def test_entrypoint_links_and_required_artifacts(self):
        for link in re.findall(r"\]\(([^)]+)\)", (SKILL / "SKILL.md").read_text(encoding="utf-8")):
            self.assertTrue((SKILL / link).is_file(), link)
        for name in (
            "layout-check.mjs", "spacing-check.mjs", "responsive-check.mjs", "probe.mjs",
            "tests/probe.test.mjs",
        ):
            self.assertTrue((SKILL / "scripts" / name).is_file(), name)
        for rel in ("UPSTREAM.md", "evals/scenarios.md", "templates/audit-report.md", "templates/fix-plan.md"):
            self.assertTrue((SKILL / rel).is_file(), rel)


if __name__ == "__main__":
    unittest.main()
