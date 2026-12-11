"""Offline package and API lookup regressions for GPROXY Expert."""
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "plugins/gproxy-expert/skills/gproxy-expert"
MIRROR = ROOT / ".codex/skills/gproxy-expert"


class GproxyExpertTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.skill = Path(tmp.name) / "gproxy-expert"
        shutil.copytree(
            SKILL, self.skill,
            ignore=shutil.ignore_patterns("upstream", "__pycache__", "*.pyc"),
        )

    def run_script(self, name, *args):
        return subprocess.run(
            [sys.executable, "-B", str(self.skill / "scripts" / name), *args],
            cwd=self.skill,
            capture_output=True, text=True, encoding="utf-8", check=False,
            timeout=15,
        )

    def test_structure_and_index(self):
        result = self.run_script("check-skill.py")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("349 method/path pairs", result.stdout)

    def test_offline_key_contract(self):
        result = self.run_script("api-lookup.py", "POST", "/admin/api/api-keys")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Required: userId,name", result.stdout)
        self.assertIn("Full schema not loaded", result.stdout)

    def test_offline_responses_and_unknown(self):
        known = self.run_script("api-lookup.py", "GET", "/v1/responses")
        self.assertEqual(known.returncode, 0, known.stderr)
        unknown = self.run_script("api-lookup.py", "GET", "/not-a-gproxy-endpoint")
        self.assertEqual(unknown.returncode, 1)
        self.assertIn("Not in offline", unknown.stdout)

    def test_missing_originals_do_not_silently_pass(self):
        result = self.run_script("fetch-upstream.py", "--check")
        self.assertEqual(result.returncode, 1)
        self.assertIn("0/39 verified", result.stdout)

    def test_canonical_mirror(self):
        for file in self.skill.rglob("*"):
            if file.is_file():
                relative = file.relative_to(self.skill)
                self.assertEqual(file.read_bytes(), (MIRROR / relative).read_bytes(), str(relative))
