"""Reusable offline Kannada text-to-speech synthesizer with WAV caching and prerecorded fallback."""

import gc
import hashlib
import json
import os
import shutil
from pathlib import Path
from threading import Lock
from time import perf_counter
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict

from ai_engine.forms.models import FieldValues, Question
from ai_engine.forms.schema import FormTemplate

from .errors import InvalidTtsInputError, TextToSpeechError, TtsModelUnavailableError
from .messages import format_kannada_confirmation, format_kannada_question
from .model_store import (
    INDIC_TTS_LICENSE,
    MMS_MODEL_ID,
    MMS_MODEL_LICENSE,
    MMS_MODEL_REVISION,
    audio_cache_directory,
    verify_local_indic_tts_dir,
    verify_local_mms_model,
)
from .normalizer import normalize_kannada_tts_text

TtsBackend = Literal["mms", "indic_tts", "simulated_demo"]
FallbackPolicy = Literal["tts_first", "prerecorded_first", "prerecorded_only"]
AudioSource = Literal["tts_model", "cache", "prerecorded_fallback", "simulated_demo"]


class SynthesisResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str
    normalized_text: str
    audio_path: str
    sampling_rate_hz: int
    num_samples: int
    duration_seconds: float
    rms: float
    source: AudioSource
    backend: TtsBackend
    model_id: str
    model_revision: str
    license: str
    cache_hit: bool
    load_ms: float
    synthesis_ms: float
    total_ms: float


def _wav_stats(path: Path) -> tuple[int, int, float, float]:
    import numpy as np
    import soundfile as sf

    data, rate = sf.read(str(path), dtype="float32")
    if data.ndim > 1:
        data = data.mean(axis=1)
    num_samples = int(len(data))
    if num_samples <= 0 or rate <= 0:
        raise TextToSpeechError(f"WAV file contains no valid audio samples: {path}")
    rms = float(np.sqrt(np.mean(np.square(data))))
    return int(rate), num_samples, round(num_samples / rate, 3), round(rms, 6)


def _write_pcm_wav(path: Path, samples: Any, sample_rate: int) -> tuple[int, int, float, float]:
    import numpy as np
    import soundfile as sf

    arr = np.asarray(samples, dtype="float32").squeeze()
    if arr.ndim != 1 or len(arr) == 0:
        raise TextToSpeechError("Synthesizer produced an empty waveform.")
    arr = np.clip(arr, -1.0, 1.0)
    path.parent.mkdir(parents=True, exist_ok=True)
    sf.write(str(path), arr, sample_rate, subtype="PCM_16")
    rms = float(np.sqrt(np.mean(np.square(arr))))
    return sample_rate, int(len(arr)), round(len(arr) / sample_rate, 3), round(rms, 6)


