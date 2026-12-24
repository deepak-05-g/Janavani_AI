"""Structured request, stage, lifecycle, and response models for the AI pipeline."""

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from ai_engine.forms.models import ExtractionResult, FieldValue, FieldValues, Question

from .config import MemoryMode

PipelineStage = Literal[
    "input_validation",
    "audio_preprocessing",
    "kannada_transcription",
    "english_translation",
    "field_extraction",
    "validation",
    "confirmation_request",
]

STAGE_ORDER: tuple[PipelineStage, ...] = (
    "input_validation",
    "audio_preprocessing",
    "kannada_transcription",
    "english_translation",
    "field_extraction",
    "validation",
    "confirmation_request",
)

StageStatus = Literal["pending", "completed", "skipped", "failed"]
InferenceMode = Literal["real", "simulated_demo"]
ValidationStatus = Literal[
    "valid",
    "invalid",
    "missing",
    "ambiguous",
    "unsupported",
    "disagree",
    "conflict",
    "not_run",
    "error",
]


class AudioMetadata(BaseModel):
    model_config = ConfigDict(extra="forbid")

    path: str
    sample_rate_hz: int
    channels: int
    num_samples: int
    duration_seconds: float
    rms: float


class StageExecution(BaseModel):
    model_config = ConfigDict(extra="forbid")

    stage: PipelineStage
    status: StageStatus
    duration_ms: float = 0.0
    error: str | None = None
    detail: str | None = None


class ProcessingTimes(BaseModel):
    model_config = ConfigDict(extra="forbid")

    input_validation: float = 0.0
    audio_preprocessing: float = 0.0
    kannada_transcription: float = 0.0
    english_translation: float = 0.0
    field_extraction: float = 0.0
    validation: float = 0.0
    confirmation_request: float = 0.0
    total: float = 0.0


class ValidationSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: ValidationStatus = "not_run"
    is_valid: bool = False
    comparison: Literal["agree", "disagree", "inconclusive", "not_compared"] | None = None
    disagreements: list[str] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)
    validated_values: FieldValues = Field(default_factory=dict)
    candidate_values: FieldValues = Field(default_factory=dict)


class ConfirmationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: Literal["confirm", "correct"]
    field_id: str
    english_label: str
    kannada_question: str
    proposed_values: FieldValues = Field(default_factory=dict)
    prompt_kn: str
    prompt_en: str
    requires_explicit_confirmation: bool = True


class PipelineErrorDetail(BaseModel):
    model_config = ConfigDict(extra="forbid")

    stage: PipelineStage
    error_type: str
    message: str


class LifecycleSnapshot(BaseModel):
    model_config = ConfigDict(extra="forbid")

    inference_mode: InferenceMode
    memory_mode: MemoryMode
    device: str
    asr_loaded: bool
    translator_loaded: bool
    asr_load_count: int
    translator_load_count: int
    asr_cache_hits: int
    translator_cache_hits: int
    asr_unload_count: int
    translator_unload_count: int
    last_asr_load_ms: float | None = None
    last_translator_load_ms: float | None = None


class PipelineResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    request_id: str
    success: bool
    status: Literal["needs_confirmation", "needs_correction", "failed"]
    input_mode: Literal["audio", "text"]
    expected_field: Question | None = None
    inference_mode: InferenceMode = "real"
    memory_mode: MemoryMode = "standard"
    audio_info: AudioMetadata | None = None
    transcription: str | None = None
    kannada_text: str | None = None
    translation: str | None = None
    extracted_value: FieldValue | None = None
    extracted_values: FieldValues = Field(default_factory=dict)
    extraction: ExtractionResult | None = None
    validation: ValidationSummary = Field(default_factory=ValidationSummary)
    confirmation_request: ConfirmationRequest | None = None
    failed_stage: PipelineStage | None = None
    error: PipelineErrorDetail | None = None
    stages: dict[PipelineStage, StageExecution]
    processing_times_ms: ProcessingTimes
    model_lifecycle: LifecycleSnapshot


class CompletedFieldProvenance(BaseModel):
    model_config = ConfigDict(extra="forbid")

    field_id: str
    english_label: str
    value: FieldValue
    input_mode: Literal["audio", "text", "manual_english"]
    validation_status: str
    processing_ms: float
    confirmed: bool = True


class CompletedApplicationExport(BaseModel):
    model_config = ConfigDict(extra="forbid")

    application_id: str
    fictional_demo: bool = True
    template_id: str
    template_version: int
    status: Literal["completed"] = "completed"
    created_at: str
    inference_mode: InferenceMode
    memory_mode: MemoryMode
    fields: FieldValues
    field_provenance: dict[str, CompletedFieldProvenance]
    metrics: dict[str, Any] = Field(default_factory=dict)
