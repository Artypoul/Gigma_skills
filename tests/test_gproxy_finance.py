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
        self.assertEqual(self.math.calculate(data)["maxCostAtMarkup"], "58.823529411")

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

    def scenario(self, name):
        return json.loads((FINANCE / "evals" / name).read_text(encoding="utf-8"))

    def test_cache_scenario_and_negative_savings(self):
        data = self.scenario("cache-scenario.json")
        actual = self.math.calculate(data)
        for key, value in data["expected"].items():
            self.assertEqual(actual[key], value, key)
        data["cacheReadShare"] = "0"
        data["cacheWriteShare"] = "1"
        costly = self.math.calculate(data)
        self.assertEqual(costly["projectedCost"], "525")
        self.assertEqual(costly["costDifference"], "-75")
        data["cacheWriteShare"] = "0"
        self.assertEqual(self.math.calculate(data)["costDifference"], "0")
        data["inputTokens"] = data["outputTokens"] = "0"
        self.assertIsNone(self.math.calculate(data)["savingsShare"])

    def test_cache_scenario_rejects_bad_mix_and_missing_price(self):
        data = self.scenario("cache-scenario.json")
        for field, value in [("cacheReadShare", "1"), ("cacheWriteShare", "-0.1"),
                             ("cacheWriteTtlSeconds", None), ("cacheWriteTtlSeconds", True),
                             ("cacheReadRatePerMillion", None)]:
            with self.subTest(field=field, value=value):
                invalid = dict(data, **{field: value})
                with self.assertRaises(ValueError):
                    self.math.calculate(invalid)

    def test_subscription_scenario_preserves_cash_cost_and_unknowns(self):
        data = self.scenario("subscription-scenario.json")
        actual = self.math.calculate(data)
        for key, value in data["expected"].items():
            self.assertEqual(actual[key], value, key)
        for value in (None, "0"):
            changed = dict(data, actualTokens=value)
            result = self.math.calculate(changed)
            self.assertIsNone(result["actualCostPerMillionMixedTokens"])
            self.assertEqual(result["periodCost"], "200")
            self.assertEqual(result["actualVolumeToPlanRatio"], value)
        self.assertIsNone(self.math.calculate(dict(data, expectedUsableTokens="0"))["plannedCostPerMillionMixedTokens"])

    def test_budget_rounds_down_and_markup_is_not_margin(self):
        from fractions import Fraction
        data = copy.deepcopy(self.fixture)
        for markup in ("0.4", "0.7", "0.333333333333333333333333333"):
            data["targetMarkup"] = markup
            result = Fraction(self.math.calculate(data)["maxCostAtMarkup"])
            upper = Fraction(data["netRevenue"]) / (1 + Fraction(markup))
            self.assertLessEqual(result, upper)
            self.assertLess(upper - result, Fraction(1, 10**9))
        del data["targetMarkup"]
        data["targetMargin"] = "0.4"
        self.assertEqual(self.math.calculate(data)["maxCostAtMargin"], "60")
        with self.assertRaises(ValueError):
            self.math.calculate(dict(data, targetMargin="1"))
        with self.assertRaises(ValueError):
            self.math.calculate(dict(data, targetMarkup="0.4"))

    def test_exact_rounding_and_strict_input(self):
        from fractions import Fraction
        self.assertEqual(self.math.display(Fraction(1, 2 * 10**9)), "0")
        self.assertEqual(self.math.display(Fraction(3, 2 * 10**9)), "0.000000002")
        for value in ("1e1000000000", "1_000", " 1", "1." , "9" * 65):
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.math.number(value, "test")
        with self.assertRaises(ValueError):
            self.math.calculate(dict(self.fixture, targetMarup="0.5"))
        with self.assertRaises(ValueError):
            self.math.calculate(dict(self.fixture, lines=["not a row"]))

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
        self.assertEqual(len(re.findall(r"^\| \d+ \|", text, re.MULTILINE)), 30)
        self.assertIn("не результаты модельного теста", text)


if __name__ == "__main__":
    unittest.main()
