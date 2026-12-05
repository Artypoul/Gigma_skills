"""Assessor-side executable control for E07's integer-list sorting contract."""
from collections import Counter


def accepts(input_values, output_values):
    ordered = all(left <= right for left, right in zip(output_values, output_values[1:]))
    return ordered and Counter(output_values) == Counter(input_values)
