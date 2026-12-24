"""JSON-serializable form questions, evidence, and workflow results."""

from typing import Literal

from pydantic import BaseModel, Field, StrictFloat, StrictInt, StrictStr

from .errors import Problem

DataType = Literal["string", "integer", "number"]
FieldValue = StrictStr | StrictInt | StrictFloat
FieldValues = dict[str, FieldValue]


class Question(BaseModel):
    field_id: str
    english_label: str
    kannada_question: str
    data_type: DataType


class SourceResult(BaseModel):
    status: Literal["valid"] | Problem
    values: FieldValues = Field(default_factory=dict)
    detail: str | None = None


class ExtractionResult(BaseModel):
    question: Question
    status: Literal["needs_confirmation", "needs_correction"]
    comparison: Literal["agree", "disagree", "inconclusive", "not_compared"]
    values: FieldValues = Field(default_factory=dict)
    kannada: SourceResult | None = None
    english: SourceResult | None = None
    disagreements: list[str] = Field(default_factory=list)
    prompt_kn: str


class FormDraft(BaseModel):
    template_id: str
    template_version: int
    confirmed: FieldValues
    current_question: Question | None
    complete: bool
