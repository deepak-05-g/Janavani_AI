"""Contract loader, JSON Schema validator, and canonical payload hashing."""

import hashlib
import json
import math
import re
from decimal import Decimal
from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator

from .config import get_settings


class ContractValidationError(ValueError):
    """Raised when a submission payload violates the shared form contract."""


def load_schemas(contracts_dir: Path | None = None) -> dict[tuple[str, int], dict[str, Any]]:
    directory = contracts_dir or get_settings().contracts_dir
    if not directory.is_dir():
        raise RuntimeError(f"Form contracts directory does not exist: {directory}")
    loaded: dict[tuple[str, int], dict[str, Any]] = {}
    for path in sorted(directory.glob("*.schema.json")):
        schema = json.loads(path.read_text(encoding="utf-8"))
        template_id = schema["x-template-id"]
        version = int(schema["x-version"])
        loaded[(template_id, version)] = schema
    return loaded


@lru_cache
def get_schemas() -> dict[tuple[str, int], dict[str, Any]]:
    return load_schemas()


def get_schema(template_id: str, version: int) -> dict[str, Any] | None:
    return get_schemas().get((template_id, version))


def validate_submission_contract(
    *,
    template_id: str,
    template_version: int,
    fields: dict[str, Any],
    confirmed_fields: list[str],
    review_flags: list[str],
    final_confirmed: bool,
) -> dict[str, Any]:
    schema = get_schema(template_id, template_version)
    if schema is None:
        raise ContractValidationError(
            f"Unknown form template {template_id!r} version {template_version}."
        )
    if not final_confirmed:
        raise ContractValidationError("final_confirmed must be true before queueing or uploading.")

    # Check decimal increments without binary float rounding (e.g. 0.3 acres).
    checked = dict(fields)
    rules = dict(schema["properties"])
    for key, rule in rules.items():
        value = fields.get(key)
        if isinstance(value, float) and not math.isfinite(value):
            raise ContractValidationError(f"{key}: enter a finite number.")
        if "multipleOf" in rule and type(value) in (int, float):
            checked[key] = Decimal(str(value))
            rules[key] = {**rule, "multipleOf": Decimal(str(rule["multipleOf"]))}
    validator = Draft202012Validator({**schema, "properties": rules})
    errors = sorted(validator.iter_errors(checked), key=lambda err: list(err.path))
    if errors:
        first = errors[0]
        location = ".".join(str(p) for p in first.path) or "fields"
        raise ContractValidationError(f"{location}: failed {first.validator} validation.")

    properties: dict[str, dict[str, Any]] = schema["properties"]
    for field_id, rule in properties.items():
        val = fields.get(field_id)
        if rule.get("type") == "string":
            if not isinstance(val, str) or not val.strip() or val != val.strip() or not val.isprintable():
                raise ContractValidationError(f"{field_id}: must be a trimmed non-empty string.")
            extractor = rule.get("x-extractor")
            if extractor == "date":
                try:
                    parsed = date.fromisoformat(val)
                except ValueError as exc:
                    raise ContractValidationError(f"{field_id}: invalid Gregorian date.") from exc
                if parsed > date.today():
                    raise ContractValidationError(f"{field_id}: date cannot be in the future.")
            if extractor in {"name", "address", "text"} and not any("a" <= c.lower() <= "z" for c in val):
                raise ContractValidationError(f"{field_id}: must contain English letters.")
            if extractor == "name" and not re.fullmatch(r"[A-Za-z]+(?:[-'’][A-Za-z]+)*\.?(?: [A-Za-z]+(?:[-'’][A-Za-z]+)*\.?)*", val):
                raise ContractValidationError(f"{field_id}: check name spelling and punctuation.")
            if extractor == "address":
                if not re.fullmatch(r"[a-zA-Z0-9 ,./#'()-]+", val):
                    raise ContractValidationError(f"{field_id}: contains unsupported address characters.")
        elif rule.get("type") == "integer" and isinstance(val, bool):
            raise ContractValidationError(f"{field_id}: boolean is not valid for integer field.")
        elif rule.get("type") == "number" and isinstance(val, bool):
            raise ContractValidationError(f"{field_id}: boolean is not valid for numeric field.")

    if len(set(confirmed_fields)) != len(confirmed_fields):
        raise ContractValidationError("confirmed_fields must not contain duplicates.")
    if set(confirmed_fields) != set(fields.keys()):
        raise ContractValidationError("confirmed_fields must cover exactly all submitted fields.")
    if len(set(review_flags)) != len(review_flags):
        raise ContractValidationError("review_flags must not contain duplicates.")
    if not set(review_flags).issubset(set(confirmed_fields)):
        raise ContractValidationError("review_flags must be a subset of confirmed_fields.")

    return schema


def canonical_payload_sha256(
    *,
    submission_id: str,
    template_id: str,
    template_version: int,
    fields: dict[str, Any],
    confirmed_fields: list[str],
    review_flags: list[str],
    final_confirmed: bool,
) -> str:
    canonical = {
        "submission_id": submission_id,
        "template_id": template_id,
        "template_version": template_version,
        "fields": fields,
        "confirmed_fields": sorted(confirmed_fields),
        "review_flags": sorted(review_flags),
        "final_confirmed": final_confirmed,
    }
    encoded = json.dumps(canonical, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()
