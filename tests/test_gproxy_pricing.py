"""Verify pricing ships in the same installable GPROXY package and mirror."""
import json
import re
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / "plugins/gproxy-expert"
PRICING = "api-work-pricing"


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


class GproxyPricingTests(unittest.TestCase):
    def test_both_marketplaces_resolve_the_same_bundle(self):
        for directory in (".agents/plugins", ".claude-plugin"):
            catalogue = read_json(ROOT / directory / "marketplace.json")
            entries = [p for p in catalogue["plugins"] if p["name"] == PLUGIN.name]
            self.assertEqual(len(entries), 1)
            source = entries[0]["source"]
            path = source["path"] if isinstance(source, dict) else source
            self.assertEqual((ROOT / path).resolve(), PLUGIN)
            self.assertNotIn(PRICING, {p["name"] for p in catalogue["plugins"]})
        codex = read_json(PLUGIN / ".codex-plugin/plugin.json")
        claude = read_json(PLUGIN / ".claude-plugin/plugin.json")
        self.assertEqual(codex["version"], claude["version"])
        for manifest in (codex, claude):
            skills = PLUGIN / manifest.get("skills", "./skills")
            for name in ("gproxy-expert", "gproxy-finance", PRICING):
                self.assertTrue((skills / name / "SKILL.md").is_file(), name)

    def test_pricing_files_and_links_survive_mirroring(self):
        source = PLUGIN / "skills" / PRICING
        for skills in (PLUGIN / "skills", ROOT / ".codex/skills"):
            pricing = skills / PRICING
            for name in ("SKILL.md", "agents/openai.yaml", "references/sources.md"):
                self.assertEqual((pricing / name).read_bytes(), (source / name).read_bytes())
            entry = (pricing / "SKILL.md").read_text(encoding="utf-8")
            self.assertIn(f"\nname: {PRICING}\n", entry)
            self.assertIn("$" + PRICING, (pricing / "agents/openai.yaml").read_text(encoding="utf-8"))
            shared = skills / "gproxy-expert/references/deepwork.md"
            self.assertFalse((pricing / "references/deepwork.md").exists())
            for document in (pricing / "SKILL.md", pricing / "references/sources.md"):
                refs = re.findall(r"\]\(([^)]+)\)", document.read_text(encoding="utf-8"))
                local = [(document.parent / ref.split("#")[0]).resolve()
                         for ref in refs if "://" not in ref and not ref.startswith("#")]
                self.assertIn(shared, local)
                for target in local:
                    self.assertTrue(target.is_relative_to(skills) and target.is_file(), target)


if __name__ == "__main__":
    unittest.main()
