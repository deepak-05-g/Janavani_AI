"""Unified reusable AI pipeline integrating ASR, translation, and form extraction."""

from .assistant import InteractiveFormAssistant
from .config import DeviceType, MemoryConfig, MemoryMode, PrecisionMode
from .demo import (
    SimulatedSpeechRecognizer,
    SimulatedTranslator,
    check_real_models_available,
    create_simulated_pipeline,
    run_demo_workflow,
)
from .lifecycle import ModelLifecycleManager
from .models import (
    STAGE_ORDER,
    AudioMetadata,
    CompletedApplicationExport,
    CompletedFieldProvenance,
    ConfirmationRequest,
    InferenceMode,
    LifecycleSnapshot,
    PipelineErrorDetail,
    PipelineResponse,
    PipelineStage,
    ProcessingTimes,
    StageExecution,
    StageStatus,
    ValidationStatus,
    ValidationSummary,
)
from .service import JanavaniPipeline
from .tts import (
    AudioPlaybackError,
    KannadaTTSService,
    SpeechArtifact,
    TTSUnavailableError,
    format_kannada_confirmation,
    number_to_kannada,
    play_wav,
)

__all__ = [
    "STAGE_ORDER",
    "AudioMetadata",
    "AudioPlaybackError",
    "CompletedApplicationExport",
    "CompletedFieldProvenance",
    "ConfirmationRequest",
    "DeviceType",
    "InferenceMode",
    "InteractiveFormAssistant",
    "JanavaniPipeline",
    "KannadaTTSService",
    "LifecycleSnapshot",
    "MemoryConfig",
    "MemoryMode",
    "ModelLifecycleManager",
    "PipelineErrorDetail",
    "PipelineResponse",
    "PipelineStage",
    "PrecisionMode",
    "ProcessingTimes",
    "SimulatedSpeechRecognizer",
    "SimulatedTranslator",
    "StageExecution",
    "StageStatus",
    "SpeechArtifact",
    "TTSUnavailableError",
    "ValidationStatus",
    "ValidationSummary",
    "check_real_models_available",
    "create_simulated_pipeline",
    "format_kannada_confirmation",
    "number_to_kannada",
    "play_wav",
    "run_demo_workflow",
]
