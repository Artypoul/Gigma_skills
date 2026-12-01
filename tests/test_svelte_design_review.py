"""Provenance, registry, exact mirrors, and entrypoint integrity for Svelte Design Review."""
import hashlib
import importlib.util
import json
import re
import subprocess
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
        self.assertEqual(total, 375)
        self.assertEqual(expected, {p for p in ARCHIVE.rglob("*") if p.is_file()})
        self.assertEqual([s["repository"] for s in catalog["link_only"]], ["vltansky/skills"])

    def test_pinned_expected_tree_and_modes(self):
        lock = read_json(SKILL / "references" / "preservation-lock.json")
        self.assertEqual(lock["baseline_commit"], "85c202586cf896bb284deb00bc1f23fe0d0b45a4")
        self.assertEqual(lock["baseline_original_count"], 134)
        self.assertEqual(lock["expected_total"], 375)
        catalogue = read_json(SKILL / "sources.json")
        self.assertEqual(set(lock["sources"]), {s["id"] for s in catalogue["sources"]})
        # The independent lock is derived from the reviewed baseline tree and the two
        # complete pinned upstream Git trees, not from editable archive inventories.
        index = subprocess.check_output(
            ["git", "ls-files", "--stage", "-z"], cwd=ROOT
        ).decode("utf-8").split("\0")
        modes = {}
        for record in filter(None, index):
            metadata, name = record.split("\t", 1)
            mode, sha, stage = metadata.split()
            self.assertEqual(stage, "0")
            modes[name] = (mode, sha)
        for source in catalogue["sources"]:
            frozen = lock["sources"][source["id"]]
            inventory = read_json(SKILL / source["inventory"])
            for key in ("repository", "commit", "license"):
                self.assertEqual(frozen[key], inventory[key])
            def by_path(items):
                self.assertEqual(len(items), len({x["path"] for x in items}))
                return {x["path"]: x for x in items}
            self.assertEqual(by_path(frozen["files"]), by_path(inventory["files"]))
            for entry in frozen["files"]:
                rel = Path("references/upstream") / source["id"] / entry["destination"]
                for base in (SKILL, MIRROR):
                    tracked = (base / rel).relative_to(ROOT).as_posix()
                    self.assertEqual(modes[tracked], (entry["mode"], entry["blob_sha"]), tracked)
        self.assertEqual(sum(len(s["files"]) for s in lock["sources"].values()), 375)
        self.assertEqual(len(lock["sources"]["ui-verification"]["files"]), 154)
        self.assertEqual(len(lock["sources"]["ui-audit"]["files"]), 112)

    def test_svelte_reference_parity(self):
        official = read_json(ARCHIVE / "official-svelte" / "inventory.json")
        deep = ROOT / "plugins/svelte-deep-review/skills/svelte-deep-review"
        entries = [s for s in read_json(deep / "sources.json")["sources"]
                   if s["repository"] == official["repository"]]
        self.assertEqual(len(entries), 12)
        self.assertEqual(
            {(s["commit"], s["path"], s["blob_sha"]) for s in entries},
            {(official["commit"], s["path"], s["blob_sha"]) for s in official["files"]})
        for item in entries:
            self.assertEqual(blob_sha((deep / item["destination"]).read_bytes()), item["blob_sha"])

    def test_ui_design_rule_coverage(self):
        base = ARCHIVE / "ui-verification" / "skills"
        coverage = (base / "ui-verification/references/rule-coverage.md").read_text(encoding="utf-8")
        rules = {p.stem for p in (base / "ui-design/rules").glob("*.md") if not p.name.startswith("_")}
        ids = set(re.findall(r"^\| \x60([a-z0-9-]+)\x60 \|", coverage, re.M))
        self.assertEqual(rules, ids)
        for rel in ("references/output-adapters.md", "references/ship-readiness.md", "UPSTREAM-SKILL.md"):
            self.assertTrue((base / "ui-design" / rel).is_file())

    def test_dependency_lock_and_link_resolver(self):
        spec = importlib.util.spec_from_file_location("sdr_resolver", SKILL / "scripts/resolve-upstream.py")
        resolver_module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(resolver_module)
        resolver = resolver_module.Resolver(SKILL)
        required = resolver.required()
        self.assertEqual(len(required), 5)
        self.assertTrue(all(x["status"] in resolver_module.LOCAL for x in required), required)
        self.assertTrue(required[0]["path"].endswith("ui-design/UPSTREAM-SKILL.md"))
        self.assertEqual(required[3]["status"], "LOCAL_ANCHOR")
        self.assertEqual(resolver.resolve("ui-verification", "skills/ui-verification/SKILL.md",
                         "references/rule-coverage.md#not-a-real-heading")["status"], "LOCAL_ANCHOR_UNRESOLVED")
        self.assertEqual(resolver.resolve("ui-verification", "skills/ui-verification/SKILL.md",
                         "../../../../not-in-repo")["status"], "UNRESOLVED_OUTSIDE_REPO")
        self.assertEqual(resolver.resolve("ui-verification", "skills/ui-verification/SKILL.md",
                         "../ui-design/no-such-file.md")["status"], "UNRESOLVED_PINNED")
        self.assertEqual(resolver.resolve("impeccable", "README.md", "Cargo.lock")["status"], "EXTERNAL_PINNED_FILE")
        self.assertEqual(resolver.resolve("impeccable", "README.md", "crates/unknown")["status"],
                         "EXTERNAL_PINNED_TREE_PATH_UNVERIFIED")
        self.assertEqual(resolver_module.anchors("# Repeat\n## Repeat\n" + "\x60"*3 + "\n# Not a heading\n" + "\x60"*3),
                         {"repeat", "repeat-1"})
        lock = resolver.lock
        deps = {d["id"]: d for d in lock["dependencies"]}
        engine = deps["impeccable-engine"]
        self.assertEqual(engine["runtime"]["engine_version"], "0.1.33")
        checksums = (SKILL / engine["runtime"]["checksum_manifest"]).read_text(encoding="utf-8")
        rows = [line.split() for line in checksums.splitlines() if line and not line.startswith("#")]
        self.assertEqual(len(rows), 5)
        self.assertTrue(all(row[0] == engine["runtime"]["engine_version"] and
                            re.fullmatch(r"[a-f0-9]{64}", row[2]) for row in rows))
        for name in ("impeccable-engine", "official-svelte-mcp"):
            d = deps[name]
            self.assertEqual(d["status"], "EXTERNAL_PINNED_NOT_RUN")
            for item in d["metadata"]:
                self.assertRegex(item["sha"], r"^[a-f0-9]{40}$")
            for item in d["source_roots"]:
                self.assertRegex(item["tree_sha"], r"^[a-f0-9]{40}$")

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
