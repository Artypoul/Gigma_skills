#!/usr/bin/env python3
"""Offline arithmetic for explicitly selected, non-overlapping cost lines.

This is not a GPROXY pricing engine; does not choose rules, normalize provider
usage, calculate subscriptions automatically, access the network or alter data.
"""
import argparse
import json
from decimal import Decimal, InvalidOperation, localcontext, ROUND_HALF_EVEN
from pathlib import Path

ATOM = Decimal("0.000000001")


def number(value, field):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} must be a nonempty decimal string")
    try:
        result = Decimal(value)
    except InvalidOperation as error:
        raise ValueError(f"invalid decimal: {field}") from error
    if not result.is_finite() or result < 0:
        raise ValueError(f"{field} must be finite and nonnegative")
    return result


def display(value):
    return format(value.quantize(ATOM, rounding=ROUND_HALF_EVEN).normalize(), "f")


def calculate(data):
    if not isinstance(data, dict) or not isinstance(data.get("currency"), str):
        raise ValueError("supply currency and explicit cost lines")
    currency = data["currency"].strip()
    if not currency or not isinstance(data.get("lines"), list) or not data["lines"]:
        raise ValueError("currency and nonempty cost lines required")
    with localcontext() as ctx:
        ctx.prec = 60
        ctx.rounding = ROUND_HALF_EVEN
        costs = []
        seen = set()
        for row in data["lines"]:
            name = row.get("metric")
            if not isinstance(name, str) or not name.strip() or name in seen:
                raise ValueError("metric must uniquely identify one non-overlapping cost group")
            seen.add(name)
            quantity = number(row.get("quantity"), f"{name}.quantity")
            rate = number(row.get("rate"), f"{name}.rate")
            denominator = number(row.get("unitQuantity"), f"{name}.unitQuantity")
            if not denominator:
                raise ValueError("unitQuantity must be positive")
            costs.append(quantity * rate / denominator)
        total = sum(costs, Decimal("0"))
        result = {"currency": currency, "calculatedCost": display(total),
                  "basis": "explicit selected rates; not invoice or native settlement"}
        # Plan allowance and workload cost are different outputs. Do not compare
        # a single request's cost with whole-period revenue automatically.
        if "netRevenue" in data or "targetMarkup" in data:
            revenue = number(data.get("netRevenue"), "netRevenue")
            markup = number(data.get("targetMarkup"), "targetMarkup")
            result["maxCostAtMarkup"] = display(revenue / (1 + markup))
        return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fixture", type=Path, help="Local JSON input with decimal strings")
    args = parser.parse_args()
    try:
        data = json.loads(args.fixture.read_text(encoding="utf-8"))
        print(json.dumps(calculate(data), ensure_ascii=False, indent=2))
    except (OSError, ValueError, TypeError, AttributeError, ArithmeticError) as error:
        parser.exit(2, f"Cannot calculate: {error}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
