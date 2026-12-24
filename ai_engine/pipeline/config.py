"""Configurable memory-saving and runtime inference settings for the AI pipeline."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

MemoryMode = Literal["standard", "balanced", "low_memory"]
PrecisionMode = Literal["float32", "bfloat16", "float16", "auto"]
DeviceType = Literal["cpu", "cuda", "auto"]

_MEMORY_PRESETS: dict[MemoryMode, dict] = {
    "standard": {
        "keep_asr_loaded": True,
        "keep_translator_loaded": True,
        "unload_asr_before_translation": False,
        "translation_num_beams": 5,
        "translation_dtype": "float32",
        "gc_after_stage": False,
        "clear_audio_after_asr": False,
    },
    "balanced": {
        "keep_asr_loaded": False,
        "keep_translator_loaded": True,
        "unload_asr_before_translation": True,
        "translation_num_beams": 3,
        "translation_dtype": "float32",
        "gc_after_stage": True,
        "clear_audio_after_asr": True,
    },
    "low_memory": {
        "keep_asr_loaded": False,
        "keep_translator_loaded": False,
        "unload_asr_before_translation": True,
        "translation_num_beams": 1,
        "translation_dtype": "float32",
        "gc_after_stage": True,
        "clear_audio_after_asr": True,
    },
}


class MemoryConfig(BaseModel):
    """Memory and latency trade-off settings for pipeline inference."""

    model_config = ConfigDict(extra="forbid")

    mode: MemoryMode = "standard"
    keep_asr_loaded: bool = True
    keep_translator_loaded: bool = True
    unload_asr_before_translation: bool = False
    translation_num_beams: int = Field(default=5, ge=1, le=10)
    translation_dtype: PrecisionMode = "float32"
    gc_after_stage: bool = False
    clear_audio_after_asr: bool = False
    torch_num_threads: int | None = Field(default=None, ge=1)

    @classmethod
    def from_mode(cls, mode: MemoryMode = "standard", **overrides) -> "MemoryConfig":
        """Build a MemoryConfig from a named preset with optional explicit overrides."""
        if mode not in _MEMORY_PRESETS:
            supported = ", ".join(_MEMORY_PRESETS)
            raise ValueError(f"Unsupported memory mode {mode!r}. Choose one of: {supported}.")
        values = {"mode": mode, **_MEMORY_PRESETS[mode]}
        for key, value in overrides.items():
            if value is not None:
                values[key] = value
        return cls(**values)
