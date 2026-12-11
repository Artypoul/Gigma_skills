"""Offline package, API lookup and integrity regressions for GPROXY Expert."""
import csv
import importlib.util
import json
import os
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
        self.cache = Path(tmp.name) / "verified-cache"
        shutil.copytree(
            SKILL, self.skill,
            ignore=shutil.ignore_patterns("upstream", "__pycache__", "*.pyc"),
        )

    def run_script(self, name, *args):
        env = dict(os.environ, GPROXY_EXPERT_DOCS_DIR=str(self.cache), PYTHONIOENCODING="utf-8")
        return subprocess.run(
            [sys.executable, "-B", str(self.skill / "scripts" / name), *args],
            cwd=self.skill,
            capture_output=True, text=True, encoding="utf-8", check=False,
            timeout=30, env=env,
        )

    def lookup(self, method, path, *args):
        result = self.run_script("api-lookup.py", method, path, *args)
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def test_structure_and_index(self):
        result = self.run_script("check-skill.py")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("349 method/path pairs", result.stdout)
        self.assertIn("346 management schemas", result.stdout)
        self.assertIn("41 channels", result.stdout)
        self.assertIn("39 covered sources", result.stdout)
        self.assertFalse(self.cache.exists())

    def test_offline_key_contract_and_nested_budget(self):
        result = self.lookup("POST", "/admin/api/api-keys")
        self.assertEqual(result["mode"], "offline-facts")
        self.assertEqual(result["version"], "4.3.2")
        body = result["contract"]["request"]["content"]["application/json"]
        schema = result["references"][body["$ref"]]
        self.assertEqual(set(schema["required"]), {"userId", "name"})
        budget = result["references"]["#/components/schemas/Input_ApiKeyBudgetWrite"]
        self.assertEqual(budget["required"], ["limitValue"])
        self.assertEqual(budget["properties"]["limitValue"]["type"], "string")
        self.assertIn("200", result["contract"]["responses"])
        self.assertFalse(result["unresolved_references"])
        self.assertFalse(result["reference_limit_reached"])

    def test_usage_query_and_websocket_distinction(self):
        usage = self.lookup("GET", "/admin/api/usage/records")
        params = {p["name"] for p in usage["contract"]["parameters"]}
        self.assertTrue({"fromMs", "toMs", "page", "pageSize", "credentialId", "requestId"} <= params)
        self.assertIn("200", usage["contract"]["responses"])
        ws = self.lookup("GET", "/v1/responses")
        self.assertIsNone(ws["contract"]["request"])
        self.assertIn("101", ws["contract"]["responses"])
        post = self.lookup("POST", "/v1/responses")
        self.assertIn("application/json", post["contract"]["request"]["content"])
        self.assertIn("text/event-stream", post["contract"]["responses"]["2XX"])
        self.assertTrue(post["unresolved_references"])

    def test_oauth_token_content_types_and_no_auth_declared(self):
        result = self.lookup("POST", "/v1/oauth/token")
        self.assertEqual(result["contract"]["security"], [])
        self.assertEqual(set(result["contract"]["request"]["content"]),
                         {"application/json", "application/x-www-form-urlencoded"})

    def test_reference_limit_and_unknown_endpoint(self):
        limited = self.lookup("POST", "/admin/api/api-keys", "--max-refs", "1")
        self.assertTrue(limited["reference_limit_reached"])
        self.assertEqual(len(limited["references"]), 1)
        unknown = self.run_script("api-lookup.py", "GET", "/not-a-gproxy-endpoint")
        self.assertEqual(unknown.returncode, 1)
        self.assertIn("Not in offline", unknown.stdout)

    def test_missing_originals_do_not_silently_pass_or_create_cache(self):
        result = self.run_script("fetch-upstream.py", "--check")
        self.assertEqual(result.returncode, 1)
        self.assertIn("0/39 verified", result.stdout)
        self.assertFalse(self.cache.exists())
        full = self.run_script("api-lookup.py", "POST", "/admin/api/api-keys", "--full")
        self.assertEqual(full.returncode, 2)
        self.assertIn("Cannot use requested snapshot", full.stderr)

    def test_tampered_original_cannot_replace_offline_facts(self):
        path = self.cache / "generated/openapi.json"
        path.parent.mkdir(parents=True)
        # Valid JSON with the claimed version, but not the pinned file.
        path.write_text('{"info":{"version":"4.3.2"},"paths":{}}', encoding="utf-8")
        full = self.run_script("api-lookup.py", "POST", "/admin/api/api-keys", "--full")
        self.assertEqual(full.returncode, 2)
        self.assertIn("Missing file or wrong size", full.stderr)
        self.assertEqual(self.lookup("POST", "/admin/api/api-keys")["mode"], "offline-facts")

    def test_verified_reader_rejects_same_length_corruption(self):
        spec = importlib.util.spec_from_file_location("gproxy_snapshot", self.skill / "scripts/snapshot.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        name = "generated/fixture.json"
        data = b'{"ok":1}'
        path = self.cache / name
        path.parent.mkdir(parents=True)
        path.write_bytes(data)
        manifest = {name: (mod.blob_sha(data), len(data))}
        self.assertEqual(mod.read_verified(self.cache, name, manifest), data)
        path.write_bytes(b'{"ok":2}')
        with self.assertRaisesRegex(ValueError, "checksum mismatch"):
            mod.read_verified(self.cache, name, manifest)

    def test_coverage_exact_manifest_and_canonical_mirror(self):
        refs = self.skill / "references"
        expected = {line.split(" ", 2)[2] for line in
                    (refs / "upstream-manifest.tsv").read_text(encoding="utf-8").splitlines()}
        with (refs / "coverage.tsv").open(encoding="utf-8", newline="") as file:
            rows = list(csv.DictReader(file, delimiter="\t"))
        self.assertEqual({row["source"] for row in rows}, expected)
        self.assertEqual(len(rows), len(expected))
        for file in self.skill.rglob("*"):
            if file.is_file():
                relative = file.relative_to(self.skill)
                if "__pycache__" in relative.parts:
                    continue
                self.assertEqual(file.read_bytes(), (MIRROR / relative).read_bytes(), str(relative))
