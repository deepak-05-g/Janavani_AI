"""Masking helpers so reviewers see masked sensitive identifiers."""

from typing import Any


def mask_sensitive_value(value: Any) -> str:
    raw = str(value)
    if len(raw) <= 2:
        return "••••"
    return f"••••{raw[-2:]}"


def mask_submission_fields(fields: dict[str, Any], schema: dict[str, Any] | None) -> tuple[dict[str, Any], list[str]]:
    if not schema:
        return dict(fields), []
    properties = schema.get("properties", {})
    masked_keys: list[str] = []
    out: dict[str, Any] = {}
    for key, val in fields.items():
        rule = properties.get(key, {})
        if rule.get("x-extractor") == "survey":
            out[key] = mask_sensitive_value(val)
            masked_keys.append(key)
        else:
            out[key] = val
    return out, masked_keys