class KannadaSynthesizer:
    """Thread-safe lazy Kannada TTS service supporting local MMS VITS, Indic-TTS, disk caching, and prerecorded fallback."""

    def __init__(
        self,
        *,
        backend: TtsBackend = "mms",
        model_cache_dir: str | Path | None = None,
        audio_cache_dir: str | Path | None = None,
        indic_tts_dir: str | Path | None = None,
        prerecorded_dir: str | Path | None = None,
        fallback_policy: FallbackPolicy = "tts_first",
        speaker: str = "female",
        device: str = "cpu",
        seed: int = 555,
    ):
        if backend not in ("mms", "indic_tts"):
            raise InvalidTtsInputError("backend must be 'mms' or 'indic_tts'.")
        if fallback_policy not in ("tts_first", "prerecorded_first", "prerecorded_only"):
            raise InvalidTtsInputError("fallback_policy must be 'tts_first', 'prerecorded_first', or 'prerecorded_only'.")
        if device not in ("cpu", "cuda", "auto"):
            raise InvalidTtsInputError("device must be 'cpu', 'cuda', or 'auto'.")

        self.backend: TtsBackend = backend
        self.model_cache_dir = model_cache_dir
        self.audio_cache_dir = audio_cache_directory(audio_cache_dir)
        self.indic_tts_dir = Path(indic_tts_dir).expanduser().resolve() if indic_tts_dir else None
        self.prerecorded_dir = Path(prerecorded_dir).expanduser().resolve() if prerecorded_dir else None
        self.fallback_policy: FallbackPolicy = fallback_policy
        self.speaker = speaker
        self.device = device
        self.seed = seed

        self._lock = Lock()
        self._model: Any = None
        self._tokenizer: Any = None
        self._resolved_device: str = "cpu"

    @property
    def is_loaded(self) -> bool:
        with self._lock:
            return self._model is not None

    @property
    def model_metadata(self) -> tuple[str, str, str]:
        if self.backend == "mms":
            return MMS_MODEL_ID, MMS_MODEL_REVISION, MMS_MODEL_LICENSE
        return "AI4Bharat/Indic-TTS", "v1-checkpoints-release", INDIC_TTS_LICENSE

    def _select_device(self, torch_mod: Any) -> str:
        if self.device == "cpu":
            return "cpu"
        if torch_mod.cuda.is_available():
            return "cuda"
        if self.device == "auto":
            return "cpu"
        raise TtsModelUnavailableError("CUDA is unavailable for TTS; use --device cpu.")

    def _load_mms_locked(self) -> None:
        snapshot = verify_local_mms_model(self.model_cache_dir)
        os.environ.setdefault("HF_HUB_OFFLINE", "1")
        try:
            import torch
            from transformers import AutoTokenizer, VitsModel
        except (ImportError, OSError, RuntimeError) as exc:
            raise TtsModelUnavailableError("Install torch and transformers for MMS-TTS inference.") from exc

        target_device = self._select_device(torch)
        try:
            tokenizer = AutoTokenizer.from_pretrained(str(snapshot), local_files_only=True)
            model = VitsModel.from_pretrained(str(snapshot), local_files_only=True, use_safetensors=True)
            model = model.to(target_device).eval()
        except (ImportError, OSError, RuntimeError, TypeError, ValueError) as exc:
            raise TtsModelUnavailableError(
                f"Could not load local MMS-TTS Kannada checkpoint ({type(exc).__name__})."
            ) from exc
        self._tokenizer = tokenizer
        self._model = model
        self._resolved_device = target_device

    def _load_indic_tts_locked(self) -> None:
        if self.indic_tts_dir is None:
            raise TtsModelUnavailableError(
                "indic_tts_dir is required for backend='indic_tts'. Note AI4Bharat Indic-TTS requires "
                "a legacy Coqui TTS / Python 3.9-3.10 environment; see ai_engine/tts/README.md."
            )
        root = verify_local_indic_tts_dir(self.indic_tts_dir)
        try:
            import torch
            from TTS.utils.synthesizer import Synthesizer
        except (ImportError, OSError, RuntimeError) as exc:
            raise TtsModelUnavailableError(
                "Coqui TTS dependencies for AI4Bharat Indic-TTS are not compatible/installed in this environment. "
                "Use the verified offline MMS-TTS backend ('mms') or a dedicated legacy Indic-TTS venv."
            ) from exc

        use_cuda = self._select_device(torch) == "cuda"
        speakers_file = root / "fastpitch" / "speakers.pth"
        self._model = Synthesizer(
            tts_checkpoint=str(root / "fastpitch" / "best_model.pth"),
            tts_config_path=str(root / "fastpitch" / "config.json"),
            tts_speakers_file=str(speakers_file) if speakers_file.is_file() else None,
            tts_languages_file=None,
            vocoder_checkpoint=str(root / "hifigan" / "best_model.pth"),
            vocoder_config=str(root / "hifigan" / "config.json"),
            use_cuda=use_cuda,
        )
        self._tokenizer = None
        self._resolved_device = "cuda" if use_cuda else "cpu"

    def load(self) -> bool:
        """Load the local TTS model into memory if needed; return True when newly loaded."""
        with self._lock:
            if self._model is not None:
                return False
            if self.backend == "mms":
                self._load_mms_locked()
            else:
                self._load_indic_tts_locked()
            return True

    def unload(self) -> bool:
        """Release the loaded TTS model from memory; return True if unloaded."""
        with self._lock:
            if self._model is None and self._tokenizer is None:
                return False
            was_cuda = self._resolved_device == "cuda"
            self._model = None
            self._tokenizer = None
            self._resolved_device = "cpu"
        gc.collect()
        if was_cuda:
            try:
                import torch

                if torch.cuda.is_available():
                    torch.cuda.empty_cache()
            except ImportError:
                pass
        return True

    def _cache_key(self, normalized_text: str) -> str:
        model_id, model_rev, _ = self.model_metadata
        payload = json.dumps(
            {
                "text": normalized_text,
                "backend": self.backend,
                "model_id": model_id,
                "revision": model_rev,
                "speaker": self.speaker if self.backend == "indic_tts" else "single",
            },
            sort_keys=True,
            ensure_ascii=False,
        )
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:24]

    def _find_prerecorded_wav(self, question_id: str | None) -> Path | None:
        if not question_id or self.prerecorded_dir is None or not self.prerecorded_dir.is_dir():
            return None
        manifest_path = self.prerecorded_dir / "manifest.json"
        if manifest_path.is_file():
            try:
                manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
                entry = manifest.get(question_id)
                if isinstance(entry, str):
                    candidate = (self.prerecorded_dir / entry).resolve()
                    if candidate.is_file():
                        return candidate
            except (OSError, ValueError):
                pass
        direct = self.prerecorded_dir / f"{question_id}.wav"
        return direct if direct.is_file() else None

    def _resolve_output_copy(self, source_wav: Path, output_path: str | Path | None) -> Path:
        if output_path is None:
            return source_wav
        dest = Path(output_path).expanduser().resolve()
        if dest != source_wav.resolve():
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source_wav, dest)
        return dest

    def _synthesize_raw_locked(self, normalized_text: str) -> tuple[Any, int]:
        if self.backend == "mms":
            import torch

            inputs = self._tokenizer(normalized_text, return_tensors="pt")
            inputs = {k: v.to(self._resolved_device) for k, v in inputs.items()}
            with torch.inference_mode():
                torch.manual_seed(self.seed)
                waveform = self._model(**inputs).waveform[0].detach().cpu().numpy()
            sr = int(getattr(self._model.config, "sampling_rate", 16_000))
            return waveform, sr

        wav = self._model.tts(normalized_text, speaker_name=self.speaker)
        sr = int(getattr(self._model, "output_sample_rate", 22_050))
        return wav, sr

    def synthesize(
        self,
        text: str,
        *,
        output_path: str | Path | None = None,
        question_id: str | None = None,
        use_cache: bool = True,
    ) -> SynthesisResult:
        """Synthesize Kannada speech to a local WAV file, using cache or prerecorded fallback."""
        total_start = perf_counter()
        normalized_text = normalize_kannada_tts_text(text)
        model_id, model_rev, model_license = self.model_metadata

        if self.fallback_policy in ("prerecorded_first", "prerecorded_only"):
            if clip := self._find_prerecorded_wav(question_id):
                sr, samples, dur, rms = _wav_stats(clip)
                final_path = self._resolve_output_copy(clip, output_path)
                return SynthesisResult(
                    text=text,
                    normalized_text=normalized_text,
                    audio_path=str(final_path),
                    sampling_rate_hz=sr,
                    num_samples=samples,
                    duration_seconds=dur,
                    rms=rms,
                    source="prerecorded_fallback",
                    backend=self.backend,
                    model_id="prerecorded_clip",
                    model_revision="local",
                    license="local-consented-fixture",
                    cache_hit=True,
                    load_ms=0.0,
                    synthesis_ms=0.0,
                    total_ms=round((perf_counter() - total_start) * 1000, 3),
                )

        cache_wav = self.audio_cache_dir / f"{self._cache_key(normalized_text)}.wav"
        cache_meta = cache_wav.with_suffix(".json")
        if use_cache and cache_wav.is_file():
            try:
                sr, samples, dur, rms = _wav_stats(cache_wav)
                final_path = self._resolve_output_copy(cache_wav, output_path)
                return SynthesisResult(
                    text=text,
                    normalized_text=normalized_text,
                    audio_path=str(final_path),
                    sampling_rate_hz=sr,
                    num_samples=samples,
                    duration_seconds=dur,
                    rms=rms,
                    source="cache",
                    backend=self.backend,
                    model_id=model_id,
                    model_revision=model_rev,
                    license=model_license,
                    cache_hit=True,
                    load_ms=0.0,
                    synthesis_ms=0.0,
                    total_ms=round((perf_counter() - total_start) * 1000, 3),
                )
            except (OSError, TextToSpeechError):
                pass

        if self.fallback_policy == "prerecorded_only":
            raise TtsModelUnavailableError(
                f"No prerecorded WAV available for question_id={question_id!r} and TTS inference is disabled."
            )

        load_ms = 0.0
        try:
            with self._lock:
                if self._model is None:
                    load_start = perf_counter()
                    if self.backend == "mms":
                        self._load_mms_locked()
                    else:
                        self._load_indic_tts_locked()
                    load_ms = round((perf_counter() - load_start) * 1000, 3)

                synth_start = perf_counter()
                waveform, sr = self._synthesize_raw_locked(normalized_text)
                synthesis_ms = round((perf_counter() - synth_start) * 1000, 3)
        except TtsModelUnavailableError:
            if clip := self._find_prerecorded_wav(question_id):
                sr, samples, dur, rms = _wav_stats(clip)
                final_path = self._resolve_output_copy(clip, output_path)
                return SynthesisResult(
                    text=text,
                    normalized_text=normalized_text,
                    audio_path=str(final_path),
                    sampling_rate_hz=sr,
                    num_samples=samples,
                    duration_seconds=dur,
                    rms=rms,
                    source="prerecorded_fallback",
                    backend=self.backend,
                    model_id="prerecorded_clip",
                    model_revision="local",
                    license="local-consented-fixture",
                    cache_hit=True,
                    load_ms=round(load_ms, 3),
                    synthesis_ms=0.0,
                    total_ms=round((perf_counter() - total_start) * 1000, 3),
                )
            raise

        target_wav = cache_wav if use_cache else (
            Path(output_path).expanduser().resolve() if output_path is not None else cache_wav
        )
        sr, samples, dur, rms = _write_pcm_wav(target_wav, waveform, sr)
        if use_cache:
            cache_meta.write_text(
                json.dumps(
                    {
                        "text": text,
                        "normalized_text": normalized_text,
                        "backend": self.backend,
                        "model_id": model_id,
                        "model_revision": model_rev,
                        "sampling_rate_hz": sr,
                    },
                    indent=2,
                    ensure_ascii=False,
                ) + "\n",
                encoding="utf-8",
            )
        final_path = self._resolve_output_copy(target_wav, output_path)
        return SynthesisResult(
            text=text,
            normalized_text=normalized_text,
            audio_path=str(final_path),
            sampling_rate_hz=sr,
            num_samples=samples,
            duration_seconds=dur,
            rms=rms,
            source="tts_model",
            backend=self.backend,
            model_id=model_id,
            model_revision=model_rev,
            license=model_license,
            cache_hit=False,
            load_ms=load_ms,
            synthesis_ms=synthesis_ms,
            total_ms=round((perf_counter() - total_start) * 1000, 3),
        )

    def synthesize_question(
        self,
        question: Question,
        *,
        output_path: str | Path | None = None,
        use_cache: bool = True,
    ) -> SynthesisResult:
        """Synthesize or fetch cached/prerecorded Kannada audio for a form question."""
        text = format_kannada_question(question)
        return self.synthesize(
            text,
            output_path=output_path,
            question_id=question.field_id,
            use_cache=use_cache,
        )

    def synthesize_confirmation(
        self,
        field_id: str,
        values: FieldValues,
        template: FormTemplate,
        *,
        kannada_source: str | None = None,
        output_path: str | Path | None = None,
        use_cache: bool = True,
    ) -> SynthesisResult:
        """Generate spoken Kannada read-back audio from normalized field values."""
        text = format_kannada_confirmation(
            field_id,
            values,
            template,
            kannada_source=kannada_source,
        )
        return self.synthesize(text, output_path=output_path, use_cache=use_cache)

    def cache_form_questions(self, template: FormTemplate) -> dict[str, SynthesisResult]:
        """Pre-generate and cache reusable audio files for every question in a form schema."""
        results: dict[str, SynthesisResult] = {}
        for field_id in template.question_order:
            question = template.properties[field_id].question(field_id)
            results[field_id] = self.synthesize_question(question, use_cache=True)
        return results
