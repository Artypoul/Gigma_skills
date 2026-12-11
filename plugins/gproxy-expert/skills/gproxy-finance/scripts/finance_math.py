#!/usr/bin/env python3
"""Offline finance arithmetic; never selects GPROXY prices or accesses a gateway.

Decimal strings are parsed exactly, then rational arithmetic avoids intermediate
rounding. Monetary estimates use nine decimal places, ties-to-even. Maximum
affordable costs are rounded DOWN so the displayed limit cannot exceed policy.
Inputs are a single currency and a single comparable period/workload.
"""
import argparse
import json
import re
from decimal import Decimal
from fractions import Fraction
from pathlib import Path

SCALE = 10**9
MILLION = 10**6


def number(value, field):
    if (not isinstance(value, str) or len(value) > 64
            or not re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", value)):
        raise ValueError(f"{field} must be a nonnegative plain decimal string (max 64 chars)")
    return Fraction(Decimal(value))


def optional_number(value, field):
    return None if value is None else number(value, field)


def display(value, *, down=False):
    if value is None:
        return None
    if down and value < 0:
        raise ValueError("budget cannot be negative")
    sign = "-" if value < 0 else ""
    scaled = abs(value) * SCALE
    units, remainder = divmod(scaled.numerator, scaled.denominator)
    if not down and (2 * remainder > scaled.denominator
                     or (2 * remainder == scaled.denominator and units % 2)):
        units += 1
    whole, fractional = divmod(units, SCALE)
    result = f"{whole}.{fractional:09d}".rstrip("0").rstrip(".")
    return sign + result if units else "0"


def require_fields(data, required, optional=()):
    if not isinstance(data, dict):
        raise ValueError("expected an object")
    missing = set(required) - data.keys()
    unexpected = data.keys() - set(required) - set(optional)
    if missing or unexpected:
        raise ValueError(f"missing fields: {sorted(missing)}; unexpected: {sorted(unexpected)}")


def ratio(numerator, denominator):
    return None if numerator is None or denominator in (None, 0) else numerator / denominator


def cost_lines(data):
    lines = data["lines"]
    if not isinstance(lines, list) or not 1 <= len(lines) <= 1000:
        raise ValueError("lines must contain 1..1000 explicitly non-overlapping cost groups")
    total = Fraction(0)
    seen = set()
    for row in lines:
        require_fields(row, ("metric", "quantity", "rate", "unitQuantity"))
        name = row["metric"]
        if not isinstance(name, str) or not name.strip() or name != name.strip() or name in seen:
            raise ValueError("metric must uniquely identify one non-overlapping cost group")
        seen.add(name)
        quantity = number(row["quantity"], f"{name}.quantity")
        rate = number(row["rate"], f"{name}.rate")
        denominator = number(row["unitQuantity"], f"{name}.unitQuantity")
        if not denominator:
            raise ValueError("unitQuantity must be positive")
        total += quantity * rate / denominator
    return {"calculatedCost": display(total),
            "basis": "explicit selected rates; not invoice or native settlement"}


def cache_scenario(data):
    q = number(data["inputTokens"], "inputTokens")
    out = number(data["outputTokens"], "outputTokens")
    read = number(data["cacheReadShare"], "cacheReadShare")
    write = number(data["cacheWriteShare"], "cacheWriteShare")
    if read + write > 1:
        raise ValueError("cache read + write shares of total input must be <= 1")
    ttl = data.get("cacheWriteTtlSeconds")
    if ttl is not None and (type(ttl) is not int or ttl <= 0):
        raise ValueError("cacheWriteTtlSeconds must be a positive integer or null")
    if write and ttl is None:
        raise ValueError("positive cacheWriteShare requires explicit cacheWriteTtlSeconds")
    rates = [number(data[key], key) for key in ("inputRatePerMillion",
             "cacheReadRatePerMillion", "cacheWriteRatePerMillion", "outputRatePerMillion")]
    quantities = (q * (1 - read - write), q * read, q * write, out)
    projected = sum((n * r / MILLION for n, r in zip(quantities, rates)), Fraction(0))
    baseline = (q * rates[0] + out * rates[3]) / MILLION
    savings = baseline - projected
    return {
        "basis": "PAYG scenario; same workload, model and selected rates; not fixed subscription savings",
        "ordinaryInputTokens": display(quantities[0]),
        "cachedInputTokens": display(quantities[1]),
        "cacheCreationTokens": display(quantities[2]),
        "cacheWriteTtlSeconds": ttl,
        "outputTokens": display(out),
        "projectedCost": display(projected),
        "noCacheCost": display(baseline),
        "costDifference": display(savings),
        "savingsShare": display(ratio(savings, baseline)),
        "projectedCostPerMillionMixedTokens": display(ratio(projected * MILLION, q + out)),
    }


def subscription_scenario(data):
    cost = number(data["periodCost"], "periodCost")
    actual = optional_number(data["actualTokens"], "actualTokens")
    planned = optional_number(data["expectedUsableTokens"], "expectedUsableTokens")
    return {
        "basis": "fixed allocated period cost; mixed-token average, not provider per-token rate",
        "periodCost": display(cost),
        "actualTokens": display(actual),
        "expectedUsableTokens": display(planned),
        "actualCostPerMillionMixedTokens": display(ratio(cost * MILLION, actual)),
        "plannedCostPerMillionMixedTokens": display(ratio(cost * MILLION, planned)),
        "actualVolumeToPlanRatio": display(ratio(actual, planned)),
    }


def calculate(data):
    if not isinstance(data, dict) or not isinstance(data.get("currency"), str):
        raise ValueError("supply currency and a calculation object")
    currency = data["currency"]
    if not re.fullmatch(r"[A-Z]{3}", currency):
        raise ValueError("currency must be an uppercase three-letter code")
    mode = data.get("mode", "lines")
    common = ("mode", "currency", "expected")
    policy = ("netRevenue", "targetMarkup", "targetMargin")
    if mode == "lines":
        require_fields(data, ("currency", "lines"), common + policy)
        result = cost_lines(data)
    elif mode == "cache-scenario":
        require_fields(data, ("currency", "mode", "inputTokens", "outputTokens",
                       "cacheReadShare", "cacheWriteShare", "inputRatePerMillion",
                       "cacheReadRatePerMillion", "cacheWriteRatePerMillion",
                       "outputRatePerMillion"), common + ("cacheWriteTtlSeconds",) + policy)
        result = cache_scenario(data)
    elif mode == "subscription":
        require_fields(data, ("currency", "mode", "periodCost", "actualTokens",
                       "expectedUsableTokens"), common + policy)
        result = subscription_scenario(data)
    else:
        raise ValueError("unknown mode: use lines, cache-scenario or subscription")
    result["currency"] = currency
    result["mode"] = mode
    # Explicitly separate a plan's maximum cost from the illustrative workload.
    if any(key in data for key in policy):
        revenue = number(data.get("netRevenue"), "netRevenue")
        if ("targetMarkup" in data) == ("targetMargin" in data):
            raise ValueError("choose exactly one of targetMarkup or targetMargin")
        if "targetMarkup" in data:
            markup = number(data["targetMarkup"], "targetMarkup")
            result["maxCostAtMarkup"] = display(revenue / (1 + markup), down=True)
        else:
            margin = number(data["targetMargin"], "targetMargin")
            if margin >= 1:
                raise ValueError("targetMargin must be < 1")
            result["maxCostAtMargin"] = display(revenue * (1 - margin), down=True)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fixture", type=Path, help="Local JSON input with decimal strings")
    args = parser.parse_args()
    try:
        data = json.loads(args.fixture.read_text(encoding="utf-8"))
        print(json.dumps(calculate(data), ensure_ascii=False, indent=2))
    except (OSError, ValueError, TypeError, ArithmeticError) as error:
        parser.exit(2, f"Cannot calculate: {error}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
