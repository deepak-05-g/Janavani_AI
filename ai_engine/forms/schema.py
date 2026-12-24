"""Read the form contract and apply the validation keywords it supports."""

import re
from datetime import date
from decimal import Decimal, localcontext
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .models import DataType, Question

DEFAULT_TEMPLATE = (
    Path(__file__).resolve().parents[2]
    / "packages" / "contracts" / "forms" / "agricultural_loan.v1.schema.json"
)


class FieldRule(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    title: str = Field(min_length=1)
    type: DataType
    question_kn: str = Field(alias="x-question-kn", min_length=1)
    extractor: Literal["name", "survey", "number", "currency", "choice", "text", "date", "address"] = Field(
        alias="x-extractor"
    )
    prefixes: tuple[str, ...] = Field(default=(), alias="x-prefixes")
    suffixes: tuple[str, ...] = Field(default=(), alias="x-suffixes")
    aliases: dict[str, tuple[str, ...]] = Field(default_factory=dict, alias="x-aliases")
    unit_field: str | None = Field(default=None, alias="x-unit-field")
    enum: tuple[str, ...] = ()
    pattern: str | None = None
    min_length: int | None = Field(default=None, alias="minLength", ge=0)
    max_length: int | None = Field(default=None, alias="maxLength", ge=0)
    minimum: Decimal | None = None
    maximum: Decimal | None = None
    exclusive_minimum: Decimal | None = Field(default=None, alias="exclusiveMinimum")
    multiple_of: Decimal | None = Field(default=None, alias="multipleOf", gt=0)

    @model_validator(mode="after")
    def check_rule(self):
        if (self.extractor in {"number", "currency"}) != (self.type in {"integer", "number"}):
            raise ValueError("The extractor must match the field's data type.")
        if self.pattern is not None:
            try:
                re.compile(self.pattern)
            except re.error as exc:
                raise ValueError("The field pattern must be a valid regular expression.") from exc
        if self.extractor == "choice" and (not self.enum or set(self.aliases) - set(self.enum)):
            raise ValueError("Choice aliases must refer to a declared enum value.")
        if self.unit_field and self.extractor != "number":
            raise ValueError("Only number fields can have a related unit field.")
        if any(not text.strip() for text in (*self.prefixes, *self.suffixes, *self.enum)):
            raise ValueError("Field phrases and enum values must be nonempty.")
        if any(not key.strip() or any(not alias.strip() for alias in aliases)
               for key, aliases in self.aliases.items()):
            raise ValueError("Field aliases must be nonempty.")
        return self

    def question(self, field_id: str) -> Question:
        return Question(
            field_id=field_id, english_label=self.title, kannada_question=self.question_kn,
            data_type=self.type,
        )

    def validation_error(self, value: str | Decimal) -> str | None:
        if self.type == "string":
            if not isinstance(value, str):
                return "Enter a text value."
            if not value.strip() or value != value.strip() or not value.isprintable():
                return "Enter a nonempty value without surrounding whitespace."
            if self.extractor == "date":
                try:
                    parsed = date.fromisoformat(value)
                except ValueError:
                    return "Enter a calendar date as YYYY-MM-DD."
                if parsed > date.today():
                    return "Enter a date that has already occurred."
            if self.extractor == "address" and not re.fullmatch(r"[a-zA-Z0-9 ,./#'()-]+", value):
                return "Use English address text and common address punctuation."
            if self.extractor in {"address", "name", "text"} and not re.search("[A-Za-z]", value):
                return "Include English letters."
            if self.min_length is not None and len(value) < self.min_length:
                return f"Enter at least {self.min_length} characters."
            if self.max_length is not None and len(value) > self.max_length:
                return f"Use at most {self.max_length} characters."
            if self.enum and value not in self.enum:
                return "Choose a value listed in the form."
            if self.pattern is not None and re.search(self.pattern, value) is None:
                return "The identifier does not match the required format."
            return None

        if not isinstance(value, Decimal) or not value.is_finite():
            return "Enter a finite number."
        if self.type == "integer" and value != value.to_integral_value():
            return "Enter a whole number."
        if self.minimum is not None and value < self.minimum:
            return f"Enter a number of at least {self.minimum}."
        if self.maximum is not None and value > self.maximum:
            return f"Enter a number up to {self.maximum}."
        if self.exclusive_minimum is not None and value <= self.exclusive_minimum:
            return f"Enter a number greater than {self.exclusive_minimum}."
        if self.multiple_of is not None:
            with localcontext() as context:
                context.prec = 100
                if value % self.multiple_of:
                    return f"Enter a number in increments of {self.multiple_of}."
        return None


class FormTemplate(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    schema_uri: Literal["https://json-schema.org/draft/2020-12/schema"] = Field(alias="$schema")
    title: str
    type: Literal["object"]
    additional_properties: Literal[False] = Field(alias="additionalProperties")
    template_id: str = Field(alias="x-template-id", min_length=1)
    version: int = Field(alias="x-version", ge=1)
    question_order: tuple[str, ...] = Field(alias="x-question-order", min_length=1)
    required: tuple[str, ...]
    properties: dict[str, FieldRule]

    @model_validator(mode="after")
    def check_structure(self):
        if set(self.question_order) != self.properties.keys() or len(self.question_order) != len(self.properties):
            raise ValueError("Question order must list every field exactly once.")
        if set(self.required) - self.properties.keys() or len(set(self.required)) != len(self.required):
            raise ValueError("Required fields must be valid and unique.")
        for field_id, rule in self.properties.items():
            if not rule.unit_field:
                continue
            unit = self.properties.get(rule.unit_field)
            if unit is None or unit.extractor != "choice":
                raise ValueError(f"{field_id} must link to an existing unit choice field.")
            if self.question_order.index(rule.unit_field) <= self.question_order.index(field_id):
                raise ValueError(f"The unit question for {field_id} must follow its quantity question.")
        return self


def load_template(path: str | Path = DEFAULT_TEMPLATE) -> FormTemplate:
    return FormTemplate.model_validate_json(Path(path).read_text(encoding="utf-8"))
