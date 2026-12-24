"""Model lifecycle management for ASR, translation, and form extraction."""

import gc
from collections.abc import Callable
from pathlib import Path
from threading import Lock
from time import perf_counter
from typing import Any, Protocol

from ai_engine.asr import SpeechRecognizer
from ai_engine.forms import FormEngine, FormTemplate, load_template
from ai_engine.translation import Translator

from .config import DeviceType, MemoryConfig
from .models import InferenceMode, LifecycleSnapshot


class SpeechRecognizerProtocol(Protocol):
    def transcribe(self, wav_path: str | Path) -> str: ...


class TranslatorProtocol(Protocol):
    def translate(self, text: str) -> str: ...


class ModelLifecycleManager:
    """Manage lazy loading, reuse, and memory-saving unloading of AI models."""

    def __init__(
        self,
        *,
        memory_config: MemoryConfig | None = None,
        translation_model_dir: str | Path | None = None,
        device: DeviceType = "cpu",
        template: FormTemplate | None = None,
        recognizer: Any | None = None,
        translator: Any | None = None,
        form_engine: FormEngine | None = None,
        recognizer_factory: Callable[[], Any] | None = None,
        translator_factory: Callable[[], Any] | None = None,
        inference_mode: InferenceMode = "real",
    ):
        self.memory_config = memory_config if memory_config is not None else MemoryConfig()
        self.translation_model_dir = translation_model_dir
        self.device = device
        self.inference_mode: InferenceMode = inference_mode
        self._lock = Lock()

        self._form_engine = form_engine if form_engine is not None else FormEngine(
            template if template is not None else load_template()
        )
        self._recognizer = recognizer
        self._translator = translator
        self._recognizer_factory = recognizer_factory or SpeechRecognizer
        self._translator_factory = translator_factory or self._default_translator_factory

        self._asr_fallback_loaded = False
        self._translator_fallback_loaded = False
        self._asr_load_count = 0
        self._translator_load_count = 0
        self._asr_cache_hits = 0
        self._translator_cache_hits = 0
        self._asr_unload_count = 0
        self._translator_unload_count = 0
        self._last_asr_load_ms: float | None = None
        self._last_translator_load_ms: float | None = None

        self._previous_torch_threads: int | None = None
        self._apply_thread_config()

    def _default_translator_factory(self) -> Translator:
        return Translator(
            model_dir=self.translation_model_dir,
            device=self.device,
            num_beams=self.memory_config.translation_num_beams,
            torch_dtype=self.memory_config.translation_dtype,
        )

    def _apply_thread_config(self) -> None:
        if self.memory_config.torch_num_threads is None:
            return
        try:
            import torch

            self._previous_torch_threads = torch.get_num_threads()
            torch.set_num_threads(self.memory_config.torch_num_threads)
        except (ImportError, RuntimeError):
            self._previous_torch_threads = None

    def restore_thread_config(self) -> None:
        if self._previous_torch_threads is None:
            return
        try:
            import torch

            torch.set_num_threads(self._previous_torch_threads)
        except (ImportError, RuntimeError):
            pass
        finally:
            self._previous_torch_threads = None

    @property
    def form_engine(self) -> FormEngine:
        return self._form_engine

    def _get_or_create_recognizer(self) -> Any:
        if self._recognizer is None:
            self._recognizer = self._recognizer_factory()
        return self._recognizer

    def _get_or_create_translator(self) -> Any:
        if self._translator is None:
            self._translator = self._translator_factory()
        return self._translator

    def _check_loaded(self, instance: Any | None, fallback_flag: bool) -> bool:
        if instance is None:
            return False
        prop = getattr(type(instance), "is_loaded", None)
        if prop is not None:
            value = getattr(instance, "is_loaded", None)
            if isinstance(value, bool):
                return value
        return fallback_flag

    def ensure_asr_loaded(self) -> Any:
        """Return the ASR recognizer, loading it only if it is not already resident."""
        with self._lock:
            recognizer = self._get_or_create_recognizer()
            if self._check_loaded(recognizer, self._asr_fallback_loaded):
                self._asr_cache_hits += 1
                return recognizer

            start = perf_counter()
            loader = getattr(recognizer, "load", None)
            if callable(loader):
                loader()
            self._last_asr_load_ms = round((perf_counter() - start) * 1000, 3)
            self._asr_load_count += 1
            self._asr_fallback_loaded = True
            return recognizer

    def ensure_translator_loaded(self) -> Any:
        """Return the translator, unloading ASR first if configured to save RAM."""
        with self._lock:
            if self.memory_config.unload_asr_before_translation and self._check_loaded(
                self._recognizer, self._asr_fallback_loaded
            ):
                self._unload_asr_locked()

            translator = self._get_or_create_translator()
            if self._check_loaded(translator, self._translator_fallback_loaded):
                self._translator_cache_hits += 1
                return translator

            start = perf_counter()
            loader = getattr(translator, "load", None)
            if callable(loader):
                loader()
            self._last_translator_load_ms = round((perf_counter() - start) * 1000, 3)
            self._translator_load_count += 1
            self._translator_fallback_loaded = True
            return translator

    def _unload_asr_locked(self) -> bool:
        if not self._check_loaded(self._recognizer, self._asr_fallback_loaded):
            return False
        unloader = getattr(self._recognizer, "unload", None)
        if callable(unloader):
            unloaded = bool(unloader())
        else:
            unloaded = True
            gc.collect()
        self._asr_fallback_loaded = False
        if unloaded:
            self._asr_unload_count += 1
        return unloaded

    def _unload_translator_locked(self) -> bool:
        if not self._check_loaded(self._translator, self._translator_fallback_loaded):
            return False
        unloader = getattr(self._translator, "unload", None)
        if callable(unloader):
            unloaded = bool(unloader())
        else:
            unloaded = True
            gc.collect()
        self._translator_fallback_loaded = False
        if unloaded:
            self._translator_unload_count += 1
        return unloaded

    def finish_asr_stage(self) -> None:
        """Apply post-ASR memory policy (keep loaded, or unload / collect)."""
        with self._lock:
            if not self.memory_config.keep_asr_loaded:
                self._unload_asr_locked()
            elif self.memory_config.gc_after_stage:
                gc.collect()

    def finish_translation_stage(self) -> None:
        """Apply post-translation memory policy (keep loaded, or unload / collect)."""
        with self._lock:
            if not self.memory_config.keep_translator_loaded:
                self._unload_translator_locked()
            elif self.memory_config.gc_after_stage:
                gc.collect()

    def unload_asr(self) -> bool:
        with self._lock:
            return self._unload_asr_locked()

    def unload_translator(self) -> bool:
        with self._lock:
            return self._unload_translator_locked()

    def unload_all(self) -> dict[str, bool]:
        with self._lock:
            asr_unloaded = self._unload_asr_locked()
            translator_unloaded = self._unload_translator_locked()
            return {"asr": asr_unloaded, "translator": translator_unloaded}

    def warmup(self, *, include_asr: bool = True, include_translation: bool = True) -> LifecycleSnapshot:
        """Preload configured models when memory policy keeps them resident."""
        if include_asr and self.memory_config.keep_asr_loaded:
            self.ensure_asr_loaded()
        if include_translation and self.memory_config.keep_translator_loaded:
            self.ensure_translator_loaded()
        return self.snapshot()

    def snapshot(self) -> LifecycleSnapshot:
        with self._lock:
            return LifecycleSnapshot(
                inference_mode=self.inference_mode,
                memory_mode=self.memory_config.mode,
                device=self.device,
                asr_loaded=self._check_loaded(self._recognizer, self._asr_fallback_loaded),
                translator_loaded=self._check_loaded(self._translator, self._translator_fallback_loaded),
                asr_load_count=self._asr_load_count,
                translator_load_count=self._translator_load_count,
                asr_cache_hits=self._asr_cache_hits,
                translator_cache_hits=self._translator_cache_hits,
                asr_unload_count=self._asr_unload_count,
                translator_unload_count=self._translator_unload_count,
                last_asr_load_ms=self._last_asr_load_ms,
                last_translator_load_ms=self._last_translator_load_ms,
            )
