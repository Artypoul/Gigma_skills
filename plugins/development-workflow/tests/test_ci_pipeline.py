"""Exercise the portable CI snapshot and verify distribution of both workflow skills."""
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


PLUGIN = Path(__file__).resolve().parents[1]
SKILLS = PLUGIN / "skills"
MIRROR = PLUGIN.parents[1] / ".codex" / "skills"
PROBE = SKILLS / "ci-infrastructure" / "scripts" / "runner_snapshot.py"


class RunnerSnapshotTests(unittest.TestCase):
    def setUp(self):
        spec = importlib.util.spec_from_file_location("runner_snapshot", PROBE)
        self.probe = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.probe)
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)

    def test_guest_and_cgroup_are_distinct(self):
        (self.root / "meminfo").write_text(
            "MemAvailable: 3145728 kB\nMemFree: 1024 kB\nSwapFree: 512 kB\n"
        )
        (self.root / "memory.max").write_text(str(1024**3))
        (self.root / "memory.current").write_text(str(768 * 1024**2))
        data = self.probe.linux_memory(self.root / "meminfo", self.root)
        self.assertEqual(data["available_bytes"], 3 * 1024**3)
        self.assertEqual(data["swap_free_bytes"], 512 * 1024)
        self.assertEqual(data["cgroup_remaining_bytes"], 256 * 1024**2)

    def test_unavailable_counters_stay_unknown(self):
        for limit in ("max", "invalid", "-1"):
            with self.subTest(limit=limit):
                (self.root / "memory.max").write_text(limit)
                (self.root / "memory.current").write_text("0")
                data = self.probe.linux_memory(self.root / "missing", self.root)
                self.assertIsNone(data["available_bytes"])
                self.assertIsNone(data["cgroup_remaining_bytes"])

    def test_ignore_unrecognized_units_and_handle_usage_above_limit(self):
        (self.root / "meminfo").write_text("MemAvailable: 42 MB\nSwapFree: nope kB\n")
        (self.root / "memory.max").write_text("256")
        (self.root / "memory.current").write_text("258")
        data = self.probe.linux_memory(self.root / "meminfo", self.root)
        self.assertIsNone(data["available_bytes"])
        self.assertIsNone(data["swap_free_bytes"])
        self.assertEqual(data["cgroup_remaining_bytes"], 0)

    def test_cli_returns_only_local_aggregates_and_creates_no_files(self):
        run = subprocess.run(
            [sys.executable, "-B", str(PROBE)], cwd=self.root, check=True,
            capture_output=True, text=True, timeout=15,
        )
        data = json.loads(run.stdout)
        self.assertEqual(set(data), {
            "platform", "available_bytes", "swap_free_bytes",
            "cgroup_remaining_bytes", "disk_free_bytes",
        })
        self.assertEqual(data["platform"], sys.platform)
        self.assertGreaterEqual(data["disk_free_bytes"], 0)
        if sys.platform == "win32":
            self.assertGreater(data["available_bytes"], 0)
        self.assertEqual(list(self.root.iterdir()), [])


class DeliveryTests(unittest.TestCase):
    def test_routing_and_mirror(self):
        router = (SKILLS / "project-workflow-router/SKILL.md").read_text(encoding="utf-8")
        for name in ("ci-infrastructure", "development-pipeline"):
            with self.subTest(name=name):
                self.assertIn(f"development-workflow:{name}", router)
                for leaf in ("SKILL.md", "agents/openai.yaml"):
                    original = (SKILLS / name / leaf).read_bytes()
                    self.assertEqual(original, (MIRROR / name / leaf).read_bytes())
                interface = (SKILLS / name / "agents/openai.yaml").read_text(encoding="utf-8")
                self.assertIn(f"${name}", interface)
        self.assertEqual(PROBE.read_bytes(), (MIRROR / PROBE.relative_to(SKILLS)).read_bytes())
