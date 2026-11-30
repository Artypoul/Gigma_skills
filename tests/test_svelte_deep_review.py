"""Regression checks for the Svelte deep review package and provenance."""
import hashlib
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NAME = "svelte-deep-review"
PLUGIN = ROOT / "plugins" / NAME
SKILL = PLUGIN / "skills" / NAME
MIRROR = ROOT / ".codex" / "skills" / NAME


def blob_sha(data):
    return hashlib.sha1(f"blob {len(data)}".encode() + bytes([0]) + data).hexdigest()


class SvelteDeepReviewTest(unittest.TestCase):
    def test_marketplace_registration_and_versions(self):
        for path in (".agents/plugins/marketplace.json", ".claude-plugin/marketplace.json"):
            entries = json.loads((ROOT / path).read_text(encoding="utf-8"))["plugins"]
            matches = [item for item in entries if item["name"] == NAME]
            self.assertEqual(len(matches), 1)
            source = matches[0]["source"]
            self.assertEqual(source if isinstance(source, str) else source["path"], f"./plugins/{NAME}")
        codex, claude = (json.loads((PLUGIN / part / "plugin.json").read_text(encoding="utf-8"))
                         for part in (".codex-plugin", ".claude-plugin"))
        self.assertEqual(codex["name"], claude["name"])
        self.assertEqual(codex["version"], claude["version"])

    def test_provenance_and_exact_mirror(self):
        sources = json.loads((SKILL / "sources.json").read_text(encoding="utf-8"))["sources"]
        self.assertEqual({entry["repository"] for entry in sources}, {
            "sveltejs/ai-tools", "OliveiraCleidson/svelte-5-skills", "awesome-skills/code-review-skill"
        })
        destinations = set()
        for entry in sources:
            self.assertRegex(entry["commit"], r"^[0-9a-f]{40}$")
            self.assertEqual(entry["license"], "MIT")
            path = SKILL / entry["destination"]
            self.assertTrue(path.resolve().is_relative_to((SKILL / "references").resolve()))
            self.assertNotIn(entry["destination"], destinations)
            destinations.add(entry["destination"])
            data = path.read_bytes()
            # Git checkouts on Windows may normalize text line endings.
            self.assertIn(entry["blob_sha"], {blob_sha(data), blob_sha(data.replace(b"\r\n", b"\n"))}, entry["destination"])
        for path in SKILL.rglob("*"):
            if path.is_file():
                self.assertEqual(path.read_bytes(), (MIRROR / path.relative_to(SKILL)).read_bytes())
        self.assertEqual({p.relative_to(SKILL) for p in SKILL.rglob("*") if p.is_file()},
                         {p.relative_to(MIRROR) for p in MIRROR.rglob("*") if p.is_file()})
        self.assertEqual(list(SKILL.rglob("SKILL.md")), [SKILL / "SKILL.md"])

    def test_entrypoint_links_and_license_notices(self):
        for link in re.findall(r"\]\(([^)]+)\)", (SKILL / "SKILL.md").read_text(encoding="utf-8")):
            self.assertTrue((SKILL / link).is_file(), link)
        for directory in ("official-svelte", "svelte-5-skills", "code-review-skill"):
            self.assertIn("MIT License", (SKILL / "references" / directory / "LICENSE").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
