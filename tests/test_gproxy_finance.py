"""Offline GPROXY Finance package and deterministic arithmetic checks."""
import copy
import importlib.util
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILLS = ROOT / "plugins/gproxy-expert/skills"
FINANCE = SKILLS / "gproxy-finance"
EXPERT = SKILLS / "gproxy-expert"
MIRROR = ROOT / ".codex/skills/gproxy-finance"


class GproxyFinanceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_file_location(
            "finance_math", FINANCE / "scripts/finance_math.py"
        )
        cls.math = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.math)
        cls.fixture = json.loads((FINANCE / "evals/fixture.json").read_text(encoding="utf-8"))
        cls.contracts = json.loads((EXPERT / "references/api-contracts.json").read_text(encoding="utf-8"))["operations"]
        cls.schemas = json.loads((EXPERT / "references/management-schema-facts.json").read_text(encoding="utf-8"))["schemas"]

    def test_registered_skill_and_mirror(self):
        skill = (FINANCE / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("\nname: gproxy-finance\n", skill)
        self.assertIn("gproxy-expert", skill)
        self.assertIn("gproxy-finance", (EXPERT / "SKILL.md").read_text(encoding="utf-8"))
        modules = sorted((FINANCE / "references").glob("[0-9][0-9]-*.md"))
        self.assertEqual(len(modules), 5)
        for file in [FINANCE / "SKILL.md", FINANCE / "README.md", *modules]:
            for link in re.findall(r"\]\(([^)]+)\)", file.read_text(encoding="utf-8")):
                if "://" not in link and not link.startswith("#"):
                    self.assertTrue((file.parent / link.split("#", 1)[0].strip()).is_file(), link)
        def tracked(path):
            return {f.relative_to(path): f.read_bytes() for f in path.rglob("*")
                    if f.is_file() and "__pycache__" not in f.parts and f.suffix not in {".pyc", ".pyo"}}
        self.assertEqual(tracked(FINANCE), tracked(MIRROR))
        manifests = [json.loads((SKILLS.parent / runtime / "plugin.json").read_text(encoding="utf-8"))
                     for runtime in [".codex-plugin", ".claude-plugin"]]
        self.assertEqual(manifests[0]["version"], manifests[1]["version"])
        self.assertEqual(manifests[0]["skills"], "./skills/")

    def test_decimal_fixture_and_markup(self):
        actual = self.math.calculate(self.fixture)
        for key, value in self.fixture["expected"].items():
            self.assertEqual(actual[key], value)
        data = copy.deepcopy(self.fixture)
        data["targetMarkup"] = "0.70"
        self.assertEqual(self.math.calculate(data)["maxCostAtMarkup"], "58.823529412")

    def test_calculator_fails_on_unknown_or_invalid_quantities(self):
        for value in [None, 0.1, "NaN", "Infinity", "-1"]:
            with self.subTest(value=value):
                data = copy.deepcopy(self.fixture)
                data["lines"][0]["quantity"] = value
                with self.assertRaises(ValueError):
                    self.math.calculate(data)
        data = copy.deepcopy(self.fixture)
        data["lines"][0]["unitQuantity"] = "0"
        with self.assertRaises(ValueError):
            self.math.calculate(data)
        data = copy.deepcopy(self.fixture)
        data["lines"].append(copy.deepcopy(data["lines"][0]))
        with self.assertRaises(ValueError):
            self.math.calculate(data)

    def test_finance_contracts_use_existing_api_snapshot(self):
        for endpoint in [
            "GET /admin/api/settings", "GET /admin/api/usage", "GET /admin/api/usage/records",
            "GET /admin/api/quotas/status", "POST /admin/api/quotas", "PATCH /admin/api/quotas/{id}",
            "POST /admin/api/quotas/{id}/reset", "POST /admin/api/quotas/{id}/limit-reset",
            "GET /admin/api/credentials/usage", "GET /admin/api/credentials/{id}/quota",
            "GET /admin/api/credentials/{id}/quota-observations",
            "GET /admin/api/credentials/{id}/quota-reset-credits",
            "POST /admin/api/credentials/{id}/quota-reset",
            "POST /admin/api/price-rules", "POST /admin/api/price-rates", "POST /admin/api/price-tiers",
            "POST /admin/api/default-model-catalog/apply-prices", "GET /portal/api/quota",
        ]:
            self.assertIn(endpoint, self.contracts)
        self.assertTrue({"ownerKind", "ownerId", "metric", "unit", "limitValue", "period"} <=
                        set(self.schemas["Input_QuotaWrite"]["required"]))
        self.assertTrue({"requestId", "exchanges", "tokens", "cost"} <=
                        set(self.schemas["Output_UsageRecordDto"]["properties"]))
        self.assertTrue({"estimatedAllowanceUsd", "sample", "costUsd", "boundary", "balance"} <=
                        set(self.schemas["Output_CredentialCycleDto"]["properties"]))

    def test_model_acceptance_scenarios_present_not_claimed_executed(self):
        text = (FINANCE / "evals/cases.md").read_text(encoding="utf-8")
        self.assertEqual(len(re.findall(r"^\| \d+ \|", text, re.MULTILINE)), 24)
        self.assertIn("не результаты модельного теста", text)


if __name__ == "__main__":
    unittest.main()
