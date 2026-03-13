from __future__ import annotations

import json
from typing import Any


def _path_join(base: str, key: str) -> str:
    return f"{base}.{key}" if base else key


def _compare(expected: Any, actual: Any, path: str, out: dict[str, list[dict]]) -> None:
    if isinstance(expected, dict) and isinstance(actual, dict):
        expected_keys = set(expected.keys())
        actual_keys = set(actual.keys())

        for key in sorted(expected_keys - actual_keys):
            out["missing_fields"].append({"path": _path_join(path, key), "expected": expected[key]})

        for key in sorted(actual_keys - expected_keys):
            out["unexpected_fields"].append({"path": _path_join(path, key), "actual": actual[key]})

        for key in sorted(expected_keys & actual_keys):
            _compare(expected[key], actual[key], _path_join(path, key), out)
        return

    if isinstance(expected, list) and isinstance(actual, list):
        if len(expected) != len(actual):
            out["different_values"].append(
                {
                    "path": path,
                    "expected": expected,
                    "actual": actual,
                    "reason": f"list length mismatch: expected {len(expected)}, actual {len(actual)}",
                }
            )
            return

        for idx, (exp_item, act_item) in enumerate(zip(expected, actual)):
            _compare(exp_item, act_item, f"{path}[{idx}]", out)
        return

    if expected != actual:
        out["different_values"].append(
            {
                "path": path or "$",
                "expected": expected,
                "actual": actual,
                "reason": "value mismatch",
            }
        )


def compare_json_values(expected_json: str, actual_json: str) -> dict:
    try:
        expected_obj = json.loads(expected_json)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid expected_json: {exc}") from exc

    try:
        actual_obj = json.loads(actual_json)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid actual_json: {exc}") from exc

    output = {
        "missing_fields": [],
        "different_values": [],
        "unexpected_fields": [],
    }
    _compare(expected_obj, actual_obj, "", output)
    output["is_equal"] = not any(output[k] for k in ("missing_fields", "different_values", "unexpected_fields"))
    return output
