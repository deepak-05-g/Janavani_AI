"""Use the official IndicConformer inference wrapper for a Kannada WAV."""

import gc
import os
from pathlib import Path
from threading import Lock

from .audio import load_wav
from .errors import SpeechRecognitionError
from .model_store import MODEL_ID, MODEL_REVISION, cache_directory, verify_review

LANGUAGE = "kn"
DECODER = "ctc"


def load_local_model():
    cache = cache_directory()
    verify_review(cache)
    os.environ["HF_HUB_CACHE"] = str(cache)
    os.environ["HF_HUB_OFFLINE"] = "1"
    try:
        from huggingface_hub import constants
        from transformers import AutoModel
    except (ImportError, OSError, RuntimeError) as exc:
        raise SpeechRecognitionError("Install the pinned ASR environment before loading IndicConformer.") from exc

    if not constants.HF_HUB_OFFLINE or Path(constants.HF_HUB_CACHE).resolve() != cache:
        raise SpeechRecognitionError(
            "Start a fresh process with HF_HUB_OFFLINE=1 and the ASR cache set before importing Hugging Face."
        )

    try:
        return AutoModel.from_pretrained(
            MODEL_ID,
            revision=MODEL_REVISION,
            code_revision=MODEL_REVISION,
            cache_dir=str(cache),
            local_files_only=True,
            token=False,
            trust_remote_code=True,
        )
    except (ImportError, OSError, RuntimeError, TypeError, ValueError, SyntaxError) as exc:
        raise SpeechRecognitionError(
            f"Could not load the reviewed IndicConformer snapshot ({type(exc).__name__}). "
            "Check that the full pinned revision and dependencies are available."
        ) from exc


class SpeechRecognizer:
    """Reuse a lazily loaded model for consecutive Kannada WAV requests."""

    def __init__(self):
        self._model = None
        self._lock = Lock()

    @property
    def is_loaded(self) -> bool:
        """Return whether the ASR model is currently loaded in memory."""
        with self._lock:
            return self._model is not None

    def load(self) -> bool:
        """Load the ASR model if needed; return True when newly loaded."""
        with self._lock:
            if self._model is not None:
                return False
            self._model = load_local_model()
            return True

    def unload(self) -> bool:
        """Release the cached ASR model from memory; return True if unloaded."""
        with self._lock:
            if self._model is None:
                return False
            self._model = None
        gc.collect()
        return True

    def transcribe_waveform(self, waveform) -> str:
        """Run IndicConformer decoding on a preprocessed (1, samples) 16 kHz float32 tensor."""
        import torch

        with self._lock:
            if self._model is None:
                self._model = load_local_model()
            try:
                with torch.inference_mode():
                    result = self._model(waveform, LANGUAGE, DECODER)
            except (OSError, RuntimeError, TypeError, ValueError) as exc:
                raise SpeechRecognitionError(
                    f"IndicConformer could not transcribe the WAV ({type(exc).__name__})."
                ) from exc

        if isinstance(result, (list, tuple)) and len(result) == 1:
            result = result[0]
        if not isinstance(result, str):
            raise SpeechRecognitionError("IndicConformer returned an unexpected transcript format.")
        text = result.strip()
        if not text:
            raise SpeechRecognitionError("IndicConformer returned an empty transcript. Try a clearer recording.")
        return text

    def transcribe(self, wav_path: str | Path) -> str:
        waveform = load_wav(wav_path)
        return self.transcribe_waveform(waveform)
