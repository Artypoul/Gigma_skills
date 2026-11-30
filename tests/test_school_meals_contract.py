"""Execute the school-meals contract regressions through the repository test suite."""
import pathlib
import shutil
import subprocess
import unittest


class SchoolMealsContractTests(unittest.TestCase):
    def test_journal_contract(self):
        root = pathlib.Path(__file__).resolve().parents[1]
        runner = root / "plugins" / "school-meals" / "skills" / "fill-meal-attendance" / "scripts" / "test-validator.cjs"
        node = shutil.which("node")
        self.assertIsNotNone(node, "Node.js is required for school-meals regression tests")
        result = subprocess.run([node, str(runner)], capture_output=True, text=True, timeout=60)
        self.assertEqual(result.returncode, 0, result.stdout + "\n" + result.stderr)


if __name__ == "__main__":
    unittest.main()
