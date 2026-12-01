"""Package discovery and corruption checks for the FastAPI implementation skill."""
from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
NAME = "fastapi-deep-implementation"
PLUGIN = ROOT / "plugins" / NAME
SKILL = PLUGIN / "skills" / NAME
MIRROR = ROOT / ".codex" / "skills" / NAME
SCRIPT = SKILL / "scripts" / "verify-sources.py"
SPEC = importlib.util.spec_from_file_location("fastapi_package_verifier", SCRIPT)
verifier = importlib.util.module_from_spec(SPEC)
old_bytecode = sys.dont_write_bytecode
try:
    sys.dont_write_bytecode = True
    SPEC.loader.exec_module(verifier)
finally:
    sys.dont_write_bytecode = old_bytecode


def files_below(root: Path) -> dict[str, bytes]:
    return {path.relative_to(root).as_posix(): path.read_bytes()
            for path in root.rglob("*") if path.is_file()}


def listing_checksum(records: list[dict]) -> str:
    # Public manifest wire format, independent of the verifier's helper.
    rows = (f"{row['mode']} blob {row['blob_sha']}\t{row['path']}\n"
            for row in sorted(records, key=lambda row: row["path"]))
    return hashlib.sha256("".join(rows).encode()).hexdigest()


class FastAPIPackageIntegrationTests(unittest.TestCase):
    def test_registered_once_in_both_runtimes_with_matching_versions(self):
        for catalogue in (".agents/plugins/marketplace.json", ".claude-plugin/marketplace.json"):
            items = json.loads((ROOT / catalogue).read_text(encoding="utf-8"))["plugins"]
            matching = [item for item in items if item["name"] == NAME]
            self.assertEqual(len(matching), 1, catalogue)
            source = matching[0]["source"]
            self.assertEqual(source if isinstance(source, str) else source["path"], f"./plugins/{NAME}")
        codex, claude = (json.loads((PLUGIN / runtime / "plugin.json").read_text(encoding="utf-8"))
                        for runtime in (".codex-plugin", ".claude-plugin"))
        self.assertEqual(codex["name"], NAME)
        self.assertEqual(claude["name"], NAME)
        self.assertEqual(codex["version"], claude["version"])
        self.assertRegex(codex["version"], r"^\d+\.\d+\.\d+$")
        self.assertEqual((PLUGIN / codex["skills"]).resolve(), (PLUGIN / "skills").resolve())

    def test_archive_entrypoint_licenses_and_local_routes(self):
        self.assertEqual(verifier.verify_package(SKILL), [])

    def test_canonical_and_mirror_are_exact_without_generated_caches(self):
        canonical, mirror = files_below(SKILL), files_below(MIRROR)
        self.assertEqual(set(canonical), set(mirror))
        for name, data in canonical.items():
            self.assertEqual(data, mirror[name], name)
            self.assertNotIn("__pycache__", Path(name).parts)
            self.assertNotIn(Path(name).suffix, {".pyc", ".pyo"})

    def test_cli_is_read_only_on_a_valid_package(self):
        before = files_below(SKILL)
        result = subprocess.run([sys.executable, str(SCRIPT), "--skill-root", str(SKILL)],
                                check=False, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(files_below(SKILL), before)

    def test_paths_fit_windows_marketplace_staging(self):
        # CI reproduced checkout failure with a 96-character staging root and
        # core.longpaths=false. Reserve 100 characters and include Git's
        # per-directory .gitattributes probes, not just tracked file paths.
        for package in (SKILL, MIRROR):
            for path in package.rglob("*"):
                relative = path.relative_to(ROOT).as_posix()
                if path.is_dir():
                    relative += "/.gitattributes"
                units = len(relative.encode("utf-16-le")) // 2
                self.assertLess(100 + 1 + units, 260,
                                f"Windows marketplace path budget exceeded: {relative}")


class FastAPIArchiveMutationTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name) / "skill"
        shutil.copytree(SKILL, self.root, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.pyo"))
        self.manifest_path = self.root / "sources.json"
        self.manifest = json.loads(self.manifest_path.read_text(encoding="utf-8"))

    def save_manifest(self):
        self.manifest_path.write_text(json.dumps(self.manifest, ensure_ascii=False), encoding="utf-8")

    def assert_rejected(self, reason: str):
        errors = verifier.validate_archive(self.root)
        self.assertTrue(any(reason in error for error in errors), errors)

    def first_record(self) -> dict:
        return self.manifest["sources"][0]["files"][0]

    def test_locked_archive_is_accepted(self):
        self.assertEqual(verifier.validate_archive(self.root), [])

    def test_blob_byte_mutation_is_rejected(self):
        path = self.root / self.first_record()["destination"]
        path.write_bytes(path.read_bytes() + b"\n")
        self.assert_rejected("checksum/size mismatch")

    def test_deleted_archived_file_is_rejected(self):
        (self.root / self.first_record()["destination"]).unlink()
        self.assert_rejected("missing")

    def test_extra_archived_file_is_rejected(self):
        path = self.root / self.manifest["archive_root"] / "untracked.txt"
        path.write_text("Not in the selected source trees.", encoding="utf-8")
        self.assert_rejected("extra archive file")

    def test_destination_path_escape_is_rejected(self):
        original = self.first_record()["destination"]
        for destination in ("../outside.txt", "/outside.txt", "C:/outside.txt", "references/upstream/../../outside.txt"):
            with self.subTest(destination=destination):
                self.first_record()["destination"] = destination
                self.save_manifest()
                self.assert_rejected("invalid or escaping destination")
        self.first_record()["destination"] = original

    def test_original_path_traversal_is_rejected(self):
        self.first_record()["path"] = "../outside.txt"
        self.save_manifest()
        self.assert_rejected("invalid original path")

    def test_scope_mapping_cannot_cross_source_boundaries(self):
        scope = self.manifest["sources"][0]["scope_inventory"][0]
        scope["destination"] = "references/upstream/another-source/skill"
        self.save_manifest()
        self.assert_rejected("invalid scope destination")

    def test_scope_mapping_cannot_restore_a_deep_directory_prefix(self):
        scope = next(item for item in self.manifest["sources"][0]["scope_inventory"]
                     if item["kind"] == "tree")
        scope["destination"] += "/nested/skill"
        self.save_manifest()
        self.assert_rejected("invalid or duplicate scope destination")

    def test_file_cannot_escape_its_scope_mapping(self):
        self.first_record()["destination"] = "references/upstream/official-fastapi/elsewhere.txt"
        self.save_manifest()
        self.assert_rejected("destination does not match scope mapping")

    def test_missing_license_evidence_is_rejected(self):
        del self.manifest["sources"][0]["license_basis"]
        self.save_manifest()
        self.assert_rejected("missing license basis")

    def test_missing_supplemental_license_is_rejected(self):
        (self.root / self.manifest["supplemental_licenses"][0]["destination"]).unlink()
        self.assert_rejected("missing file")

    def test_duplicate_destination_is_rejected(self):
        source = self.manifest["sources"][0]
        source["files"][1]["destination"] = source["files"][0]["destination"]
        self.save_manifest()
        self.assert_rejected("duplicate destination")

    def test_unpinned_commit_is_rejected(self):
        self.manifest["sources"][0]["commit"] = "main"
        self.save_manifest()
        self.assert_rejected("commit must be a pinned full Git SHA")

    def test_symlink_cannot_replace_an_archived_blob(self):
        records = self.manifest["sources"][0]["files"]
        path = self.root / records[0]["destination"]
        path.unlink()
        try:
            path.symlink_to(self.root / records[1]["destination"])
        except (NotImplementedError, OSError) as exc:
            self.skipTest(f"symlink creation unavailable: {exc}")
        self.assert_rejected("symlink is not allowed")

    def test_tree_pin_detects_omission_even_after_counts_and_listing_are_updated(self):
        source = self.manifest["sources"][0]
        scope = next(item for item in source["scope_inventory"] if item["kind"] == "tree")
        removed = next(row for row in source["files"] if row["path"].startswith(scope["path"] + "/")
                       and not row["path"].endswith("/SKILL.md"))
        (self.root / removed["destination"]).unlink()
        source["files"].remove(removed)
        scope["file_count"] -= 1
        source["tree_file_count"] -= 1
        source["skill_file_count"] -= 1
        source["tree_listing_sha256"] = listing_checksum(source["files"])
        for key in ("archive_files", "skill_files"):
            self.manifest["totals"][key] -= 1
        self.manifest["totals"]["archive_bytes"] -= removed["size"]
        self.save_manifest()
        errors = verifier.validate_archive(self.root)
        self.assertEqual(len(errors), 1, errors)
        self.assertIn("scope tree hash mismatch", errors[0])

    def test_tree_pin_detects_mode_change_even_with_updated_listing(self):
        source = self.manifest["sources"][0]
        row = next(item for item in source["files"] if item["path"].endswith("/SKILL.md"))
        row["mode"] = "100755" if row["mode"] == "100644" else "100644"
        source["tree_listing_sha256"] = listing_checksum(source["files"])
        self.save_manifest()
        self.assert_rejected("scope tree hash mismatch")

    def test_duplicate_json_keys_are_rejected(self):
        self.manifest_path.write_text('{"schema_version":1,"schema_version":1}', encoding="utf-8")
        self.assert_rejected("duplicate JSON key")

    def test_malformed_metadata_reports_failure_instead_of_crashing(self):
        self.first_record()["mode"] = []
        self.manifest["sources"][0]["scope_inventory"][0]["kind"] = {}
        self.save_manifest()
        self.assert_rejected("invalid file metadata")

    def test_archived_skill_cannot_become_a_second_active_entrypoint(self):
        path = self.root / self.manifest["archive_root"] / "SKILL.md"
        path.write_text("Unexpected active entrypoint", encoding="utf-8")
        errors = verifier.verify_package(self.root)
        self.assertTrue(any("only the package entrypoint" in error for error in errors), errors)

    def test_broken_author_guide_link_is_rejected(self):
        entrypoint = self.root / "SKILL.md"
        entrypoint.write_text(entrypoint.read_text(encoding="utf-8") + "\n[Missing](references/no-such-guide.md)\n", encoding="utf-8")
        self.assertTrue(verifier.validate_local_links(self.root))


if __name__ == "__main__":
    unittest.main()
